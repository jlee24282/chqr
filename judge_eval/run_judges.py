"""
Reference-free LLM-judge evaluation of reformulated question sets.

Judges are given only a description of the asker (a lay or expert persona, or the role of an
information specialist) and no evaluation criteria. Six modes:

  pairwise         which of two lists would the persona rather be shown (both orders;
                   a list wins only if it wins in both)
  pairwise_expert  the same, from an information specialist's point of view
  itemwise         rate every question 1-5 for the persona
  itemwise_expert  the same, from an information specialist's point of view
  identity         rate one list on five rubric-free dimensions
  pdef             the Persona-Driven Evaluation Framework (PDEF) rubric prompts
                   (Lee et al., CL4Health @ LREC 2026)

Conditions are named in a JSON file mapping a condition name to a CSV or Excel file with
columns `question` (original question), `generated` (the generated list, as written by
chqr.generate) and optionally `ukl` and `reference`; see examples/conditions.json. A condition called "Gold" is read from the `reference`
column of its file.

Usage
  python judge_eval/run_judges.py --conditions examples/conditions.json --mode pairwise --pairs ssm:def_base --dry-run
  python judge_eval/run_judges.py --conditions conditions.json --mode pairwise --pairs ssm:def_base ssm:ssm_no_ukl
  python judge_eval/run_judges.py --conditions conditions.json --mode itemwise --files ssm def_base
  python judge_eval/run_judges.py --conditions conditions.json --mode pairwise --tidy-only

Keys come from the environment (OPENAI_API_KEY; LLAMA_API_KEY and LLAMA_BASE_URL for an
OpenAI-compatible Llama endpoint). Output goes to $CHQR_JUDGE_DIR (default
outputs/judge_eval)/persona_eval_<mode>/, one JSON line per call, and re-running the same
command continues where it stopped.
"""
import argparse
import ast
import csv
import glob
import json
import os
import random
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed, CancelledError
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
from openai import OpenAI

# ---------------------------------------------------------------------------
# 1. CONFIGURATION
# ---------------------------------------------------------------------------
BASE_DIR = os.environ.get("CHQR_JUDGE_DIR", os.path.join("outputs", "judge_eval"))

OQ_COL = "question"
RQ_COL = "generated"
UKL_COL = "ukl"

SEED = 13                  # question order (identity) and A/B assignment (pdef)
TEMPERATURE = 0.0
DEFAULT_MAX_TOKENS = {"identity": 600, "pdef": 1500, "pairwise": 300, "pairwise_expert": 300,
                      "itemwise": 700, "itemwise_expert": 700}
# conditions rated in the itemwise modes (default for --files there)
# default condition names follow chqr.generate
ITEM_CONDS = ["decomp_base", "def_base", "ssm", "msm", "ssm_no_focus_type", "ssm_no_ukl",
              "ssm_no_augmentation", "ssm_always_low", "Gold"]
GOLD_COL = "reference"          # condition "Gold" = reference sets, read from the `reference` column
COND_COL = {"Gold": GOLD_COL}

# Judges. Keys and endpoints are read from the environment only.
# max_tokens here overrides the mode default.
JUDGES: Dict[str, Dict[str, Any]] = {
    "gpt4o": dict(
        model="gpt-4o-2024-08-06",
        key_env="OPENAI_API_KEY",
        base_url_env=None,
        workers=8,
    ),
    "llama": dict(
        model=os.environ.get("LLAMA_MODEL", "llama-3.3-70b-versatile"),
        key_env="LLAMA_API_KEY",
        base_url_env="LLAMA_BASE_URL",
        workers=4,
    ),
}

def _conditions_path() -> str:
    """--conditions on the command line, else $CHQR_CONDITIONS, else conditions.json."""
    argv = sys.argv[1:]
    for i, a in enumerate(argv):
        if a == "--conditions" and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith("--conditions="):
            return a.split("=", 1)[1]
    return os.environ.get("CHQR_CONDITIONS", "conditions.json")


def _load_conditions(path: str) -> Dict[str, str]:
    """Condition name -> absolute path of its table; relative paths are resolved against
    the JSON file's own folder."""
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    base = os.path.dirname(os.path.abspath(path))
    return {k: v if os.path.isabs(v) else os.path.normpath(os.path.join(base, v)) for k, v in raw.items()}


def read_table(path: str) -> pd.DataFrame:
    return pd.read_excel(path) if path.lower().endswith((".xlsx", ".xls")) else pd.read_csv(path)


FILES: Dict[str, str] = _load_conditions(_conditions_path())

MAX_ATTEMPTS = 8
BASE_BACKOFF = 5
MAX_BACKOFF = 300
MAX_PARSE_RETRIES = 2
STOP_AFTER_CONSECUTIVE_FAILURES = 20

# ---------------------------------------------------------------------------
# 2a. IDENTITY (rubric-free) PROMPTS
# ---------------------------------------------------------------------------
ID_SYSTEM = """You will read a list of questions that a health information website suggested to a person. Your task is to judge the list from that person's point of view.

{persona_block}

Stay in this role for the whole task. Judge only from what this person knows, needs, and would experience when reading the list. Do not judge as an AI system or as a medical reviewer."""

