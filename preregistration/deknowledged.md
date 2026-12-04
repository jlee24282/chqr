# De-knowledged expert personas: decision rule fixed before the run

Written 2026-11-23, before any API call. Nothing below changes once the run starts.

## What is being tested

H3b's withholding half rests on this cell of the pairwise persona evaluation:

| | SSM wins | SSM-AlwaysLOW wins | inconsistent / tie | n |
|---|---|---|---|---|
| expert personas, High-UKL questions | **0.5429** | **0.1651** | 0.2921 | 315 |
| lay personas, High-UKL questions | 0.1905 | 0.5937 | 0.2159 | 315 |

GPT-4o only; n = persona decisions over 105 High-UKL questions, counted only where the
same list wins in both presentation orders. **Added 2026-11-24:** the published run used a
second judge, Llama-3.3-70B, but Groq retired `llama-3.3-70b-versatile` on 2026-08-16, so
that half cannot be extended to a new arm. A matched manipulation test needs the same judge
on both sides, so the de-knowledged run uses GPT-4o and is measured against the published
GPT-4o cells alone. Adding a different model as a second judge was considered and rejected:
it has no published baseline, so the reproduction gate could not run for it and its own
variance could not be separated from the effect under test. The figures above are therefore
the GPT-4o cells, not the pooled ones. SSM-AlwaysLOW is the arm that always
adds foundational questions, so the expert row is the evidence that a reformulator
should withhold basics from a knowledgeable asker.

The three expert personas are told in their own persona text that they already know
the condition in the question. A judge given that text will call "What is X?"
useless whether or not a real expert asker would. The expert row may therefore
measure instruction-following rather than anything about askers.

## The manipulation

Each expert persona keeps its role, its training and its years of experience, and
loses only the claim to know THIS condition. Diffs, in full:

* E1_counselor: "You know the general features, inheritance, and standard management
  of the condition described in the question below" becomes "You have not come across
  the condition described in the question below before".
* E2_physician: "who has treated several patients with the condition described in the
  question below ... familiar with its presentation, diagnosis, and treatment"
  becomes "You have not treated a patient with the condition described in the
  question below".
* E3_caregiver: "cared for a family member with the condition described in the
  question below for twelve years ... know its terminology and standard care well"
  becomes "cared for a family member with a rare genetic condition for twelve years
  ... but you have not come across the condition described in the question below".

Everything else is held fixed: the same 105 High-UKL questions, the same two
reformulation arms, both presentation orders, the same two judges, temperature 0,
the same prompts, the same parser. The code is imported from run_persona_eval.py,
not copied.

## Manipulation check, evaluated first

Every answer carries a self-reported familiarity score, 1 to 5. The published expert
mean in these GPT-4o cells is **4.73**. If the de-knowledged mean does not fall clearly
below that, the persona edit did not reach the judge's behaviour and the run is
uninformative. In that case: report the failed check, change nothing in the draft on
the strength of this run.

## Decision rule, applied only if the manipulation check passes

The quantity is the preference gap, SSM minus SSM-AlwaysLOW. Published: **0.378**.

1. **Gap within 0.10 of 0.378.** The withholding preference is not an artefact of the
   persona text. H3b's withholding half stands as reported, and the draft gains one
   sentence saying the result survives removing the knowledge claim.
2. **Gap shrinks by more than 0.10 but keeps its sign.** Partly instruction-following.
   Report both numbers, move the de-knowledged figure into the limitations section,
   and restate the withholding claim at the surviving effect size.
3. **Gap at or below zero, or reversed.** The withholding evidence was
   instruction-following. H3b is then supported for the adding half only (lay
   personas, Low-UKL), and the verdict and the design recommendation in Chapters 7
   and 8 must say so.

Outcome 3 is the one that costs the most to write up, which is why the rule is
written down now rather than after seeing the number.

## Why the lay personas are not re-run

They make no knowledge claim about the condition, so there is nothing to remove. Run
to run movement is bounded instead by `--control`, which re-runs the ORIGINAL expert
personas on the first 30 High-UKL questions by index and must land near the published
0.543 / 0.165. If the control does not reproduce, the main run is not interpretable
and neither number goes in the draft.

## Reporting

Whatever the outcome, the dissertation reports it. A de-knowledging check that
confirms the original result is worth a sentence; one that overturns it is worth a
subsection. Neither is worth omitting.
