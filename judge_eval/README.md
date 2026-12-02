# Reference-free LLM-judge evaluation

`run_judges.py` asks LLM judges to compare or rate reformulated question sets. The judge is
told who the asker is and nothing about what a good set should contain, so a preference it
shows is evidence about the sets rather than a restatement of the generation policy.

| Mode | Judge sees | Judge answers |
|---|---|---|
| `pairwise` | one of six personas, the original question, two lists | which list the persona would rather be shown, or tie |
| `pairwise_expert` | the role of an information specialist, the same two lists | which list to give the person |
| `itemwise` | one of six personas, one list | a 1-5 rating for every question |
| `itemwise_expert` | the information specialist, one list | a 1-5 rating for every question |
| `identity` | one of six personas, one list | five rubric-free ratings |
| `pdef` | a lay or expert rubric persona, original vs. reformulated | the PDEF rubric scores ([Lee et al., 2026](https://aclanthology.org/2026.cl4health-1.25/)) |

Personas: three lay (a parent of a newly diagnosed child, an adult whose doctor mentioned the
condition, a relative who helps with care) and three expert (a genetic counselor, a physician
who has treated the condition, a long-term caregiver). Before seeing the lists, user-view
judges report their familiarity with the condition (1-5), which checks that the persona was
taken up.

Design choices that matter when reading the output:

- **Both orders.** Each pair is asked with each list in position A; a list wins only if it
  wins in both orders, which removes position bias. `_pairs_combined.csv` holds the
  combined outcomes.
- **Shuffled lists.** Questions inside a list are shuffled with a fixed seed, the same for
  every persona and judge.
- **List size.** List-level choices favour longer lists and item-level ratings favour
  shorter ones; report both protocols when the systems differ in list length.
- **Two judges.** `gpt4o` (pinned `gpt-4o-2024-08-06`) and `llama` (any OpenAI-compatible
  endpoint serving Llama-3.3-70B-Instruct, set by `LLAMA_BASE_URL`).

Each call is appended to `persona_eval_<mode>/<judge>/<condition>.jsonl` with the raw reply;
`--tidy-only` rebuilds the summary tables from what has been collected.
