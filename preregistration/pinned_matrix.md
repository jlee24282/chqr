# Pinned-backbone reproducibility matrix: decision rule fixed before the run

**Written 2026-11-30, before any call on the new arms.** The GPT-4 results are already known,
so what the matrix may and may not change has to be fixed now rather than after seeing it.

## What is run

Four arms missing from the pinned snapshot `gpt-4o-2024-08-06`:
`decomp` (Decomp-Base), `ukl_off` (-UKL), `aug_off` (-Augmentation), `always_low` (Always-LOW).

Already on that snapshot: SSM x3 and clean -Focus/Type x3 (`analysis/h2b_clean_ft`),
Def-Base uncapped and length-capped (`analysis/length_capped_defbase`).

Fixed parameters, chosen to match the arms already there: temperature 1.0,
`max_completion_tokens` 1000, three runs per arm, the same 273 test questions read from the
published SSM workbook, the same harness (`run_h2b.py`'s key handling, parser and source
lookup are imported, not reimplemented), and prompts imported from the original template
modules so they cannot drift from the published conditions of the same name.

Scoring uses the existing scripts and the existing thresholds. No threshold is re-tuned.

## What the matrix is for

It answers one objection: that every primary table rests on a single run of an unpinned,
now-deprecated `gpt-4` alias at temperature 1.0, with no way to re-run it. It gives a
complete, re-runnable condition matrix on a live pinned snapshot with three runs each.

## What it does NOT do

**The hypothesis verdicts are not revised on it.** Chapter 6 remains reported on GPT-4. The
pinned matrix is reported as a reproducibility suite in its own section, alongside the
cross-model results of Section~\ref{sec:cross_model_results}, which already establish that
some contrasts are backbone-dependent.

The reason is procedural. Switching the primary backbone after the GPT-4 verdicts are known
would mean choosing the backbone by its answers, and on the pinned snapshot the SSM already
beats Def-Base decisively, which is the contrast GPT-4 fails on. That is exactly the
substitution this dissertation has refused elsewhere (the one-to-one matching rule, the
type-consistent variant, and the raw-denominator precision of Appendix~\ref{app:rawprec} are
all reported as sensitivity analyses rather than adopted).

## The three outcomes, written in advance

1. **The matrix reproduces the GPT-4 ordering.** Reported as reproducibility evidence; the
   single-unpinned-run objection is answered and nothing in Chapter 6 changes.

2. **The matrix agrees on the ablations but separates the SSM from Def-Base.** This is what
   the Def-Base arms already on the snapshot show (+0.0618 to +0.0825, both rules, p < .001).
   Reported as backbone dependence of H2a's Def-Base failure, in the same terms Section 6.2.1
   already uses for Claude, Gemini and the pinned snapshot. **H2a's verdict stays "partial".**

3. **The matrix contradicts an ablation finding** (for instance -UKL or -Augmentation no
   longer separates from the SSM). This is the outcome that would hurt, so it is named here:
   it would be reported in Chapter 6 and in Section~\ref{sec:limitations} as evidence that the
   augmentation result is backbone-dependent, and the contribution claim in Chapter 1 would be
   qualified accordingly. It would not be left out of the write-up or relegated to a footnote.

## MSM is excluded, and why

The published MSM was given FOCUS, TYPES and KNOWLEDGE\_LEVEL in the user turn. The current
`agents.py` has those three lines commented out, because the same file was edited between the
SSM and MSM runs, so the exact user message cannot be read off the source as it now stands.
Adding the MSM arm requires confirming that message first. The SSM-versus-MSM contrast is not
load-bearing: it is reported as not significant and was demoted from a hypothesis.

A related correction belongs here. The note of 2026-11-23 said the MSM "carries no inferred
attributes in 265/273 responses, which independently confirms that it was given the label."
That check looked only for the key `inferred_attributes`; the MSM's prompt names the same
field `provided_attributes`, so the check could not distinguish being told from using a
different schema. The conclusion stands on Jamie's direct account of how the runs were made,
not on that check.
