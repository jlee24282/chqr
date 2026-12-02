"""Rule-based detector of overview questions.

An overview question asks what a condition is without naming an aspect of it ("What is
neurocysticercosis?", "Tell me about X"). It is the most general prerequisite question, and
the one a surface rule identifies reliably, so the dissertation counts added prerequisite
questions through it.
"""
import re

_ASPECT = (r"\b(symptom|signs?\b|cause|chance|risk|treat|therap|option|test|diagnos|prognos|outlook|"
           r"differen|roles?\b|factor|effect|complication|inherit|genetic|genes?\b|prevalen|incidence|"
           r"life expectancy|surviv|cure|management|research|trial|resource|support|characteristic|"
           r"feature|implication|likelihood|probability|rates?\b|ages?\b|types?\b|stages?\b|links?\b|"
           r"relation|connection|association|common|rare\b|happen|mean for|carrier)")
_GENERAL = (r"(general information|overview|basic information|information about|tell me (more )?about|"
            r"what is known about|introduction to)")


def is_overview(question: str) -> bool:
    t = str(question).strip().lower()
    if re.match(r"^what (is|are) (a |an |the )?[^?]{1,80}\?$", t) and " of " not in t \
            and not re.search(_ASPECT, t[8:]):
        return True
    return bool(re.search(_GENERAL, t) and not re.search(_ASPECT, t))
