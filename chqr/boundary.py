"""Answer-grounded boundary check.

Asks, for each generated question, whether the answer material written for the original
question answers it. A question that no section of that material answers falls outside the
boundary. This operationalises forward entailment as answerability: it is a proxy, and only
contrasts between systems scored against the same material are interpretable, not absolute
rates.

    forward(q)  = max over answer sections of score(q, section)
    outside(q)  = forward(q) < tau

Scoring is per (question, section), never against the concatenated material, because most
pools exceed a 512-token window and chunked evaluators are biased toward "unattributable".

Two instruments are provided, with the thresholds calibrated in the dissertation on held-out
cases (Youden's J against own-case positives and same-disease hard negatives):

    qwen       Qwen/Qwen3-Reranker-0.6B, yes-probability          tau = 0.9946
    biencoder  aleynahukmet/bge-medical-small-en-v1.5, (cos+1)/2   tau = 0.8461

The reranker's scores are compressed near 1.0, so the decision is sensitive to tau; report
contrasts across a grid of thresholds (see `threshold_grid`) and recalibrate with
`calibrate` before using another corpus.

Input for the command line: a JSON-lines file, one object per original question, with
"generated": [questions] and "sections": [answer passages].

    python -m chqr.boundary --input cases.jsonl --backend qwen --out boundary_scores.csv
"""
from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd

TAU = {"qwen": 0.9946, "biencoder": 0.8461}


def _chunks(xs, n):
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


class BiEncoder:
    name = "biencoder"

    def __init__(self, model: str = "aleynahukmet/bge-medical-small-en-v1.5", device=None):
        from sentence_transformers import SentenceTransformer
        import torch
        dev = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.m = SentenceTransformer(model, device=dev)
        self.cache: dict[str, np.ndarray] = {}

    def score_many(self, pairs):
        todo = list({t for q, p in pairs for t in (q, p)} - set(self.cache))
        if todo:
            E = self.m.encode(todo, normalize_embeddings=True, batch_size=128, show_progress_bar=False)
            self.cache.update(zip(todo, E))
        return [float((self.cache[q] * self.cache[p]).sum() + 1) / 2 for q, p in pairs]


class QwenReranker:
    """Qwen3-Reranker read as P(yes) at the last position, following the model card."""
    name = "qwen"
    INSTRUCT = "Given a consumer health question, judge whether the passage answers it"
    PREFIX = ('<|im_start|>system\nJudge whether the Document meets the requirements based '
              'on the Query and the Instruct provided. Note that the answer can only be '
              '"yes" or "no".<|im_end|>\n<|im_start|>user\n')
    SUFFIX = "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"

    def __init__(self, model: str = "Qwen/Qwen3-Reranker-0.6B", device=None, batch: int = 16,
                 max_length: int = 2048, instruct: str | None = None):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        self.torch = torch
        self.cuda = device != "cpu" and torch.cuda.is_available()
        self.tok = AutoTokenizer.from_pretrained(model, padding_side="left")
        self.m = AutoModelForCausalLM.from_pretrained(
            model, torch_dtype=torch.float16 if self.cuda else torch.float32).eval()
        if self.cuda:
            self.m = self.m.cuda()
        self.yes = self.tok.convert_tokens_to_ids("yes")
        self.no = self.tok.convert_tokens_to_ids("no")
        self.pre = self.tok.encode(self.PREFIX, add_special_tokens=False)
        self.suf = self.tok.encode(self.SUFFIX, add_special_tokens=False)
        self.instruct = instruct or self.INSTRUCT
        self.batch, self.maxlen = batch, max_length

    def _ids(self, q, d):
        body = f"<Instruct>: {self.instruct}\n<Query>: {q}\n<Document>: {d}"
        ids = self.tok.encode(body, add_special_tokens=False, truncation=True,
                              max_length=self.maxlen - len(self.pre) - len(self.suf))
        return self.pre + ids + self.suf

    def score_many(self, pairs):
        out = []
        for part in _chunks(pairs, self.batch):
            enc = self.tok.pad({"input_ids": [self._ids(q, d) for q, d in part]},
                               padding=True, return_tensors="pt")
            if self.cuda:
                enc = {k: v.cuda() for k, v in enc.items()}
            with self.torch.no_grad():
                z = self.m(**enc).logits[:, -1, :]
            two = self.torch.stack([z[:, self.no], z[:, self.yes]], dim=1)
            out += self.torch.nn.functional.log_softmax(two.float(), dim=1)[:, 1].exp().cpu().tolist()
        return out


BACKENDS = {"qwen": QwenReranker, "biencoder": BiEncoder}


def forward_scores(backend, generated: list[str], sections: list[str]) -> list[float]:
    """Best section score for each generated question (0.0 if there is no material)."""
    if not generated or not sections:
        return [0.0] * len(generated)
    pairs = [(q, s) for q in generated for s in sections]
    sc = np.asarray(backend.score_many(pairs)).reshape(len(generated), len(sections))
    return sc.max(axis=1).tolist()


def auc(pos, neg) -> float:
    v = np.concatenate([pos, neg])
    y = np.concatenate([np.ones(len(pos)), np.zeros(len(neg))])
    r = pd.Series(v).rank().to_numpy()
    return float((r[y == 1].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def calibrate(pos, neg) -> tuple[float, float]:
    """Threshold maximising Youden's J on positive and negative scores, with its balanced
    accuracy. The same rule calibrates tau_match for RA-Sem-F1."""
    pos, neg = np.asarray(pos), np.asarray(neg)
    best = (-1.0, 0.5, 0.0)
    for t in np.unique(np.concatenate([pos, neg])):
        tpr, fpr = (pos >= t).mean(), (neg >= t).mean()
        if tpr - fpr > best[0]:
            best = (tpr - fpr, float(t), 0.5 * (tpr + 1 - fpr))
    return best[1], best[2]


def threshold_grid(pos, neg, quantiles=(0.10, 0.25, 0.50, 0.75, 0.90)) -> list[float]:
    """Thresholds spanning the hard-negative and positive score quantiles."""
    return sorted({float(np.quantile(neg, q)) for q in quantiles} |
                  {float(np.quantile(pos, q)) for q in quantiles})


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, help="JSON lines with 'generated' and 'sections'")
    ap.add_argument("--backend", default="qwen", choices=list(BACKENDS))
    ap.add_argument("--tau", type=float, default=None, help="default: the calibrated value")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)

    tau = TAU[a.backend] if a.tau is None else a.tau
    backend = BACKENDS[a.backend]()
    rows = []
    with open(a.input, encoding="utf-8") as f:
        for idx, line in enumerate(f):
            case = json.loads(line)
            gen, sec = case.get("generated") or [], case.get("sections") or []
            for q, s in zip(gen, forward_scores(backend, gen, sec)):
                rows.append(dict(idx=case.get("id", idx), question=q, forward=s, outside=s < tau))
    df = pd.DataFrame(rows)
    df.to_csv(a.out, index=False)
    print(f"{df.idx.nunique()} cases, {len(df)} questions, {df.outside.mean():.1%} outside at tau = {tau}")


if __name__ == "__main__":
    main()