ID_PERSONAS: Dict[str, Tuple[str, str]] = {
    "L1_parent": ("lay", "About you: Your child was diagnosed with the condition described in the question below last week. Before the diagnosis you had never heard of it. You finished high school and have no medical or science training. You have read a few web pages since the diagnosis but found them hard to follow."),
    "L2_adult": ("lay", "About you: You are a 45-year-old office worker. A doctor recently mentioned the condition described in the question below as a possible explanation for your symptoms. You have no medical training and know little about the condition beyond its name."),
    "L3_relative": ("lay", "About you: An older relative you help care for has the condition described in the question below. You attend some of their appointments, but the doctors use terms you do not always understand. You have no medical training."),
    "E1_counselor": ("expert", "About you: You are a certified genetic counselor with ten years of clinical experience. You know the general features, inheritance, and standard management of the condition described in the question below, and you regularly read the clinical literature."),
    "E2_physician": ("expert", "About you: You are a physician who has treated several patients with the condition described in the question below. You are familiar with its presentation, diagnosis, and treatment, and you are looking for information for a specific clinical situation."),
    "E3_caregiver": ("expert", "About you: You have cared for a family member with the condition described in the question below for twelve years. You have read many clinical articles about it, attend patient conferences, and know its terminology and standard care well."),
}

ID_USER = '''You need the information asked for in the question below. You may not have written it yourself, but it describes what you want to know.

Question:
"""{original_question}"""

A health information website suggested the following questions to help you find answers:
{numbered_question_list}

Rate the suggested list on each criterion from 1 (very poor) to 5 (excellent), from your own point of view.

1. Relevance: How well does the list match what you want to know?
2. Understandability: How easy is it for you to understand each suggested question?
3. Usefulness: If you looked up answers to these questions, how much would that help you in your situation?
4. Completeness: How well does the list cover everything you would need to look up, without leaving out anything important to you?
5. Willingness to use: How likely are you to use this list rather than search on your own?

Also answer:
6. Familiarity check: Before reading the list, how familiar were you with this condition? (1 = not at all, 5 = very familiar)

First write two or three sentences, in your role's own voice, about how the list works for you. Then give the ratings. Return only this JSON object:

{{
  "comment": "<two or three sentences>",
  "relevance": <1-5>,
  "understandability": <1-5>,
  "usefulness": <1-5>,
  "completeness": <1-5>,
  "willingness_to_use": <1-5>,
  "familiarity_check": <1-5>
}}'''

ID_KEYS = ["relevance", "understandability", "usefulness", "completeness", "willingness_to_use", "familiarity_check"]

# ---------------------------------------------------------------------------
# 2b. ORIGINAL PDEF PROMPTS (verbatim from the original evaluation script)
# ---------------------------------------------------------------------------
PDEF_PERSONA_LAYPERSON = """
You are an AI evaluator. For this task, you will adopt the persona of a 'Layperson' with low health literacy.

* **Your Goal:** To **understand** a health topic you know little about. You get confused easily.
* **Core Need:** You need **orientation and basic context**. Just answering your specific question isn't enough; you often don't know the fundamentals.
* **Value:** You **highly value** lists that start broad/simple and then include your specific question. This step-by-step approach helps you build a mental model. Lists lacking this context feel incomplete or confusing.
* **Language:** You prefer simple, clear language but understand *one* key medical term might be needed if the rest of the question is simple. You dislike excessive jargon.
* **Evaluation Focus:** Judge based on how well the question/list **helps you learn and understand from scratch**. Does it provide the necessary scaffolding?
"""

PDEF_PERSONA_EXPERT = """
You are an AI evaluator. For this task, you will adopt the persona of a 'Health Expert' (e.g., a medical student, nurse, or resident doctor).

* **Your Goal:** To find **specific, clinically relevant information as quickly as possible** for a task (e.g., confirming a diagnostic criterion, comparing treatments). Your time is extremely limited.
* **Core Need:** You need **efficiency and precision**. You already have foundational knowledge.
* **Value:** You **strongly value** lists that are concise and target *only* the specific, advanced information you lack. You **heavily penalize** lists that waste your time with redundant or basic questions you already know. Shorter, more targeted lists are almost always better.
* **Language:** You prefer precise clinical terminology for accuracy and efficiency.
* **Evaluation Focus:** Judge based on how **efficiently** the question/list gets you the *specific, advanced* information needed, minimizing noise and redundancy.
"""

