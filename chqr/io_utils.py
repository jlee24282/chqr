"""Reading and writing the tables the scripts exchange (CSV or Excel)."""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pandas as pd


def read_table(path: str | Path) -> pd.DataFrame:
    path = Path(path)
    if path.suffix.lower() in (".xlsx", ".xls"):
        return pd.read_excel(path)
    return pd.read_csv(path)


def write_table(df: pd.DataFrame, path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() in (".xlsx", ".xls"):
        df.to_excel(path, index=False)
    else:
        df.to_csv(path, index=False)


def parse_question_list(x) -> list[str]:
    """A generated set stored as a JSON or Python list literal; otherwise split on '?'."""
    if isinstance(x, (list, tuple)):
        return [str(q).strip() for q in x if str(q).strip()]
    s = "" if x is None else str(x).strip()
    if not s or s.lower() == "nan":
        return []
    for loader in (json.loads, ast.literal_eval):
        try:
            v = loader(s)
            if isinstance(v, (list, tuple)):
                return [str(q).strip() for q in v if str(q).strip()]
        except (ValueError, SyntaxError, json.JSONDecodeError):
            pass
    return split_questions(s)


def split_questions(s: str) -> list[str]:
    """A reference set stored as one string of concatenated questions."""
    parts = re.split(r"(?<=\?)\s+", str(s).strip())
    return [p.strip() for p in parts if p.strip() and p.strip().lower() != "nan"]
