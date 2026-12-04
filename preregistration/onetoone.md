# Pre-registration: one-to-one matching sensitivity

Written 2026-11-23, before `onetoone.py run` was executed. The point of fixing
the interpretation first is that the result changes what the dissertation can
claim, so the claim must not be chosen after seeing it.

## What is being tested

Not a hypothesis about a system. A sensitivity check on the measuring
instrument. RA-Sem-F1 credits a generated question against ANY reference
question it clears threshold on, and a reference question as covered by ANY
generated question. One broad overview question can therefore be credited with
covering several distinct reference questions.

Because overview questions are the manipulated variable throughout (the Low-UKL
policy adds them, Always-LOW adds them to everyone, the -Augmentation ablation
removes them), this is not a generic metric caveat. It is specific to the
comparisons the dissertation rests on.

## The four contrasts and what each decides

| | Contrast | What it supports in the draft now |
|---|---|---|
| Q1 | Always-LOW vs SSM | The central negative result: a single reference set cannot reward withholding |
| Q2 | SSM vs -UKL, SSM vs -Augmentation | "Augmentation is what drives agreement" |
| Q3 | SSM vs Decomp-Base, vs Def-Base | H2a's one supported limb |
| Q4 | SSM vs -FT | Reported as small and not distinguishable from zero on this metric |

## Decision rule, fixed now

For each contrast, compare the sign and the Holm-corrected significance verdict
under the two matching modes.

- **ROBUST** (same sign, same verdict): no change to the draft. Add one sentence
  to the limitations stating that the finding was checked under one-to-one
  matching and held, with the figure.
- **CHANGES** (same sign, significant under one mode only): the claim is kept but
  downgraded in the text to "significant under many-to-many matching and not
  under one-to-one", in Chapter 6 where the contrast is reported and in the
  verdict table.
- **REVERSES** (opposite sign): the claim is withdrawn. The finding is restated
  as depending on the matching rule, and the limitation moves from a sentence
  in Chapter 7 into the verdict itself in Chapter 6.

## Expectations recorded in advance

I expect Q1 to be **ROBUST**, and the Always-LOW advantage to grow rather than
shrink under one-to-one. Always-LOW emits more questions (3.96 against 3.61),
and one-to-one penalises a condition for having fewer distinct questions than
the reference set, which hurts the SSM more. If so, the central negative result
is strengthened, not weakened.

I expect Q2 to be **ROBUST** and large: the -UKL and -Augmentation conditions
emit about 2.6 unique questions against a reference set of 5.27, so their recall
ceiling under one-to-one is roughly 0.49 whatever they say. The drops should
widen.

I expect Q3 vs Decomp-Base to be the one at risk. Decomp-Base and Def-Base emit
5.86 and 6.01 unique questions against the SSM's 3.19. Under many-to-many the
SSM's precision advantage carries the comparison; under one-to-one the baselines
can convert their extra questions into recall the SSM structurally cannot reach.
If the SSM's advantage over Decomp-Base **reverses**, H2a loses its one supported
limb and the verdict becomes "not supported" rather than "partial". That is the
outcome this check exists to find out about before a defense, not during one.

I expect Q4 to stay not distinguishable from zero.

## What does not change either way

The pre-registered H2b ablation (Section 6.x) is not scored by RA-Sem-F1 alone;
its boundary-check arm is unaffected by matching rule, and that arm already found
no difference. The reference-free judge evidence for H3b does not use RA-Sem-F1
at all, so nothing here bears on it.

## Honest statement of the limitation either way

Whatever the outcome, the draft already names one-to-one matching as a bound
rather than reporting it. After this run it is reported. The metric's own
calibration gap (the Information Type was excluded from the 312-pair benchmark)
is a separate limitation and is not addressed by this check.
