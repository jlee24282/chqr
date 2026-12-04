# Does the augmentation effect depend on the prompt borrowing GARD's wording?

**Written 2026-12-02, before the measurement.** The result being tested is the strongest
reference-based finding in the dissertation, so the decision rule is fixed first.

## The concern

The SSM's Low-UKL policy illustrates augmentation with seven exemplar forms. Matched against
the 1,440 GARD reference questions by surface template, those seven cover **56.7%** of them:

| exemplar form | reference questions matched | share |
|---|---|---|
| what is [focus] | 288 | 20.0% |
| what causes ... | 126 | 8.8% |
| how might ... be treated | 124 | 8.6% |
| what are the signs and symptoms of | 121 | 8.4% |
| how is ... inherited | 76 | 5.3% |
| how is ... diagnosed | 50 | 3.5% |
| what is the long-term outlook for people with | 32 | 2.2% |

`What is the long-term outlook for people with X?` is GARD's own phrasing, not a generic form.
RA-Sem-F1 matches on embedding similarity, so a condition prompted with those templates may match
references partly because it is phrased the same way rather than because it covers the same need.
That would inflate SSM minus $-$Augmentation and SSM minus $-$UKL.

## The test

**Not** "drop the reference questions that match a template." Those are the questions augmentation
exists to cover, so dropping them removes the signal rather than the confound, and a shrinking
contrast would be uninformative.

Instead: among the matches each condition actually makes, separate matches that rest on phrase
identity from matches that rest on meaning. For every matched (generated, reference) pair, compute
token Jaccard. A match at Jaccard >= T is counted as **lexical**. Then recompute RA-Sem-F1 with
lexical matches **not counted as matches**, and re-run the contrasts.

This penalizes every condition, and it penalizes the SSM most, since the SSM is the one prompted
with the templates. A contrast that survives it is not carried by borrowed wording.

Reported at T = 0.6, 0.8 and 1.0 (exact token-set identity), because the right threshold is not
obvious and the shape of the curve is more informative than any one value.

Also reported, as a descriptive quantity: the share of each condition's matches that are lexical.
That is the size of the confound, independent of what it does to the contrasts.

## The outcomes, written in advance

1. **The augmentation contrasts survive at every threshold.** The confound exists and is measured,
   but does not carry the finding. Reported as a sensitivity analysis in the appendix, with the
   descriptive lexical-match rates given so a reader can see its size.

2. **They survive at T = 1.0 but not at T = 0.6.** The effect depends on how strictly phrase
   identity is discounted. Reported as a bound rather than a refutation, with the threshold at
   which it fails stated plainly in Chapter 6 next to the contrast, not only in the appendix.

3. **They do not survive.** The augmentation finding is to a material degree an artifact of the
   prompt borrowing the reference set's phrasing. This is the outcome that would hurt, so it is
   named here: it would be reported in Chapter 6 where the contrast appears, the Chapter 1
   contribution claim about prerequisite augmentation would be qualified to say the effect is not
   separable from wording overlap on this benchmark, and Section 7.5 would carry it as a limitation
   of the benchmark rather than of the policy. The reference-free evidence for H3b is unaffected
   either way, because those judges never see the reference set.

## What this cannot settle

Token Jaccard is a crude proxy for "same phrasing." A low-Jaccard match can still be driven by
wording, and a high-Jaccard match can be a genuine need overlap that any system would find. The
measurement bounds the confound; it does not remove it. The clean answer would be a reference set
written without knowledge of the prompt, or a prompt whose exemplars were chosen not to mirror the
corpus, and neither is available after the fact.

## Correction, 2026-12-02 (after the run; does not touch the test or its decision rule)

The 56.7% template coverage quoted above was overcounted: the `what is` pattern also caught
`What is the long-term outlook...` and unrelated `What is the chance...` questions. Counted
strictly and without double counting (overview rule for `What is [focus]?`, anchored patterns for
the rest), the seven exemplar forms cover **712 of 1,440 reference questions, 49.4%**
(12.2 / 8.4 / 8.8 / 5.4 / 3.5 / 9.0 / 2.2). The draft uses the corrected figure.

## Result and a post hoc calibration, 2026-12-02

Outcome 2. Both augmentation contrasts survive discounting exact matches; both fail at J >= 0.6.
After seeing that divergence, the cuts were calibrated on pairs of reference questions within the
same CHQ, which are distinct needs by construction: 3,700 pairs, of which 5.5% reach J >= 0.6,
0.2% reach 0.8 and none reach 1.0. The calibration was not pre-specified. It depends only on the
reference sets, not on any condition's score.
