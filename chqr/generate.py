"""Generate reformulated question sets for one condition.

    python -m chqr.generate --condition ssm --input examples/questions.csv --out outputs/gen
    python -m chqr.generate --condition msm --input questions_with_attributes.csv --runs 3

Input: a CSV or Excel file with a `question` column. MSM conditions also need the columns
their prompt is given (`ukl`, `focus`, `types`); `python -m chqr.recognize` produces them.
Any `reference` column is carried through so the output can be scored directly.

Output: <out>/<condition>_run<k>.csv with columns question, generated (JSON list), ukl and
the carried-through columns, plus <out>/<condition>.jsonl holding every raw reply. Re-running
the same command resumes where it stopped.

Defaults follow the reproducible setting of the dissertation: the pinned snapshot
gpt-4o-2024-08-06, temperature 1.0, 1,000 completion tokens.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import pandas as pd

from . import llm
from .io_utils import read_table, write_table
from .prompts import CONDITIONS, system_prompt, user_message


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--condition", required=True, choices=list(CONDITIONS))
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", default="outputs/generation")
    ap.add_argument("--model", default="gpt-4o-2024-08-06")
    ap.add_argument("--provider", default="openai", choices=list(llm.PROVIDERS))
    ap.add_argument("--temperature", type=float, default=1.0)
    ap.add_argument("--max-tokens", type=int, default=1000)
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--limit", type=int, default=0, help="first N questions only")
    ap.add_argument("--dry-run", action="store_true", help="print the first prompt and exit")
    a = ap.parse_args(argv)

    df = read_table(a.input)
    if "question" not in df.columns:
        raise SystemExit(f"{a.input} has no 'question' column (got {list(df.columns)})")
    if a.limit:
        df = df.head(a.limit)
    system = system_prompt(a.condition)
    needs = CONDITIONS[a.condition][1]
    try:
        users = [user_message(a.condition, str(r["question"]), {k: r.get(k, "") for k in needs})
                 for _, r in df.iterrows()]
    except ValueError as e:
        raise SystemExit(f"{e}\nRun `python -m chqr.recognize` first to add the columns {list(needs)}.")

    if a.dry_run:
        print("=== SYSTEM ===\n" + system + "\n\n=== USER ===\n" + users[0])
        print(f"\n{len(users)} questions x {a.runs} run(s)")
        return

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    raw_path = out / f"{a.condition}.jsonl"
    done = {}
    if raw_path.exists():
        for line in raw_path.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
                done[(r["run"], r["idx"])] = r
            except (json.JSONDecodeError, KeyError):
                pass
        print(f"resuming: {len(done)} replies already recorded")

    client = llm.make_client(a.provider)
    todo = [(run, i) for run in range(1, a.runs + 1) for i in range(len(df)) if (run, i) not in done]
    print(f"{len(todo)} calls ({a.condition}, {a.model}, T={a.temperature})")
    t0 = time.time()
    with raw_path.open("a", encoding="utf-8") as f:
        for n, (run, i) in enumerate(todo, 1):
            content = llm.chat(client, a.model, system, users[i], a.temperature, a.max_tokens)
            qs, ukl = llm.parse_reformulation(content)
            rec = dict(run=run, idx=i, condition=a.condition, model=a.model,
                       question=str(df.iloc[i]["question"]), generated=qs, ukl=ukl, raw=content)
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            done[(run, i)] = rec
            if n % 25 == 0 or n == len(todo):
                el = time.time() - t0
                print(f"  {n}/{len(todo)}  {el / 60:.1f} min elapsed")

    carry = [c for c in df.columns if c != "question"]
    for run in range(1, a.runs + 1):
        rows = [done.get((run, i)) for i in range(len(df))]
        if any(r is None for r in rows):
            print(f"  run {run}: incomplete, table not written")
            continue
        t = pd.DataFrame({"question": [r["question"] for r in rows],
                          "generated": [json.dumps(r["generated"], ensure_ascii=False) for r in rows],
                          "ukl": [r["ukl"] for r in rows]})
        for c in carry:
            if c not in t.columns:
                t[c] = df[c].values
        path = out / f"{a.condition}_run{run}.csv"
        write_table(t, path)
        empty = sum(1 for r in rows if not r["generated"])
        print(f"  wrote {path}  (mean {t.generated.map(lambda s: len(json.loads(s))).mean():.2f} questions/set"
              + (f", {empty} empty" if empty else "") + ")")


if __name__ == "__main__":
    main()
