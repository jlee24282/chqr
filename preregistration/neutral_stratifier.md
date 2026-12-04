# PREREG: does H3b survive a knowledge-level label that does not mention benefit?

Written 2026-12-02, before any label from the neutral prompt exists.

Frozen with this file (sha256, first 16 hex):
`neutral_prompt.txt` 00307af7dfd46b69, `restratify.py` 36a53653caea472f,
`run_labels.py` f18cdc26e804b4f8, Box prompt `../gard_ukl_overview/ukl_prompt.txt` c9e1fc2d6ae8eed0.

## The objection

The UKL prompt (Box ukl_prompt) defines its two levels partly by what the asker would benefit from:
LOW "still benefits from broader context. The goal is to orient and educate. When in doubt, default
to LOW"; HIGH "indicates they do not need a general overview". Every UKL-stratified result in the
reference-free evaluation uses labels produced by that prompt. When a judge then rates overview
questions as less useful for HIGH questions than for LOW questions, part of that agreement may be
two models reading the same question and reaching the same opinion about whether an overview would
help. That is agreement with the label's definition, not evidence that knowledge level moderates
the benefit of augmentation. H3b is a claim about the second.

## What is already known (computed before this test, with the published labels)

`python restratify.py --gate` reproduces the published values to four decimals (gate_results.txt).
Two facts in that output bear on the design and are recorded here so they cannot be discovered later:

1. The persona contrasts barely depend on the label. Expert personas prefer the SSM to Always-LOW on
   HIGH questions (+0.378) and also on LOW questions (+0.276); the gap between strata is +0.10
   (p = .26). Lay personas prefer Always-LOW on HIGH questions (-0.403). These contrasts follow who
   the judge was told the asker is. A change of stratifier can hardly move them, so they cannot be
   the test.
2. The specialist judge's pairwise preference for the SSM over Always-LOW is no larger on HIGH
   questions (+0.200) than on LOW questions (+0.244). Only its itemwise ratings separate the strata.

So the evidence in the H3b verdict that depends on the label is the overview x label interaction
(the difference-in-differences) and the specialist-view contrasts. Those are the endpoints.

## The manipulation

`neutral_prompt.txt` is the Box prompt with four clauses struck and one paragraph added. Nothing
else differs, including the output shape.

Struck from LOW: "but still benefits from broader context. The goal is to orient and educate. When
in doubt, default to LOW."
Struck from HIGH: "that indicates they do not need a general overview"
Added: "Judge only what the text shows about what the user already knows. Do not consider what
information would help the user, what a good answer should contain, or whether background
information should be provided."

The three signals the dissertation names (vocabulary, specificity of the question, self-disclosed
context) are kept. The default to LOW is struck because the dissertation justifies it by the policy
(patient safety and comprehension), not by evidence in the text.

Labels: `gpt-4o-2024-08-06`, temperature 0, system = prompt, user = the question text alone,
through the unchanged `run_ukl.classify()`. Three runs per question; the label is the strict
majority. Only an explicit label is accepted (`KNOWLEDGE LEVEL: X`, or a bare LOW/HIGH); there is no
fallback and no default.

A second label set, **box**, runs the unmodified Box prompt on the same model. The published labels
came from a retired model, so without this bridge a change in the result could be the model and not
the wording. Reading order: published -> box (model changes, wording fixed) -> neutral (wording
changes, model fixed).

No judge is called. All ratings and preferences are the stored ones in `analysis/stats/`.

## Gates on the neutral labels (checked before the outcome is read)

- G1 stability: the three runs agree on at least 90% of questions.
- G2 size: the smaller stratum has at least 50 questions.
- G3 coverage: all 273 questions have a strict-majority label from exactly three runs.

If any gate fails the result is **outcome 0, uninformative**: no verdict changes, the attempt and the
failed gate are reported, and the circularity stays in the limitations as unresolved.

## Endpoints (GPT-4o judge, the main judge of the draft)

- **E1** Overview x label interaction on itemwise ratings, one per view (lay, expert, specialist):
  (overview minus other | LOW) minus (overview minus other | HIGH), overview by `overview_def.py`,
  Gold and Decomp-Base lists excluded as in the published analysis. Labels permuted across questions,
  10,000 resamples, Holm over the three views. E1 "holds in a view" if the estimate is positive and
  p_Holm < .05.
