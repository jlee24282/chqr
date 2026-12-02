"""Tests that need neither an API key nor a model download."""
import json

import numpy as np
import pandas as pd
import pytest

from chqr import llm
from chqr.boundary import auc, calibrate
from chqr.io_utils import parse_question_list, split_questions
from chqr.overview import is_overview
from chqr.prompts import CONDITIONS, load, recognition_prompt, system_prompt, user_message
from chqr.ra_sem_f1 import dedup_greedy, max_bipartite_matching, score_set
from chqr.stats import did_permutation, holm, signflip


# ---------------------------------------------------------------- prompts
def test_every_condition_has_a_prompt():
    for c in CONDITIONS:
        assert len(system_prompt(c)) > 50


def test_user_message_matches_harness():
    assert user_message("ssm", "Is X inherited?") == "Original User Question:  Is X inherited?\nOutput:"
    msg = user_message("msm", "Is X inherited?", {"ukl": "LOW", "focus": '["X"]', "types": '["inheritance"]'})
    assert msg.splitlines() == ["Original User Question:  Is X inherited?", "KNOWLEDGE_LEVEL: LOW",
                                'Focus: ["X"]', 'Type: ["inheritance"]', "Output:"]
    with pytest.raises(ValueError):
        user_message("msm", "Is X inherited?", {})


def test_recognition_prompts():
    assert "inheritance" in recognition_prompt("type")
    assert "{type_list}" not in recognition_prompt("type_single")
    assert "KNOWLEDGE" in recognition_prompt("ukl").upper()
    assert load("recognize_focus").startswith("You are a medical AI assistant")


# ---------------------------------------------------------------- parsing
def test_parse_reformulation_json_and_fallback():
    reply = 'Reasoning...\n```json\n{"inferred_attributes": {"knowledge_level": "low"}, ' \
            '"reformulated_questions": ["What is X?", "Is X inherited?"]}\n```'
    assert llm.parse_reformulation(reply) == (["What is X?", "Is X inherited?"], "LOW")
    assert llm.parse_reformulation('{"step_3": ["Q1?"]}') == (["Q1?"], "")
    assert llm.parse_reformulation("1. What is X?\n2) How is X treated?\nnote") == \
        (["What is X?", "How is X treated?"], "")


def test_parse_labels():
    assert llm.parse_label_list('Output: ["Symptom", "Cause"]') == ["Symptom", "Cause"]
    assert llm.parse_ukl("KNOWLEDGE LEVEL: HIGH\n\nThe user ...") == "HIGH"


def test_question_lists():
    assert parse_question_list('["a?", "b?"]') == ["a?", "b?"]
    assert parse_question_list("['a?', 'b?']") == ["a?", "b?"]
    assert split_questions("What is X? How is X treated?") == ["What is X?", "How is X treated?"]


# ---------------------------------------------------------------- RA-Sem-F1
def _fake_embed(vectors):
    def emb(texts):
        return np.array([vectors[t] for t in texts], dtype=float)
    return emb


def test_dedup_and_matching():
    e = np.array([[1, 0], [1, 0], [0, 1.0]])
    assert dedup_greedy(e, 0.85) == [0, 2]
    adj = np.array([[1, 1], [0, 0]], dtype=bool)        # one broad question covers both
    assert max_bipartite_matching(adj) == 1


def test_score_set_many_to_many_vs_one_to_one():
    v = {"broad": [1, 0, 0], "dup": [1, 0, 0], "s1": [0.8, 0.6, 0], "s2": [0.8, 0, 0.6]}
    v = {k: np.asarray(x) / np.linalg.norm(x) for k, x in v.items()}
    emb = _fake_embed(v)
    r = score_set(["broad", "dup"], ["s1", "s2"], emb, emb, tau_dedup=0.85, tau_match=0.7)
    assert r["n_gen"] == 2 and r["n_uniq"] == 1
    assert r["pre"] == 1.0 and r["rec"] == 1.0 and r["ra_sem_f1"] == 1.0        # broad covers both
    assert r["pre_1to1"] == 1.0 and r["rec_1to1"] == 0.5                          # but only once
    assert score_set([], ["s1"], emb, emb)["ra_sem_f1"] == 0.0


# ---------------------------------------------------------------- statistics
def test_signflip_and_holm():
    obs, p = signflip(np.full(50, 0.1), 2000, seed=1)
    assert obs == pytest.approx(0.1) and p < 0.01
    _, p0 = signflip(np.array([1.0, -1.0] * 20), 2000, seed=1)
    assert p0 > 0.5
    assert list(holm([0.01, 0.04, 0.03])) == pytest.approx([0.03, 0.06, 0.06])


def test_did_permutation_detects_interaction():
    rows = []
    for q in range(40):
        low = q < 20
        rows += [dict(qid=q, low=low, overview=True, score=5 if low else 2),
                 dict(qid=q, low=low, overview=False, score=4)]
    out = did_permutation(pd.DataFrame(rows), n_resamples=500, n_boot=200, seed=0)
    assert out["did"] == pytest.approx(3.0) and out["p"] < 0.01


# ---------------------------------------------------------------- other
def test_overview_rule():
    assert is_overview("What is neurocysticercosis?")
    assert is_overview("Can you tell me about Marfan syndrome?")
    assert not is_overview("What are the symptoms of Marfan syndrome?")
    assert not is_overview("How is Marfan syndrome inherited?")


def test_boundary_calibration():
    pos, neg = np.array([0.9, 0.8, 0.95]), np.array([0.1, 0.3, 0.85])
    t, bal = calibrate(pos, neg)
    assert 0.3 < t <= 0.9 and bal > 0.6
    assert auc(pos, neg) == pytest.approx(8 / 9)