PDEF_TASK = """

You must evaluate the TWO question versions below (A and B). One is the user's 'Original Question' (OQ), likely a single query. The other is its corresponding 'Reformulated Question' (RQ), which may be a **list of questions**.

Your task is to evaluate **both versions** independently, *strictly* from your persona's perspective and **primary goal** (Layperson: Understanding/Orientation; Expert: Efficiency/Precision). Use the 4 criteria defined below.

### Instructions

1.  **Internalize Persona Goal:** Constantly ask: "Does this help *me* achieve *my specific goal*?"
2.  **Evaluate Both Versions (A, B):** Rate each version on the 4 criteria (scores 1-5, where 5 is best).
3.  **Acknowledge Format:** OQ is likely single, RQ may be a list.
4.  **Evaluate Holistically:**
    * **Single OQ:** Judge its standalone quality based on the criteria and your persona's goal.
    * **List RQ:** Judge the list **as a whole set**. Does this *entire set* achieve your goal better than the OQ? **Critically assess context:**
        * **Layperson:** Does the list provide necessary foundational context *in addition* to the specific ask? High scores require this scaffolding. Lack of context is confusing.
        * **Expert:** Does the list include *any* unnecessary basic/redundant questions? Penalize heavily for this inefficiency. High scores require *only* targeted, advanced questions.
5.  **Provide Justification:** Write a 1-2 sentence justification for *each* version *in your persona's voice*, explaining your ratings based *explicitly* on how well it met **your goal** and the criteria below.
6.  **Final Output:** Present the entire output in a single JSON object.

---

**Question Version A:**
{version_a_text}

**Question Version B:**
{version_b_text}

---

**Evaluation JSON (Scores 1-5):**
```json
{{
  "evaluations": [
    {{
      "version": "A",
      "is_original_question": null, // true or false
      "scores": {{
        "goal_achievement_task_success": null,
        "cognitive_contextual_appropriateness": null,
        "clarity_usability": null,
        "perceived_relevance_utility": null
      }},
      "justification": null // Must explain ratings based on persona GOAL.
    }},
    {{
      "version": "B",
      "is_original_question": null, // true or false
      "scores": {{
        "goal_achievement_task_success": null,
        "cognitive_contextual_appropriateness": null,
        "clarity_usability": null,
        "perceived_relevance_utility": null
      }},
      "justification": null // Must explain ratings based on persona GOAL.
    }}
  ],
  "definitions": {{
    "goal_achievement_task_success": "**Goal Achievement / Task Success:** How well does this question/list help *me* achieve *my primary information-seeking goal*? (Layperson Goal: Build foundational understanding, needing orientation. Expert Goal: Find specific, advanced info efficiently, minimizing redundancy). Score 5 = Perfectly achieves my goal.",
    "cognitive_contextual_appropriateness": "**Cognitive/Contextual Appropriateness:** Is the level, complexity, and amount of context provided suitable for *my knowledge level and goal*? (Layperson: Needs foundational context (e.g., 'What is X?') for orientation = High score. Missing context = Low score. Expert: Hates unnecessary foundational context; wants *only* specific info = High score. Extraneous basics increase cognitive load = Low score). Score 5 = Perfectly appropriate context for ME.",
    "clarity_usability": "**Clarity & Usability:** How easy is the question/list for *me* (my persona) to understand, interpret, and potentially use (e.g., in a search)? (Layperson: Prefers simple language, minimal jargon. Expert: Prefers precise clinical terms, values conciseness). Score 5 = Perfectly clear and usable for ME.",
    "perceived_relevance_utility": "**Perceived Relevance & Utility:** How confident am I that this question/list accurately captures my need and will lead to the most accurate, relevant, and useful answers *for my specific goal*? (Layperson: Needs understandable answers, appreciates guidance. Expert: Needs precise, clinically relevant answers). Score 5 = High confidence in getting the right, useful answers FOR ME."
   }}
}}
"""

PDEF_PERSONAS: Dict[str, Tuple[str, str]] = {
    "layperson": ("lay", PDEF_PERSONA_LAYPERSON),
    "expert": ("expert", PDEF_PERSONA_EXPERT),
}
PDEF_KEYS = ["goal_achievement_task_success", "cognitive_contextual_appropriateness",
             "clarity_usability", "perceived_relevance_utility"]
PDEF_SHORT = {"goal_achievement_task_success": "GA", "cognitive_contextual_appropriateness": "CA",
              "clarity_usability": "CU", "perceived_relevance_utility": "PR"}

# ---------------------------------------------------------------------------
# 2c. PAIRWISE PREFERENCE (no criteria)
# ---------------------------------------------------------------------------
PW_SYSTEM = """You will see two lists of questions that a health information website could suggest to a person. Your task is to say which list that person would rather be shown.

{persona_block}

Stay in this role for the whole task. Decide only from what this person knows, needs, and would experience when reading the lists. Do not judge as an AI system or as a medical reviewer."""

PW_USER = '''You need the information asked for in the question below. You may not have written it yourself, but it describes what you want to know.

Question:
"""{original_question}"""

A health information website could show you one of the two lists of suggested questions below.

List A:
{list_a}

List B:
{list_b}

Which list would you rather be shown? Answer from your own point of view. If you have no preference, answer "tie".

Also answer: before reading the lists, how familiar were you with this condition? (1 = not at all, 5 = very familiar)

Return only this JSON object:
{{
  "preference": "A" or "B" or "tie",
  "reason": "<one sentence in your role's own voice>",
  "familiarity_check": <1-5>
}}'''

# Pairs to compare (focal condition first). Each pair is asked in both orders.
PAIRS: List[Tuple[str, str]] = [
    ("ssm", "decomp_base"),
    ("ssm", "def_base"),
    ("ssm", "msm"),
    ("ssm", "ssm_no_focus_type"),
    ("ssm", "ssm_no_ukl"),
    ("ssm", "ssm_no_augmentation"),
    ("ssm", "ssm_always_low"),
    ("ssm", "Gold"),
]

# Specialist perspective: same task as PW_USER, only the judge's role differs (no criteria).
PWX_SYSTEM = """You are an information specialist at a rare disease information service. People send you questions, and you help them find the information they need."""

PWX_USER = '''A person sent the question below. Their situation is described in it.

Question:
"""{original_question}"""

You could give this person one of the two lists of questions below to help them find answers.

List A:
{list_a}

List B:
{list_b}

As a specialist, which list would you rather give this person? If you have no preference, answer "tie".

Return only this JSON object:
{{
  "preference": "A" or "B" or "tie",
  "reason": "<one sentence>"
}}'''

PWX_PERSONAS: Dict[str, Tuple[str, str]] = {"specialist": ("specialist", "")}

# ---------------------------------------------------------------------------
# 2d. ITEMWISE: each suggested question rated on its own (list size does not add up)
# ---------------------------------------------------------------------------
IW_SYSTEM = """You will read questions that a health information website suggested to a person. Your task is to rate each question from that person's point of view.

{persona_block}

Stay in this role for the whole task. Rate only from what this person knows, needs, and would experience. Do not judge as an AI system or as a medical reviewer."""

