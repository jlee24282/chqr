"""Thin client for OpenAI-compatible chat APIs.

Keys are read from the environment only (see .env.example). Nothing in this repository
stores a key in code.
"""
from __future__ import annotations

import json
import os
import random
import re
import time

try:  # optional: load a local .env file if python-dotenv is installed
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# provider -> (environment variable holding the key, environment variable holding the base URL)
PROVIDERS = {
    "openai": ("OPENAI_API_KEY", None),
    "llama": ("LLAMA_API_KEY", "LLAMA_BASE_URL"),
}


def make_client(provider: str = "openai"):
    from openai import OpenAI
    key_env, url_env = PROVIDERS[provider]
    key = (os.environ.get(key_env) or "").strip()
    if not key:
        raise SystemExit(f"{key_env} is not set. Copy .env.example to .env or export it.")
    base_url = None
    if url_env:
        base_url = (os.environ.get(url_env) or "").strip() or None
    if url_env and not base_url:
        raise SystemExit(f"{url_env} is not set: give the OpenAI-compatible endpoint for {provider}.")
    return OpenAI(api_key=key, base_url=base_url, max_retries=0, timeout=180)


def chat(client, model: str, system: str, user: str, temperature: float = 1.0,
         max_tokens: int = 1000, attempts: int = 6) -> str:
    """One chat completion with exponential backoff on transient errors."""
    delay = 5.0
    for i in range(attempts):
        try:
            r = client.chat.completions.create(
                model=model,
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": user}],
                temperature=temperature,
                max_completion_tokens=max_tokens,
            )
            return r.choices[0].message.content or ""
        except Exception as e:  # noqa: BLE001  (rate limits, timeouts, 5xx)
            if i == attempts - 1:
                raise
            wait = min(delay * (2 ** i), 300) * (0.5 + random.random())
            print(f"    {type(e).__name__}: retrying in {wait:.0f}s")
            time.sleep(wait)
    return ""


_QKEYS = ("reformulated_questions", "refined_questions", "selected_questions",
          "final_question_list", "step_3", "questions")


def _json_objects(text: str):
    """Every well-formed top-level {...} block in text, parsed."""
    out, depth, start = [], 0, None
    for i, ch in enumerate(text):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}" and depth:
            depth -= 1
            if depth == 0 and start is not None:
                try:
                    out.append(json.loads(text[start:i + 1]))
                except json.JSONDecodeError:
                    pass
                start = None
    return out


def parse_reformulation(content: str) -> tuple[list[str], str]:
    """Return (questions, knowledge_level) from a model reply.

    Accepts the JSON formats the prompts ask for; falls back to numbered or bulleted
    lines that end in a question mark (Decomp-Base asks for no format at all).
    """
    txt = re.sub(r"^```(?:json)?|```$", "", (content or "").strip(), flags=re.M).strip()
    for obj in _json_objects(txt):
        if not isinstance(obj, dict):
            continue
        for k in _QKEYS:
            qs = obj.get(k)
            if isinstance(qs, list) and qs:
                qs = [q.get("q", "") if isinstance(q, dict) else q for q in qs]
                ukl = ((obj.get("inferred_attributes") or {}).get("knowledge_level")
                       or obj.get("knowledge_level") or "")
                return [str(q).strip() for q in qs if str(q).strip()], str(ukl).upper().strip()
    lines = [re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line).strip() for line in txt.splitlines()]
    return [line for line in lines if line.endswith("?")], ""


def parse_label_list(content: str) -> list[str]:
    """Recognisers answer with a JSON list such as ["Symptom"]."""
    m = re.search(r"\[.*?\]", content or "", flags=re.S)
    if m:
        try:
            v = json.loads(m.group(0))
            return [str(x).strip() for x in v if str(x).strip()]
        except json.JSONDecodeError:
            pass
    return []


def parse_ukl(content: str) -> str:
    """UKL recogniser answers 'KNOWLEDGE LEVEL: LOW|HIGH ...'; empty string if neither."""
    t = (content or "").upper()
    m = re.search(r"KNOWLEDGE[ _]LEVEL\W*(LOW|HIGH)", t) or re.search(r"\b(LOW|HIGH)\b", t)
    return m.group(1) if m else ""
