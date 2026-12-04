# Pre-specification documents

Each file was written before the experiment it describes was run. It fixes the outcome
measure, the test and the decision rule in advance, and the result is appended below the
original text without changing it.

A note on wording: the files call themselves "pre-registration" or "PREREG", and this folder
keeps that name. They were not deposited with an external registry, so the dissertation calls
them pre-specification documents. The files are left as they were written.

The files label the planned comparisons H1 to H3b. They map to the research questions of the
dissertation as follows; the decision rules are the ones reported there.

| Label | Research question |
|---|---|
| H1 | RQ1: scope of CHQR, tested by the answer-grounded boundary check |
| H2a | RQ3: the framework against existing strategies |
| H2b | RQ3.1: the contribution of Focus and Type |
| H3a | RQ3.2, quality: adapting prerequisite augmentation to UKL |
| H3b | RQ3.2, suitability: adapting prerequisite augmentation to UKL |

| File | Experiment |
|---|---|
| `h2b_clean_ft.md` | Pre-specified ablation removing Focus and Type with the knowledge-level policy held fixed |
| `onetoone.md` | RA-Sem-F1 contrasts re-scored under one-to-one reference matching |
| `pinned_matrix.md` | The full condition grid regenerated on a pinned model snapshot, three runs each |
| `deknowledged.md` | Expert personas re-run without the sentence asserting knowledge of the condition |
| `neutral_stratifier.md` | UKL labels regenerated without the prompt wording that defines levels by benefit |
| `exemplar_confound.md` | How much of the augmentation effect rests on wording shared with the reference sets |
| `focus_type_implicit.md` | Whether the single-step model recovers Focus and Type without being given them |

The scripts these files name are the dissertation's analysis scripts. The reusable parts of
those analyses are in `chqr/` (metric, statistics, boundary check) and `judge_eval/`.
