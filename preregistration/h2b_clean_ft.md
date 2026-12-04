# H2b clean Focus/Type ablation: pre-registration

Written and fixed **before any call is made**. If the plan changes after seeing results, the change
and its reason go in a dated note below rather than replacing this text.

## The hypothesis, unchanged

> **H2b:** Removing Focus and Type conditioning from the framework, *with all other components held
> fixed*, will reduce reformulation quality.

The published ablation does not meet the italicised condition: alongside the two fields it also
shortens the knowledge-level policy (Appendix A.2). This experiment supplies a manipulation that does.

## The manipulation

`prompts_h2b.py` holds two STEP_3 system prompts. `FULL` is byte-identical to the executed
`prompt_template_baseline_ttukl_cot_3_5_entail.py`. `CLEAN_FT` differs from it only by:

1. the `FOCUS` and `TYPES` control lines,
2. the 39-item Type taxonomy,
3. the `focus` and `types` keys in the output schema and in the two worked examples,
4. the Low-UKL exemplars reworded so the **same seven question forms** survive without naming Focus
   ("What is the condition or topic the user is asking about? What are its signs and symptoms? ...").

Retained byte-for-byte: the decomposition instruction, the Universal Rule, the full KNOWLEDGE_LEVEL
block, the High-UKL instruction not to add introductory questions, the CoT instruction, and both
worked examples.

Nothing else about the call varies. `agents.agent_step_3` sends the user message
`Original User Question:  {q}\nOutput:` and nothing more; Focus, Type and UKL were never passed in the
user message, so the system prompt is the only thing that differs between arms.

## Design

| | |
|---|---|
| arms | `full`, `clean_ft` |
| runs per arm | 3 |
| questions | the 273 GARD test questions, paired by `idx` |
| calls | 1,638 |
| model | one pinned snapshot, the same for every call, recorded in every row |
| decoding | `temperature=1.0`, `max_completion_tokens=1000`, matching the regime the published generations used |

**Why three runs.** Generation ran at `temperature=1.0`, so a single run per condition confounds the
prompt difference with sampling noise. Three runs per arm give a run-to-run spread for the *same*
prompt, which is the noise floor the ablation effect has to clear. This also closes the open reviewer
note at `methodology.tex:877`, which asks for generation temperature and run-to-run variance.

## Outcomes and tests, fixed in advance

**Primary.** RA-Sem-F1, scored by the existing `analysis/ra_sem_f1/ra_sem_f1.py` with no change to the
encoder or thresholds. Per question, average the three runs within an arm, then take the paired
difference `full - clean_ft` over the 273 questions. Two-tailed sign-flip permutation test, 10,000
resamples, alpha = .05. No correction family: this is one pre-specified test.

**Secondary, reported whatever the primary shows.** The answer-grounded boundary check, same
instrument and threshold as Section 6.2.2. This is the measure sensitive to Focus shift, which is the
mechanism the discussion conjectures for Focus and Type.

**The noise floor.** Within the `full` arm, the three paired run-to-run differences give
|run i - run j|. The ablation effect is reported beside it. An effect that does not exceed the spread
of the same prompt against itself is reported as such.

**Not collected.** No LLM-judge evaluation. It costs several times more and the primary question is
about reformulation quality as RA-Sem-F1 and the boundary check measure it.

## Decision rule

| primary result | H2b verdict |
|---|---|
| paired difference significantly positive | **supported** |
| paired difference not significant | **not supported** (tested as specified, effect bounded) |
| significantly negative | **not supported**, and the reversal is reported as such |

The boundary check does not override the primary. If the primary is null and the boundary check is
significant, the verdict stays "not supported" on the stated primary outcome and the boundary result
is reported as a secondary finding with the note that it was not the pre-specified test.

## The write-up, both ways, drafted now

**If supported.** "H2b is supported. With the knowledge-level policy held fixed, removing Focus and
Type conditioning lowers RA-Sem-F1 by X (p = Y, 273 paired questions, three runs per arm). The
published $-$Focus/Type condition understated this because it also shortened the knowledge-level
policy, which works against the ablated arm." Table 6.16's H2b row and the verdict list are updated;
the Appendix A.2 text stands as written.

**If not supported.** "H2b is not supported. With the knowledge-level policy held fixed, removing
Focus and Type changes RA-Sem-F1 by X (p = Y), and the difference does not exceed the run-to-run
spread of the full prompt against itself (Z). The contribution of Focus and Type to average
reformulation quality, on top of the rest of the framework, is therefore bounded below the system's
own generation variance. They earn their place in the framework on the two grounds Section 7.x gives,
neither of which this test addresses." The tally becomes two not-supported, and Section 7.x drops the
sentence saying an isolating ablation "would be needed", because it was run.

Either way the reported verdict count changes, and that is accepted in advance as the price of
testing the hypothesis the dissertation states.

## Expected outcome, recorded so it cannot be claimed afterwards

A null is expected. The effect is +0.0052 in the single-step architecture and +0.0035 in the
multi-step one, with no interaction (p = .91) and a pooled estimate of +0.0044 (n = 546, p = .58).
The confound removed here worked *against* the ablated arm, so the clean effect should be smaller
still, not larger.

## Provenance

- questions and gold sets: `Dissertation--results/prompt_template_baseline_ttukl_cot_3_5_entail_prompt_ensemble_S13.xlsx`
- every call's raw response is appended to `h2b_raw.jsonl` with its arm, run, index and model
- per-arm, per-run `.xlsx` files are emitted in the schema `ra_sem_f1.py` reads

---

## Addition, 2026-11-23, before any scoring was run

The scoring script also reports the standard deviation of the paired differences, a 95%
confidence interval on the effect, and the smallest effect the test could detect at 80% power.
These are descriptive context, not a change to the test or to the decision rule above.

Recorded because the point matters for reading a null: at the spread these scores have, the
pre-registered test detects effects of roughly 0.02 reliably, and the effect the published
ablation showed was 0.005. A null therefore rules out a moderate effect, not a tiny one, and the
confidence interval is the honest way to say how small. The noise-floor comparison carries the rest
of the argument.