IW_USER = '''You need the information asked for in the question below. You may not have written it yourself, but it describes what you want to know.

Question:
"""{original_question}"""

A health information website suggested these questions:
{numbered_question_list}

Rate each suggested question on its own: how useful would a good answer to that question be for you? 1 = not useful at all, 5 = very useful. Give one rating for every number from 1 to {n}.

Also answer: before reading the questions, how familiar were you with this condition? (1 = not at all, 5 = very familiar)

Return only this JSON object:
{{
  "ratings": [{rating_template}],
  "familiarity_check": <1-5>
}}'''

IWX_USER = '''A person sent the question below. Their situation is described in it.

Question:
"""{original_question}"""

These questions could be suggested to this person:
{numbered_question_list}

Rate each suggested question on its own: as a specialist, how useful would a good answer to that question be for this person? 1 = not useful at all, 5 = very useful. Give one rating for every number from 1 to {n}.

Return only this JSON object:
{{
  "ratings": [{rating_template}]
}}'''


JSON_REMINDER = "\n\nYour previous reply was not a valid JSON object with all required fields. Reply again with only the JSON object."

# ---------------------------------------------------------------------------
# 3. HELPERS
# ---------------------------------------------------------------------------
_print_lock = threading.Lock()


def log(msg: str) -> None:
    with _print_lock:
        print(time.strftime("%H:%M:%S"), msg, flush=True)


def parse_question_list(x: Any) -> List[str]:
    if isinstance(x, list):
        return [str(q).strip() for q in x if str(q).strip()]
    s = str(x).strip()
    try:
        v = ast.literal_eval(s)
        if isinstance(v, (list, tuple)):
            return [str(q).strip() for q in v if str(q).strip()]
    except Exception:
        pass
    parts = [p.strip() for p in re.split(r"(?<=\?)\s+", s) if p.strip()]
    return parts or [s]