- **E2** Specialist view, itemwise: SSM minus Always-LOW, mean rating per question, HIGH stratum.
  Sign-flip, 10,000. Holds if positive and p < .05.
- **E3** Specialist view, pairwise: net preference for the SSM over -UKL, LOW stratum. Sign-flip,
  10,000. Holds if positive and p < .05.

Seed 20261202 throughout.

## Outcomes and what each does to the draft

**Outcome 1: holds.** E1 holds in at least two of the three views, and E2 and E3 hold.
H3b keeps its verdict. The draft discloses that the published labels were defined partly by benefit,
reports this test as the check, and states the neutral-label values beside the published ones. The
tally stays 2 / 1 / 2.

**Outcome 3: fails.** E1 holds in none of the three views.
E2 and E3 are not consulted, because fact 2 above shows the specialist's preference for the SSM is
present in both strata and so can survive for reasons unrelated to the label. With no interaction
under a label that does not mention benefit, the dissertation has no non-circular evidence that the
knowledge level inferred from the question identifies who benefits from withholding. What remains is
that judges who are told who the asker is prefer the matching action, which supports the decision
mattering and does not support the system's inference. H3b moves to **not supported**, the tally to
1 / 1 / 3, and the abstract, Section 1.5, contribution 7, the evidence table and the conclusion are
rewritten to say so.

**Outcome 2: partial.** Anything else (E1 holds in exactly one view, or in two or three with E2 or E3
failing).
The verdict label stays "supported under LLM-simulated askers" and its text is narrowed to the legs
that hold. A leg that fails is removed from the abstract and Section 1.5 and marked in the evidence
table as dependent on the label's wording. The tally stays 2 / 1 / 2.

Applied to the published labels, this rule returns outcome 1 (gate_results.txt), so the rule does
not fail the result it is checking.

## Reported but not part of the rule

The persona contrasts (lay, SSM vs -UKL, LOW; expert, SSM vs Always-LOW, HIGH, pairwise and
itemwise), the lay preference for Always-LOW on HIGH questions, the label gap in the SSM vs
Always-LOW preference for each view and protocol, E1 with the Llama judge, agreement and kappa among
the three label sets, and the box-prompt column. All are printed by `restratify.py` for every label
set whatever the outcome.

## What will not be done

- The neutral prompt is not revised after any label is seen. `--preflight` and `--limit` runs check
  parsing only; their labels are kept and count.
- No endpoint, view, judge, threshold or resampling scheme is changed after the labels exist. A
  different analysis that seems better afterwards is reported as a sensitivity analysis and named as
  post hoc.
- H3b is not reworded to fit the outcome.
- No human labels anything.

## Note, 2026-12-02 (after the preflight, before any dataset label)

`run_labels.py` prints the hash of each prompt's text as sent (whitespace-stripped):
neutral fcea37f0e1eda871 (962 chars), box 6b67fbb0f015ec19 (913 chars). The hashes at the top of
this file are of the files on disk. Both were checked against the files after the preflight; nothing
has changed. The preflight used a question that is not in the dataset and wrote no label.

## Result, 2026-12-02

Labels: 1,638 calls, every reply carried an explicit label. Files unchanged since freezing
(hashes re-checked before `restratify.py` was run). Gates: G1 96.3% unanimous, G2 smaller stratum 66,
G3 273 of 273. All pass.

**Outcome 2.** E1 holds in one of three views (specialist, +0.364, p_Holm = .018; expert +0.269,
p_Holm = .163; lay +0.054, p_Holm = .580). E2 holds (+0.281). E3 holds (+0.271).

The bridge column locates the change. The unmodified Box prompt on the same model gives almost the
same result as the neutral prompt (E1 +0.106 / +0.263 / +0.371; the two label sets agree on 93.4%
of questions, kappa 0.83, 18 labels differ). The published labels and either regenerated set agree
on about 79% (kappa 0.54). So the attenuation comes from the labelling model, not from removing the
benefit wording.

Applied to the draft as the PREREG prescribes for outcome 2: H3b keeps its label and its text is
narrowed; the interaction is marked in the evidence table as significant in every view only under
the labels given to the systems. One departure in wording from the consequence written above: the
PREREG said a failed leg would be marked "as dependent on the label's wording". The bridge shows
the dependence is on the labelling run, so the draft says that instead. The abstract and
Section 1.5 did not state the interaction, so nothing was removed from them.

Full output: `restratify_results.txt`.
