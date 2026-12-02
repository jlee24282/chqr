"""Paired tests used throughout the evaluation.

    python -m chqr.stats paired a_scores.csv b_scores.csv --col ra_sem_f1

All contrasts are paired by question and tested with a two-sided sign-flip permutation test;
families of contrasts are Holm-corrected.
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd


def signflip(diffs, n_resamples: int = 10_000, seed: int = 0) -> tuple[float, float]:
    """Two-sided sign-flip permutation test on paired differences.
    Returns (mean difference, p) with the +1 correction, so p >= 1 / (n_resamples + 1)."""
    d = np.asarray(diffs, dtype=float)
    d = d[~np.isnan(d)]
    obs = float(d.mean())
    rng = np.random.default_rng(seed)
    flips = rng.choice([-1.0, 1.0], size=(n_resamples, d.size))
    null = (flips * d).mean(axis=1)
    p = (np.sum(np.abs(null) >= abs(obs) - 1e-15) + 1) / (n_resamples + 1)
    return obs, float(p)


def holm(pvalues) -> np.ndarray:
    """Holm step-down adjusted p-values."""
    p = np.asarray(pvalues, dtype=float)
    order = np.argsort(p)
    out, running = np.empty_like(p), 0.0
    for rank, i in enumerate(order):
        running = max(running, (len(p) - rank) * p[i])
        out[i] = min(running, 1.0)
    return out


def did_permutation(items: pd.DataFrame, n_resamples: int = 5_000, n_boot: int = 2_000,
                    seed: int = 0) -> dict:
    """Overview x knowledge-level interaction in itemwise ratings.

    `items` has one row per rated question with columns:
        qid       id of the original question (the unit that is permuted and resampled)
        low       True if that question is Low-UKL
        overview  True if the rated question is an overview question
        score     the rating

    DiD = (mean overview - mean other | Low) - (mean overview - mean other | High).
    The p-value shuffles the Low/High label across original questions; the interval is a
    percentile bootstrap over original questions.
    """
    g = items.groupby(["qid", "overview"]).score.agg(["sum", "count"]).unstack(fill_value=0)
    lab = items.groupby("qid").low.first().reindex(g.index).to_numpy(bool)
    so, co = g[("sum", True)].to_numpy(), g[("count", True)].to_numpy()
    sn, cn = g[("sum", False)].to_numpy(), g[("count", False)].to_numpy()

    def did(low, idx=slice(None)):
        a, b, c, d = so[idx], co[idx], sn[idx], cn[idx]
        hi = ~low
        return (a[low].sum() / b[low].sum() - c[low].sum() / d[low].sum()) - \
               (a[hi].sum() / b[hi].sum() - c[hi].sum() / d[hi].sum())

    rng = np.random.default_rng(seed)
    obs = did(lab)
    perm = np.array([did(rng.permutation(lab)) for _ in range(n_resamples)])
    p = max(float(np.mean(np.abs(perm) >= abs(obs))), 1 / n_resamples)
    n = len(lab)
    boots = []
    for _ in range(n_boot):
        k = rng.integers(0, n, n)
        boots.append(did(lab[k], k))
    return dict(did=float(obs), ci_low=float(np.percentile(boots, 2.5)),
                ci_high=float(np.percentile(boots, 97.5)), p=p)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("paired", help="A minus B on a per-question score column")
    p.add_argument("a")
    p.add_argument("b")
    p.add_argument("--col", default="ra_sem_f1")
    p.add_argument("--resamples", type=int, default=10_000)
    p.add_argument("--seed", type=int, default=0)
    a = ap.parse_args(argv)
    A, B = pd.read_csv(a.a), pd.read_csv(a.b)
    if len(A) != len(B):
        raise SystemExit("the two files must score the same questions in the same order")
    obs, pval = signflip(A[a.col].to_numpy() - B[a.col].to_numpy(), a.resamples, a.seed)
    print(f"{a.col}: A {A[a.col].mean():.4f}  B {B[a.col].mean():.4f}  A-B {obs:+.4f}  p = {pval:.4f}  (n = {len(A)})")


if __name__ == "__main__":
    main()
