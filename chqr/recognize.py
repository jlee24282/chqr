"""Upstream recognition of Focus, Type and UKL, as consumed by the multi-step model (MSM).

    python -m chqr.recognize --input examples/questions.csv --out outputs/with_attributes.csv

Runs the three recognisers of the dissertation (Focus, multi-label Type, UKL) at
temperature 0 and adds the columns `focus`, `types` and `ukl`. Use --tasks to run a subset,
and --type-single for the single-label Type prompt.
"""
from __future__ import annotations

import argparse
import json

from . import llm
from .io_utils import read_table, write_table
from .prompts import recognition_prompt


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tasks", nargs="+", default=["focus", "type", "ukl"], choices=["focus", "type", "ukl"])
    ap.add_argument("--type-single", action="store_true")
    ap.add_argument("--model", default="gpt-4o-2024-08-06")
    ap.add_argument("--provider", default="openai", choices=list(llm.PROVIDERS))
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args(argv)

    df = read_table(a.input)
    if a.limit:
        df = df.head(a.limit)
    client = llm.make_client(a.provider)
    for task in a.tasks:
        key = "type_single" if (task == "type" and a.type_single) else task
        system = recognition_prompt(key)
        col = {"focus": "focus", "type": "types", "ukl": "ukl"}[task]
        vals = []
        for i, q in enumerate(df["question"].astype(str), 1):
            user = f"Input: {json.dumps(q, ensure_ascii=False)}\nOutput:" if task != "ukl" else q
            content = llm.chat(client, a.model, system, user, temperature=0.0, max_tokens=200)
            if task == "ukl":
                vals.append(llm.parse_ukl(content) or "LOW")   # the prompt's own default
            else:
                vals.append(json.dumps(llm.parse_label_list(content), ensure_ascii=False))
            if i % 50 == 0:
                print(f"  {task}: {i}/{len(df)}")
        df[col] = vals
        print(f"  {task}: done")
    write_table(df, a.out)
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
