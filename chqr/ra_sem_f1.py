"""Redundancy-Aware Semantic F1 (RA-Sem-F1) for sets of reformulated questions.

Scores a generated set G against a reference set S (Lee et al., ICNLP 2026):

  1. Deduplicate.  Walk G in generation order and keep a question only if its cosine
     similarity to every question already kept is below tau_dedup (BioLORD-2023, 0.85).
     The kept questions form G'.
  2. Match.        A pair (g', s) is admissible if its cosine similarity under the matching
     encoder clears tau_match (bge-medical-small-en-v1.5, 0.67).
  3. Score.        Many-to-many (as published): Pre = share of G' with any admissible s,
                   Rec = share of S with any admissible g'.
                   One-to-one: a maximum-cardinality bipartite matching M over the admissible
                   pairs; Pre = |M| / |G'|, Rec = |M| / |S|.
                   F1 is the harmonic mean; all three are 0 when G' or S is empty.
     Sem-F1 is the same many-to-many score computed on G without step 1.

Both thresholds were calibrated on a paraphrase / Type-contrast benchmark of consumer health
questions; recalibrate them before applying the metric to another domain.

Command line (scores every row of a table; needs torch and sentence-transformers):

    python -m chqr.ra_sem_f1 --input outputs/generation/ssm_run1.csv \
        --gen-col generated --ref-col reference --out outputs/ssm_scores.csv
"""
from __future__ import annotations

import argparse
import os
from typing import Callable, Sequence

import numpy as np
import pandas as pd

from .io_utils import parse_question_list, read_table, write_table

TAU_DEDUP = 0.85
TAU_MATCH = 0.67
DEDUP_MODEL = os.environ.get("CHQR_DEDUP_MODEL", "FremyCompany/BioLORD-2023")
MATCH_MODEL = os.environ.get("CHQR_MATCH_MODEL", "aleynahukmet/bge-medical-small-en-v1.5")

Embed = Callable[[Sequence[str]], np.ndarray]   # texts -> L2-normalised rows


class Encoders:
    """The two sentence encoders, loaded once."""

    def __init__(self, device: str | None = None,
                 dedup_model: str = DEDUP_MODEL, match_model: str = MATCH_MODEL):
        from sentence_transformers import SentenceTransformer
        import torch
        dev = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self._dedup = SentenceTransformer(dedup_model, device=dev)
        self._match = SentenceTransformer(match_model, device=dev)

    @staticmethod
    def _enc(model, texts):
        return model.encode(list(texts), convert_to_numpy=True, normalize_embeddings=True,
                            batch_size=64, show_progress_bar=False)

    def dedup(self, texts: Sequence[str]) -> np.ndarray:
        return self._enc(self._dedup, texts)

    def match(self, texts: Sequence[str]) -> np.ndarray:
        return self._enc(self._match, texts)


def dedup_greedy(emb: np.ndarray, tau: float = TAU_DEDUP) -> list[int]:
    """Indices kept by greedy deduplication in generation order."""
    kept: list[int] = []
    for i, e in enumerate(emb):
        if all(float(e @ emb[k]) < tau for k in kept):
            kept.append(i)
    return kept


def max_bipartite_matching(adj: np.ndarray) -> int:
    """Size of a maximum-cardinality matching on a boolean |G'| x |S| matrix (Kuhn's
    augmenting paths; the matrices are a few rows and columns)."""
    n_g, n_s = adj.shape
    match_s = [-1] * n_s

    def assign(g: int, seen: list[bool]) -> bool:
        for s in range(n_s):
            if adj[g, s] and not seen[s]:
                seen[s] = True
                if match_s[s] == -1 or assign(match_s[s], seen):
                    match_s[s] = g
                    return True
        return False

    return sum(assign(g, [False] * n_s) for g in range(n_g))


def _f1(p: float, r: float) -> float:
    return 2 * p * r / (p + r) if (p + r) > 0 else 0.0


def score_set(generated: Sequence[str], reference: Sequence[str],
              embed_dedup: Embed, embed_match: Embed,
              tau_dedup: float = TAU_DEDUP, tau_match: float = TAU_MATCH) -> dict:
    """RA-Sem-F1 for one generated set, under both matching rules, plus Sem-F1."""
    G = [q for q in generated if str(q).strip()]
    S = [q for q in reference if str(q).strip()]
    row = dict(n_gen=len(G), n_uniq=0, n_ref=len(S),
               pre=0.0, rec=0.0, ra_sem_f1=0.0,
               pre_1to1=0.0, rec_1to1=0.0, ra_sem_f1_1to1=0.0,
               sem_f1=0.0)
    if not G or not S:
        return row
    keep = dedup_greedy(embed_dedup(G), tau_dedup)
    adj_all = (embed_match(G) @ embed_match(S).T) >= tau_match
    adj = adj_all[keep]

    p, r = float(adj.any(axis=1).mean()), float(adj.any(axis=0).mean())
    m = max_bipartite_matching(np.asarray(adj, dtype=bool))
    p1, r1 = m / len(keep), m / len(S)
    p0, r0 = float(adj_all.any(axis=1).mean()), float(adj_all.any(axis=0).mean())
    row.update(n_uniq=len(keep), pre=p, rec=r, ra_sem_f1=_f1(p, r),
               pre_1to1=p1, rec_1to1=r1, ra_sem_f1_1to1=_f1(p1, r1), sem_f1=_f1(p0, r0))
    return row


def score_table(df: pd.DataFrame, enc: Encoders, gen_col: str = "generated",
                ref_col: str = "reference") -> pd.DataFrame:
    rows = []
    for i, r in df.iterrows():
        G = parse_question_list(r[gen_col])
        S = parse_question_list(r[ref_col])   # a list literal, or one string of questions
        rows.append(dict(idx=i, **score_set(G, S, enc.dedup, enc.match)))
    return pd.DataFrame(rows)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True)
    ap.add_argument("--gen-col", default="generated")
    ap.add_argument("--ref-col", default="reference")
    ap.add_argument("--out", required=True, help="per-question scores (CSV)")
    ap.add_argument("--device", default=None)
    a = ap.parse_args(argv)

    df = read_table(a.input)
    for c in (a.gen_col, a.ref_col):
        if c not in df.columns:
            raise SystemExit(f"{a.input} has no column {c!r} (got {list(df.columns)})")
    per = score_table(df, Encoders(a.device), a.gen_col, a.ref_col)
    write_table(per, a.out)
    m = per.mean(numeric_only=True)
    print(f"{len(per)} questions   RA-Sem-F1 {m.ra_sem_f1:.4f} (Pre {m.pre:.4f}, Rec {m.rec:.4f})   "
          f"one-to-one {m.ra_sem_f1_1to1:.4f}   Sem-F1 {m.sem_f1:.4f}   "
          f"|G| {m.n_gen:.2f}  |G'| {m.n_uniq:.2f}  |S| {m.n_ref:.2f}")


if __name__ == "__main__":
    main()
