"""Prompt registry.

Every reformulation prompt in this folder is the system prompt that was executed for the
condition of the same name, copied byte for byte from the experiment harness. Only the user
message is built here.

Single-step conditions (Decomp-Base, Def-Base, the SSM and its ablations) receive the
question alone and infer Focus, Type and UKL inside the call where their prompt asks for it.
Multi-step conditions (the MSM and its ablations) receive pre-computed attributes in the
user message, after the question, in the order KNOWLEDGE_LEVEL, Focus, Type.
"""
from __future__ import annotations

from pathlib import Path

_DIR = Path(__file__).resolve().parent

# condition id -> (display name, attributes the user message carries)
CONDITIONS = {
    "decomp_base":             ("Decomp-Base", ()),
    "def_base":                ("Def-Base", ()),
    "ssm":                     ("SSM", ()),
    "msm":                     ("MSM", ("ukl", "focus", "types")),
    "ssm_no_focus_type":       ("-Focus/Type (SSM)", ()),
    "ssm_no_focus_type_clean": ("-Focus/Type (SSM, pre-specified ablation)", ()),
    "msm_no_focus_type":       ("-Focus/Type (MSM)", ("ukl",)),
    "ssm_no_ukl":              ("-UKL (SSM)", ()),
    "msm_no_ukl":              ("-UKL (MSM)", ("focus", "types")),
    "ssm_no_augmentation":     ("-Augmentation (SSM)", ()),
    "msm_no_augmentation":     ("-Augmentation (MSM)", ("ukl", "focus", "types")),
    "ssm_always_low":          ("Always-LOW (SSM)", ()),
    "msm_always_low":          ("Always-LOW (MSM)", ("focus", "types")),
}

# The 39 canonical Types of the unified taxonomy (Lee et al., 2024).
TYPE_TAXONOMY = [
    "action", "alternative", "appearance", "association", "availability", "brand names",
    "cause", "combination", "comparison", "complication", "considerations",
    "contraindication", "diagnosis", "dosage", "effect", "frequency", "genetic changes",
    "indication", "information", "ingredient", "inheritance", "interaction",
    "lifestyle-diet", "manufacturer", "person-organization", "prevention", "prognosis",
    "pronunciation", "resources", "side-effect", "stages", "storage-disposal",
    "susceptibility", "symptom", "tapering", "time", "treatment", "usage",
    "why get vaccinated",
]


def load(name: str) -> str:
    """Return the prompt stored as <name>.txt, stripped of surrounding whitespace."""
    path = _DIR / f"{name}.txt"
    if not path.exists():
        raise KeyError(f"no prompt named {name!r}; available: {sorted(p.stem for p in _DIR.glob('*.txt'))}")
    return path.read_text(encoding="utf-8").strip()


def system_prompt(condition: str) -> str:
    if condition not in CONDITIONS:
        raise KeyError(f"unknown condition {condition!r}; choose from {list(CONDITIONS)}")
    return load(condition)


def user_message(condition: str, question: str, attributes: dict | None = None) -> str:
    """Build the user message exactly as the harness did:
    'Original User Question:  <q>' (two spaces), optional attributes, then 'Output:'."""
    needs = CONDITIONS[condition][1]
    lines = [f"Original User Question:  {question}"]
    attributes = attributes or {}
    missing = [a for a in needs if not str(attributes.get(a, "")).strip()]
    if missing:
        raise ValueError(f"condition {condition!r} needs attributes {missing} for: {question[:60]!r}")
    if "ukl" in needs:
        lines.append(f"KNOWLEDGE_LEVEL: {attributes['ukl']}")
    if "focus" in needs:
        lines.append(f"Focus: {attributes['focus']}")
    if "types" in needs:
        lines.append(f"Type: {attributes['types']}")
    lines.append("Output:")
    return "\n".join(lines)


def recognition_prompt(task: str) -> str:
    """System prompts for the upstream recognisers the MSM consumes."""
    if task == "focus":
        return load("recognize_focus")
    if task in ("type", "type_single"):
        tmpl = load("recognize_type" if task == "type" else "recognize_type_single")
        return tmpl.replace("{type_list}", "\n".join(TYPE_TAXONOMY))
    if task == "ukl":
        return load("recognize_ukl")
    raise KeyError(task)