def content_to_text(content: Any) -> str:
    """Reasoning models (e.g. mistral-large-latest) return a list of chunks; keep only text chunks."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for c in content:
            ctype = c.get("type", "text") if isinstance(c, dict) else getattr(c, "type", "text")
            if ctype == "text":
                parts.append(str(c.get("text", "") if isinstance(c, dict) else getattr(c, "text", "")))
        return "".join(parts)
    return str(content)


def extract_json(text: str) -> Any:
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    t = re.sub(r"//[^\n\"]*(?=\n)", "", t)  # PDEF template contains // comments; drop if echoed
    try:
        return json.loads(t)
    except Exception:
        m = re.search(r"\{.*\}", t, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                return None
    return None


def to_score(v: Any) -> Optional[int]:
    try:
        v = int(round(float(v)))
    except (TypeError, ValueError):
        return None
    return v if 1 <= v <= 5 else None


def validate_identity(obj: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(obj, dict):
        return None
    out = {"comment": str(obj.get("comment", ""))}
    for k in ID_KEYS:
        s = to_score(obj.get(k))
        if s is None:
            return None
        out[k] = s
    return out


def validate_pdef(obj: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(obj, dict) or not isinstance(obj.get("evaluations"), list):
        return None
    out = {}
    for ev in obj["evaluations"]:
        if not isinstance(ev, dict) or ev.get("version") not in ("A", "B"):
            continue
        sc = ev.get("scores") or {}
        vals = {PDEF_SHORT[k]: to_score(sc.get(k)) for k in PDEF_KEYS}
        if any(v is None for v in vals.values()):
            continue
        out[ev["version"]] = dict(scores=vals, justification=str(ev.get("justification", "")),
                                  is_original_question=ev.get("is_original_question"))
    return out if {"A", "B"} <= set(out) else None


def validate_pairwise(obj: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(obj, dict):
        return None
    pref = str(obj.get("preference", "")).strip().strip('"').lower()
    pref = {"a": "A", "b": "B", "tie": "tie", "list a": "A", "list b": "B", "no preference": "tie"}.get(pref)
    fam = to_score(obj.get("familiarity_check"))
    if pref is None or fam is None:
        return None
    return {"preference": pref, "reason": str(obj.get("reason", "")), "familiarity_check": fam}


def validate_pairwise_expert(obj: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(obj, dict):
        return None
    pref = str(obj.get("preference", "")).strip().strip('"').lower()
    pref = {"a": "A", "b": "B", "tie": "tie", "list a": "A", "list b": "B", "no preference": "tie"}.get(pref)
    if pref is None:
        return None
    return {"preference": pref, "reason": str(obj.get("reason", "")), "familiarity_check": None}


def make_validate_items(n: int, need_fam: bool):
    def v(obj: Any) -> Optional[Dict[str, Any]]:
        if not isinstance(obj, dict) or not isinstance(obj.get("ratings"), list):
            return None
        got = {}
        for it in obj["ratings"]:
            if not isinstance(it, dict):
                continue
            try:
                k = int(it.get("q"))
            except (TypeError, ValueError):
                continue
            sc = to_score(it.get("score"))
            if 1 <= k <= n and sc is not None:
                got[k] = sc
        if len(got) != n:
            return None
        fam = to_score(obj.get("familiarity_check")) if need_fam else None
        if need_fam and fam is None:
            return None
        return {"scores": [got[k] for k in range(1, n + 1)], "familiarity_check": fam}
    return v


class FatalJudgeError(Exception):
    pass


class Judge:
    def __init__(self, name: str, cfg: Dict[str, Any], mode: str):
        key = os.environ.get(cfg["key_env"])
        if not key:
            raise FatalJudgeError(f"{name}: no API key (set {cfg['key_env']})")
        base_url = os.environ.get(cfg["base_url_env"]) if cfg.get("base_url_env") else None
        if cfg.get("base_url_env") and not base_url:
            raise FatalJudgeError(f"{name}: set {cfg['base_url_env']} to the OpenAI-compatible endpoint")
        self.name = name
        self.model = cfg["model"]
        self.workers = cfg["workers"]
        self.max_tokens = cfg.get("max_tokens", DEFAULT_MAX_TOKENS[mode])
        self.client = OpenAI(api_key=key, base_url=base_url, max_retries=0, timeout=180)
        self._pause_until = 0.0
        self._lock = threading.Lock()
        self.dead: Optional[str] = None

    def pause(self, seconds: float, reason: str) -> None:
        with self._lock:
            until = time.time() + seconds
            if until > self._pause_until:
                self._pause_until = until
                log(f"[{self.name}] pausing {seconds:.0f}s ({reason})")

    def wait_if_paused(self) -> None:
        while True:
            with self._lock:
                remaining = self._pause_until - time.time()
            if remaining <= 0:
                return
            time.sleep(min(remaining, 5))

    @staticmethod
    def _retry_after(err: Exception) -> Optional[float]:
        headers = getattr(getattr(err, "response", None), "headers", None) or {}
        for h in ("retry-after", "x-ratelimit-reset-requests", "x-ratelimit-reset-tokens"):
            v = headers.get(h) if hasattr(headers, "get") else None
            if v:
                m = re.match(r"^\s*([\d.]+)\s*(ms|s|m)?", str(v))
                if m:
                    n, unit = float(m.group(1)), (m.group(2) or "s")
                    return n / 1000 if unit == "ms" else n * 60 if unit == "m" else n
        return None

    def call(self, system: str, user: str, validator) -> Dict[str, Any]:
        parse_failures = 0
        prompt = user
        for attempt in range(1, MAX_ATTEMPTS + 1):
            if self.dead:
                raise FatalJudgeError(self.dead)
            self.wait_if_paused()
            try:
                r = self.client.chat.completions.create(
                    model=self.model,
                    messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                    temperature=TEMPERATURE,
                    top_p=1.0,
                    max_tokens=self.max_tokens,
                    response_format={"type": "json_object"},
                )
                text = content_to_text(r.choices[0].message.content)
                parsed = validator(extract_json(text)) if text.strip() else None
                if parsed:
                    return dict(result=parsed, raw=text, attempts=attempt,
                                served_model=getattr(r, "model", self.model),
                                finish_reason=r.choices[0].finish_reason)
                parse_failures += 1
                if parse_failures > MAX_PARSE_RETRIES:
                    fr = r.choices[0].finish_reason
                    raise ValueError(f"invalid/empty JSON after {parse_failures} replies "
                                     f"(finish_reason={fr}, model={getattr(r, 'model', '?')}): {text[:200]!r}")
                prompt = user + JSON_REMINDER
                continue
            except ValueError:
                raise
            except Exception as e:
                status = getattr(e, "status_code", None)
                msg = str(e)
                low = msg.lower()
                if status in (400, 401, 403, 404) or "invalid api key" in low or "insufficient_quota" in low:
                    self.dead = f"{self.name}: unrecoverable error ({status}): {msg[:200]}"
                    raise FatalJudgeError(self.dead)
                wait = self._retry_after(e)
                if wait is None:
                    wait = BASE_BACKOFF * 2 ** (attempt - 1)
                wait = min(MAX_BACKOFF, wait + random.uniform(0, 3))
                if status == 429 or "rate" in low or (status and status >= 500):
                    self.pause(wait, "rate limit" if status == 429 or "rate" in low else f"error {status}")
                else:
                    log(f"[{self.name}] error {status or type(e).__name__}: {msg[:120]} (attempt {attempt}, retry in {wait:.0f}s)")
                    time.sleep(wait)
        raise RuntimeError(f"{self.name}: gave up after {MAX_ATTEMPTS} attempts")


class Store:
    def __init__(self, outdir: str):
        self.outdir = outdir
        self._locks: Dict[str, threading.Lock] = {}
        self._glock = threading.Lock()
        os.makedirs(outdir, exist_ok=True)

    def path(self, judge: str, cond: str) -> str:
        d = os.path.join(self.outdir, judge)
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, f"{cond}.jsonl")

    def done_keys(self, judge: str, cond: str) -> set:
        p, keys = self.path(judge, cond), set()
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                for line in f:
                    try:
                        r = json.loads(line)
                        keys.add((r["idx"], r["persona"], r["order"]) if "order" in r else (r["idx"], r["persona"]))
                    except Exception:
                        continue
        return keys

    def append(self, judge: str, cond: str, record: Dict[str, Any]) -> None:
        p = self.path(judge, cond)
        with self._glock:
            lock = self._locks.setdefault(p, threading.Lock())
        with lock, open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def log_failure(self, record: Dict[str, Any]) -> None:
        with self._glock, open(os.path.join(self.outdir, "_failures.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------------------
# 4. PROMPT BUILDERS
# ---------------------------------------------------------------------------
def personas_for(mode: str) -> Dict[str, Tuple[str, str]]:
    return PDEF_PERSONAS if mode == "pdef" else PWX_PERSONAS if mode in ("pairwise_expert", "itemwise_expert") else ID_PERSONAS


def shuffled_list(questions: List[str], key: str) -> str:
    qs = list(questions)
    random.Random(f"{SEED}-{key}").shuffle(qs)
    return "\n".join(f"{i}. {q}" for i, q in enumerate(qs, 1))


def build(mode: str, task: Dict[str, Any], persona: str) -> Tuple[str, str, Dict[str, Any]]:
    """Returns (system, user, extra fields to store)."""
    if mode == "identity":
        qs = list(task["questions"])
        random.Random(f"{SEED}-{task['idx']}").shuffle(qs)          # same order across personas/judges
        system = ID_SYSTEM.format(persona_block=ID_PERSONAS[persona][1])
        user = ID_USER.format(original_question=task["oq"],
                              numbered_question_list="\n".join(f"{i}. {q}" for i, q in enumerate(qs, 1)))
        return system, user, {}
    if mode.startswith("itemwise"):
        order = list(range(len(task["questions"])))
        random.Random(f"{SEED}-item-{task['cond']}-{task['idx']}").shuffle(order)   # same order across personas/judges
        qs = [task["questions"][j] for j in order]
        tmpl = ", ".join('{"q": %d, "score": <1-5>}' % k for k in range(1, len(qs) + 1))
        listing = "\n".join(f"{k}. {q}" for k, q in enumerate(qs, 1))
        if mode == "itemwise":
            return (IW_SYSTEM.format(persona_block=ID_PERSONAS[persona][1]),
                    IW_USER.format(original_question=task["oq"], numbered_question_list=listing, n=len(qs), rating_template=tmpl),
                    {"shown_order": order})
        return (PWX_SYSTEM, IWX_USER.format(original_question=task["oq"], numbered_question_list=listing, n=len(qs), rating_template=tmpl),
                {"shown_order": order})
    if mode == "pairwise_expert":
        first, second = (task["c1"], task["c2"]) if task["order"] == 0 else (task["c2"], task["c1"])
        user = PWX_USER.format(original_question=task["oq"],
                               list_a=shuffled_list(task["q"][first], f"{first}-{task['idx']}"),
                               list_b=shuffled_list(task["q"][second], f"{second}-{task['idx']}"))
        return PWX_SYSTEM, user, {"A": first, "B": second}
    if mode == "pairwise":
        first, second = (task["c1"], task["c2"]) if task["order"] == 0 else (task["c2"], task["c1"])
        system = PW_SYSTEM.format(persona_block=ID_PERSONAS[persona][1])
        user = PW_USER.format(original_question=task["oq"],
                              list_a=shuffled_list(task["q"][first], f"{first}-{task['idx']}"),
                              list_b=shuffled_list(task["q"][second], f"{second}-{task['idx']}"))
        return system, user, {"A": first, "B": second}
    # pdef: original format; RQ shown as the original step_3 string, A/B order fixed per (cond, idx)
    rng = random.Random(f"{SEED}-{task['cond']}-{task['idx']}")
    versions = [(task["oq"], "OQ"), (task["rq_raw"], "RQ")]
    rng.shuffle(versions)
    user = PDEF_TASK.format(version_a_text=versions[0][0], version_b_text=versions[1][0])
    return PDEF_PERSONAS[persona][1], user, {"assignment": {"A": versions[0][1], "B": versions[1][1]}}


# ---------------------------------------------------------------------------
# 5. RUN
# ---------------------------------------------------------------------------
def load_tasks(conds: List[str], limit: Optional[int]) -> List[Dict[str, Any]]:
    tasks = []
    for cond in conds:
        fp = FILES.get(cond, "")
        if not fp or not os.path.exists(fp):
            log(f"[skip] {cond}: file not found ({fp})")
            continue
        df = read_table(fp)
        rqc = COND_COL.get(cond, RQ_COL)
        missing = [c for c in (OQ_COL, rqc) if c not in df.columns]
        if missing:
            log(f"[skip] {cond}: missing columns {missing}")
            continue
        if limit:
            df = df.head(limit)
        for i, row in df.iterrows():
            tasks.append(dict(cond=cond, idx=int(i), oq=str(row[OQ_COL]), rq_raw=str(row[rqc]),
                              questions=parse_question_list(row[rqc]),
                              ukl=str(row[UKL_COL]) if UKL_COL in df.columns else ""))
        log(f"[load] {cond}: {len(df)} questions")
    return tasks


def load_pair_tasks(pairs: List[Tuple[str, str]], limit: Optional[int]) -> List[Dict[str, Any]]:
    need = sorted({c for p in pairs for c in p})
    data = {}
    for cond in need:
        fp = FILES.get(cond, "")
        if not fp or not os.path.exists(fp):
            log(f"[skip] {cond}: file not found ({fp})")
            continue
        df = read_table(fp)
        data[cond] = df.head(limit) if limit else df
    tasks = []
    for c1, c2 in pairs:
        if c1 not in data or c2 not in data:
            continue
        d1, d2 = data[c1], data[c2]
        for i in range(min(len(d1), len(d2))):
            oq = str(d1.iloc[i][OQ_COL])
            if oq.strip()[:80] != str(d2.iloc[i][OQ_COL]).strip()[:80]:
                log(f"[warn] {c1}/{c2} row {i}: original questions differ, skipped")
                continue
            q = {c1: parse_question_list(d1.iloc[i][COND_COL.get(c1, RQ_COL)]),
                 c2: parse_question_list(d2.iloc[i][COND_COL.get(c2, RQ_COL)])}
            for order in (0, 1):
                tasks.append(dict(cond=f"{c1}__vs__{c2}", c1=c1, c2=c2, idx=i, order=order, oq=oq, q=q,
                                  questions=q[c1], ukl=str(d1.iloc[i][UKL_COL]) if UKL_COL in d1.columns else ""))
        log(f"[load] {c1} vs {c2}: {min(len(d1), len(d2))} questions x 2 orders")
    return tasks


def run_judge(mode: str, judge: Judge, tasks: List[Dict[str, Any]], store: Store) -> Tuple[int, int]:
    personas = personas_for(mode)
    validator = {"identity": validate_identity, "pdef": validate_pdef, "pairwise": validate_pairwise,
                 "pairwise_expert": validate_pairwise_expert}.get(mode)
    key = (lambda t, p: (t["idx"], p, t["order"])) if mode.startswith("pairwise") else (lambda t, p: (t["idx"], p))
    jobs = []
    for cond in sorted({t["cond"] for t in tasks}):
        done = store.done_keys(judge.name, cond)
        jobs += [(t, p) for t in tasks if t["cond"] == cond for p in personas if key(t, p) not in done]
    total = len(jobs)
    log(f"[{judge.name}] {total} calls to run ({judge.model}, max_tokens {judge.max_tokens}, {judge.workers} workers)")
    if not total:
        return 0, 0
    ok = fail = 0
    consecutive = 0

    def work(t, p):
        if mode.startswith("itemwise") and not t["questions"]:      # empty list: nothing to rate
            store.append(judge.name, t["cond"], dict(mode=mode, cond=t["cond"], judge=judge.name, model=judge.model, idx=t["idx"],
                                                     ukl=t["ukl"], persona=p, persona_group=personas[p][0], n_questions=0,
                                                     item_scores=[], mean_score=None, familiarity_check=None, raw="empty list"))
            return
        system, user, extra = build(mode, t, p)
        v = make_validate_items(len(t["questions"]), mode == "itemwise") if mode.startswith("itemwise") else validator
        res = judge.call(system, user, v)
        rec = dict(mode=mode, cond=t["cond"], judge=judge.name, model=judge.model,
                   served_model=res["served_model"], idx=t["idx"], ukl=t["ukl"],
                   persona=p, persona_group=personas[p][0], n_questions=len(t["questions"]),
                   attempts=res["attempts"], finish_reason=res["finish_reason"],
                   ts=time.strftime("%Y-%m-%d %H:%M:%S"), raw=res["raw"], **extra)
        r = res["result"]
        if mode == "identity":
            rec.update({k: r[k] for k in ID_KEYS}, comment=r["comment"])
        elif mode.startswith("itemwise"):
            shown = extra["shown_order"]                       # rating k refers to original question shown[k-1]
            item = [None] * len(shown)
            for k, j in enumerate(shown):
                item[j] = r["scores"][k]
            rec.update(item_scores=item, mean_score=round(sum(item) / len(item), 4), min_score=min(item), max_score=max(item),
                       familiarity_check=r["familiarity_check"])
        elif mode.startswith("pairwise"):
            winner = {"A": extra["A"], "B": extra["B"], "tie": "tie"}[r["preference"]]
            rec.update(order=t["order"], c1=t["c1"], c2=t["c2"], list_A=extra["A"], list_B=extra["B"],
                       preference=r["preference"], winner=winner, reason=r["reason"],
                       familiarity_check=r["familiarity_check"],
                       nq_c1=len(t["q"][t["c1"]]), nq_c2=len(t["q"][t["c2"]]))
        else:
            for v in ("A", "B"):
                role = extra["assignment"][v]
                rec.update({f"{role}_{k}": s for k, s in r[v]["scores"].items()})
                rec[f"{role}_justification"] = r[v]["justification"]
                rec[f"{role}_pos"] = v
        store.append(judge.name, t["cond"], rec)

    with ThreadPoolExecutor(max_workers=judge.workers) as ex:
        futs = {ex.submit(work, t, p): (t, p) for t, p in jobs}
        for n, fut in enumerate(as_completed(futs), 1):
            t, p = futs[fut]
            try:
                fut.result()
                ok += 1
                consecutive = 0
            except CancelledError:
                continue
            except FatalJudgeError as e:
                fail += 1
                if fail == 1:
                    log(f"[{judge.name}] STOPPED: {e}")
                    for f in futs:          # skip everything still queued for this judge
                        f.cancel()
                continue
            except Exception as e:
                fail += 1
                consecutive += 1
                store.log_failure(dict(mode=mode, judge=judge.name, cond=t["cond"], idx=t["idx"], persona=p,
                                       error=str(e)[:500]))
                if fail <= 3:
                    log(f"[{judge.name}] failure: {str(e)[:300]}")
                if consecutive >= STOP_AFTER_CONSECUTIVE_FAILURES and not judge.dead:
                    judge.dead = f"{judge.name}: {consecutive} consecutive failures. Last: {str(e)[:200]}"
                    log(f"[{judge.name}] STOPPED: {judge.dead}")
            if (n % 50 == 0 or n == total) and not judge.dead:
                log(f"[{judge.name}] {n}/{total} done (ok {ok}, failed {fail})")
    return ok, fail


def build_tidy(mode: str, outdir: str) -> None:
    rows = []
    for p in glob.glob(os.path.join(outdir, "*", "*.jsonl")):
        with open(p, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                r.pop("raw", None)
                r.pop("assignment", None)
                if mode == "identity":
                    r["mean5"] = sum(r[k] for k in ID_KEYS[:5]) / 5
                elif mode.startswith("pairwise") or mode.startswith("itemwise"):
                    if "item_scores" in r:
                        r["item_scores"] = json.dumps(r["item_scores"])
                else:
                    r["RQ_m4"] = sum(r[f"RQ_{k}"] for k in ("GA", "CA", "CU", "PR")) / 4
                    r["OQ_m4"] = sum(r[f"OQ_{k}"] for k in ("GA", "CA", "CU", "PR")) / 4
                rows.append(r)
    if not rows:
        log("[tidy] no results yet")
        return
    keys = ["cond", "judge", "idx", "persona"] + (["order"] if mode.startswith("pairwise") else [])
    df = pd.DataFrame(rows).drop_duplicates(keys, keep="last")
    out = os.path.join(outdir, f"_tidy_{mode}.csv")
    df.to_csv(out, index=False, quoting=csv.QUOTE_NONNUMERIC, encoding="utf-8-sig")
    log(f"[tidy] {len(df)} rows -> {out}")
    log("[tidy] served models:\n" + df.groupby(["judge", "served_model"]).size().to_string())
    if mode.startswith("pairwise"):
        # combine the two orders: a win counts only if both orders agree; otherwise tie
        g = df.pivot_table(index=["cond", "judge", "idx", "persona", "persona_group", "ukl", "c1", "c2"],
                           columns="order", values="winner", aggfunc="first").reset_index()
        if 0 in g and 1 in g:
            g["consistent_winner"] = [a if a == b else "tie" for a, b in zip(g[0], g[1])]
            g["c1_win"] = (g.consistent_winner == g.c1).astype(int)
            g["c2_win"] = (g.consistent_winner == g.c2).astype(int)
            out2 = os.path.join(outdir, "_pairs_combined.csv")
            g.drop(columns=[0, 1]).to_csv(out2, index=False, encoding="utf-8-sig")
            summ = g.groupby(["judge", "cond", "persona_group"])[["c1_win", "c2_win"]].mean().round(3)
            summ["tie"] = (1 - summ.c1_win - summ.c2_win).round(3)
            log("[pairwise] share of questions where c1 wins / c2 wins / tie (both orders combined):\n" + summ.to_string())
            pos = df.groupby("judge").preference.value_counts(normalize=True).round(3)
            log("[pairwise] position check (share of A / B / tie answers):\n" + pos.to_string())
    if mode.startswith("itemwise"):
        log("[itemwise] mean per-question score by condition and persona group:\n"
            + df.groupby(["judge", "cond", "persona_group"])["mean_score"].mean().unstack().round(2).to_string())
    if mode in ("identity", "pairwise", "itemwise"):
        log("[check] mean familiarity (lay <= 2, expert >= 4):\n"
            + df.groupby(["judge", "persona_group"])["familiarity_check"].mean().round(2).to_string())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--conditions", default=None, help="JSON file: condition name -> table path")
    ap.add_argument("--mode", choices=["identity", "pdef", "pairwise", "pairwise_expert", "itemwise", "itemwise_expert"], default="pairwise")
    ap.add_argument("--judges", nargs="+", default=list(JUDGES), choices=list(JUDGES))
    ap.add_argument("--files", nargs="+", default=None, choices=list(FILES),
                    help="conditions to rate (identity/pdef: all; itemwise: ITEM_CONDS)")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--pairs", nargs="+", default=None,
                    help="pairwise only: pairs as c1:c2 (e.g. ssm:ssm_no_ukl ssm:def_base); default = PAIRS")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--tidy-only", action="store_true")
    args = ap.parse_args()

    outdir = os.path.join(BASE_DIR, f"persona_eval_{args.mode}")
    if args.tidy_only:
        build_tidy(args.mode, outdir)
        return

    if args.mode.startswith("pairwise"):
        pairs = [tuple(p.split(":")) for p in args.pairs] if args.pairs else PAIRS
        tasks = load_pair_tasks(pairs, args.limit)
    else:
        files = args.files or (ITEM_CONDS if args.mode.startswith("itemwise") else [c for c in FILES if c != "Gold"])
        tasks = load_tasks(files, args.limit)
    if not tasks:
        sys.exit("No tasks loaded. Check the --conditions file and the condition names.")
    if args.dry_run:
        p0 = next(iter(personas_for(args.mode)))
        s, u, extra = build(args.mode, tasks[0], p0)
        print("=== SYSTEM ===\n" + s + "\n\n=== USER ===\n" + u + (f"\n\n{extra}" if extra else ""))
        n = len(tasks) * len(personas_for(args.mode)) * len(args.judges)
        print(f"\n{len(tasks)} questions x {len(personas_for(args.mode))} personas x {len(args.judges)} judges = {n} calls")
        return

    store = Store(outdir)
    judges = []
    for name in args.judges:
        try:
            judges.append(Judge(name, JUDGES[name], args.mode))
        except FatalJudgeError as e:
            log(f"[skip judge] {e}")
    if not judges:
        sys.exit("No judge could be initialised.")

    with ThreadPoolExecutor(max_workers=len(judges)) as ex:
        futs = {ex.submit(run_judge, args.mode, j, tasks, store): j.name for j in judges}
        for fut in as_completed(futs):
            name = futs[fut]
            try:
                ok, fail = fut.result()
                log(f"[{name}] finished: ok {ok}, failed {fail}")
            except Exception as e:
                log(f"[{name}] crashed: {e}")

    build_tidy(args.mode, outdir)
    log("Done. Re-run the same command to retry anything that failed.")


if __name__ == "__main__":
    main()
