# CHQR: Consumer Health Question Reformulation

Consumers rarely resolve a complex health question in one attempt: they simplify, split and
rephrase it until an answer fits. **Consumer Health Question Reformulation (CHQR)** turns a
narrative consumer question into a set of questions the asker can choose among. This
repository contains the code behind a PhD dissertation and three papers on CHQR:

- **Generation.** A context-aware reformulation framework that conditions an LLM on the
  question's **Focus** (the condition asked about), **Type** (the kind of information sought)
  and **User Knowledge Level (UKL)** (the familiarity with the condition that the wording
  signals), and adds *prerequisite questions* for Low-UKL questions. It comes as a
  single-step model (SSM) and a multi-step model (MSM), with two baselines and the ablations.
- **RA-Sem-F1.** A set-level metric that removes near-duplicate questions before scoring a
  generated set against a reference set, under many-to-many or one-to-one matching.
- **Reference-free LLM-judge evaluation.** Pairwise and itemwise judgments from lay and
  expert personas and an information-specialist judge, given no evaluation criteria; plus
  the Persona-Driven Evaluation Framework (PDEF).
- **Answer-grounded boundary check.** Tests whether each generated question is answered
  by the answer material written for the original question, with a calibrated reranker.

## Modules and the papers they implement

| Module | What it does | Paper |
|---|---|---|
| `chqr/prompts/`, `chqr/generate.py` | Executed prompts and runner for every condition | [Lee et al., 2024](https://aclanthology.org/2024.cl4health-1.27/); Lee et al., 2026a |
| `chqr/recognize.py` | Focus, Type and UKL recognition consumed by the MSM | [Lee et al., 2024](https://aclanthology.org/2024.cl4health-1.27/); Lee et al., 2026a |
| `chqr/ra_sem_f1.py` | RA-Sem-F1 and its one-to-one variant | Lee et al., 2026a |
| `judge_eval/run_judges.py` | PDEF and the rubric-free pairwise/itemwise judges | [Lee et al., 2026b](https://aclanthology.org/2026.cl4health-1.25/); dissertation |
| `chqr/boundary.py` | Answer-grounded boundary check | dissertation |
| `chqr/stats.py`, `chqr/overview.py` | Sign-flip tests, Holm correction, overview x UKL interaction; overview-question rule | dissertation |

## Conditions

| id | Name | Differs from the SSM by |
|---|---|---|
| `decomp_base` | Decomp-Base | one-line decomposition prompt (baseline) |
| `def_base` | Def-Base | one-line task-definition prompt (baseline) |
| `ssm` | SSM | (full framework, one call) |
| `msm` | MSM | Focus, Type and UKL recognised upstream and passed in |
| `ssm_no_focus_type` | -Focus/Type | Focus and Type removed (with part of the policy text) |
| `ssm_no_focus_type_clean` | -Focus/Type, pre-specified | Focus and Type removed, policy text held fixed |
| `ssm_no_ukl` | -UKL | no knowledge-level inference or policy |
| `ssm_no_augmentation` | -Augmentation | no prerequisite questions |
| `ssm_always_low` | Always-LOW | prerequisite questions for every asker |

The MSM has the same ablations (`msm_no_focus_type`, `msm_no_ukl`, `msm_no_augmentation`,
`msm_always_low`). Every prompt file is the system prompt that was executed, byte for byte.

## Install

Python 3.10 or later.

```bash
pip install -e .            # generation, judges, statistics
pip install -e ".[models]"  # RA-Sem-F1 and the boundary check (torch, sentence-transformers, transformers)
cp .env.example .env        # then add your key(s); .env is git-ignored
```

## Quick start

```bash
# 1. look at the exact prompt before spending anything
python -m chqr.generate --condition ssm --input examples/questions.csv --dry-run

# 2. generate (pinned gpt-4o-2024-08-06, temperature 1.0 by default)
python -m chqr.generate --condition ssm      --input examples/questions.csv --out outputs/generation
python -m chqr.generate --condition def_base --input examples/questions.csv --out outputs/generation

# 3. score against the reference sets and compare, paired by question
python -m chqr.ra_sem_f1 --input outputs/generation/ssm_run1.csv      --out outputs/ssm_scores.csv
python -m chqr.ra_sem_f1 --input outputs/generation/def_base_run1.csv --out outputs/def_base_scores.csv
python -m chqr.stats paired outputs/ssm_scores.csv outputs/def_base_scores.csv --col ra_sem_f1

# 4. reference-free judges (dry run prints the prompt and the number of calls)
python judge_eval/run_judges.py --conditions examples/conditions.json --mode pairwise --pairs ssm:def_base --dry-run

# MSM: recognise the attributes first, then generate
python -m chqr.recognize --input examples/questions.csv --out outputs/with_attributes.csv
python -m chqr.generate --condition msm --input outputs/with_attributes.csv --out outputs/generation
```

Tests that need no key or model download: `pytest tests`.

## Data

The GARD benchmark (consumer questions to the Genetic and Rare Diseases Information Center
paired with the reformulated questions its information specialists wrote) is **not
redistributed here**. The pages were written in reply to individual consumers and are no
longer published on the GARD website, so this repository releases only what is needed to
rebuild the material from the public archive:

1. Download the archived `en-nih_rarediseases` module from Internet-in-a-Box and unpack it.
   The host disallows automated access in `robots.txt`; do not crawl it.
2. Parse the case pages:
   ```bash
   pip install beautifulsoup4 lxml
   python scripts/gard_archive.py extract <unpacked_dir> --out data/gard_cases.jsonl
   ```
   Each line holds one case: the consumer's question, the specialist's list of reformulated
   questions, and the answer section written under each. A page is kept only if it carries
   the boilerplate that introduces a reformulation list and lists at least two questions.
   `data/` is git-ignored.
3. Convert the cases to the `question` / `reference` columns the pipeline expects.

What can be rebuilt this way is bounded by the archive. The benchmark was assembled in Lee
et al. (2024); a later re-parse of the archive recovered 885 reformulation cases, and 251 of
the 273 test questions matched a recovered page. The remaining 22 test questions have no
parsed case page in the archived copy.

`examples/questions.csv` contains three **synthetic** questions in the same format
(`question`, `reference`) so the pipeline can be run end to end without any GARD text.

The generated reformulation sets and per-question scores are not part of this release.

## Pre-specification documents

The planned analyses of the dissertation were pre-specified: each was written down, with its
outcome measure, test and decision rule, before the experiment was run. The files, with their
results appended, are in `preregistration/` (the folder keeps its original name), together with
the mapping from their H1 to H3b labels to the research questions.

## Notes on reproducibility

- The primary runs in the dissertation used the `gpt-4` alias, which has since been retired.
  The defaults here use the pinned snapshot `gpt-4o-2024-08-06`, on which the full condition
  grid was regenerated three times. At temperature 1.0 three runs of the same prompt differed
  by up to 0.022 RA-Sem-F1, so compare conditions over several runs.
- RA-Sem-F1 thresholds (0.85 deduplication, 0.67 matching) and the boundary-check thresholds
  (0.9946 for the reranker, 0.8461 for the bi-encoder) were calibrated on consumer health
  questions. Recalibrate before using another domain; `chqr.boundary.calibrate` implements the
  rule.
- The boundary check measures answerability, a proxy for the entailment boundary. Interpret
  contrasts between systems scored against the same material, not absolute rates.
- The judges are LLMs given a description of an asker. They simulate askers; they do not
  replace a study with people.

## Citation

```bibtex
@inproceedings{lee-etal-2024-enhancing,
  title     = {Enhancing Consumer Health Question Reformulation: Chain-of-Thought Prompting Integrating Focus, Type, and User Knowledge Level},
  author    = {Lee, Jooyeon and Pham, Luan Huy and Uzuner, {\"O}zlem},
  booktitle = {Proceedings of the First Workshop on Patient-Oriented Language Processing (CL4Health) @ LREC-COLING 2024},
  year      = {2024},
  pages     = {220--228},
  url       = {https://aclanthology.org/2024.cl4health-1.27/}
}

@inproceedings{lee2026critical,
  title     = {The Critical Role of User Knowledge Level in Consumer Health Question Reformulation},
  author    = {Lee, Jooyeon and Pham, Luan Huy and Uzuner, {\"O}zlem},
  booktitle = {Proceedings of the 2026 8th International Conference on Natural Language Processing (ICNLP)},
  publisher = {IEEE},
  year      = {2026},
  pages     = {42--51}
}

@inproceedings{lee-etal-2026-useful,
  title     = {Useful to Whom? A Persona-Driven Evaluation of Knowledge-Adapted Health Question Reformulation via {LLM} Simulation},
  author    = {Lee, Jooyeon and Pham, Luan Huy and Uzuner, {\"O}zlem},
  booktitle = {Proceedings of the Third Workshop on Patient-Oriented Language Processing (CL4Health) @ LREC 2026},
  year      = {2026},
  pages     = {281--295},
  doi       = {10.63317/2gh4zdzvdgft},
  url       = {https://aclanthology.org/2026.cl4health-1.25/}
}

@phdthesis{lee2027chqr,
  title  = {Consumer Health Question Reformulation: Scope, Adaptation, and Measurement},
  author = {Lee, Jooyeon},
  school = {George Mason University},
  year   = {2027}
}
```

## License

MIT (see `LICENSE`).
