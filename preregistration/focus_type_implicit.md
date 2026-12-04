# PREREG: does the single-step model recover Focus (and Type) without being given them?

Written 2026-12-02, before any aggregate below was computed. No model is called; everything is
read from files that already exist. No human labels anything.

## Why

RQ3.1 finds that conditioning on Focus and Type does not improve reformulation. The draft lists
three explanations (capacity, upstream recognition error, redundancy) and says the data do not
separate them. Two of them make checkable predictions on stored outputs.

- Redundancy: an instruction-tuned LLM already identifies the Focus of a consumer question, so
  stating it adds nothing. Prediction: the Focus the single-step model infers inside its own call is
  right about as often as the Focus the dedicated upstream recogniser extracts.
- Upstream error: conditioning would help if the supplied Focus were right, and the null comes from
  wrong labels. Prediction: where the Focus is verifiably right, conditioning helps.

## Correctness proxy (one-sided)

GARD has no Focus annotation. The specialists' reference questions name the condition asked about,
so a Focus string that appears verbatim (case, punctuation and possessives normalised) in the
reference set is taken as correct. The proxy is one-sided: abbreviations and spelling variants are
correct but fail it, so the share is a lower bound on accuracy, and the same bound applies to every
system compared.

## Measures

- M1. Share of questions whose Focus is verified by the proxy: (a) the upstream recogniser's first
  candidate; (b) the Focus the published SSM (GPT-4) inferred, recovered from the run log, n = 272;
  (c) the Focus inferred by the full prompt on gpt-4o-2024-08-06, three runs, first candidate.
  Paired exact McNemar test for (b) against (a) on the questions both cover.
- M2. Agreement between (a) and (b): one contains the other after normalisation.
- M3. Type, descriptive only: share of questions where the upstream Type is among the Types the SSM
  inferred, after mapping the two vocabularies ("General Information" = "information"; text in
  parentheses dropped).
- M4. The pre-specified ablation of Section 6 (full prompt against the clean -Focus/Type prompt,
  pinned model, three runs averaged per question), restricted to questions where the full prompt's
  own inferred Focus is verified in at least two of its three runs. Sign-flip permutation, 10,000,
  seed 20261202. The complement is reported beside it.

## Reading

- M1: if (b) is not more than 5 points below (a), the single call recovers Focus about as well as
  the dedicated recogniser, which is what the redundancy explanation requires. If (b) is more than 5
  points below (a) and McNemar p < .05, that explanation is not supported by this check.
- M4: if the full prompt beats the ablation in the verified subset (positive, p < .05), upstream or
  in-call recognition error is a live explanation of the null. If the difference there is zero or
  negative, recognition error does not explain it.

Neither outcome changes the answer to RQ3.1, which rests on the pre-specified ablation. The result is
reported in the paragraph that discusses the three explanations, whichever way it falls.

## Result, 2026-12-02

Gate: the all-questions row of M4 reproduces the published pre-specified result (-0.0163).

- M1: upstream first candidate 75.5% (206/273); published SSM 74.3% (202/272); paired difference
  -1.1 points, McNemar p = .68. Full prompt on gpt-4o: 77.3%, 77.7%, 77.3%; same Focus string in all
  three runs for 83.9% of questions. Within the 5-point margin: the single call recovers Focus about
  as well as the dedicated recogniser.
- M2: agreement 90.1% with the upstream first candidate, 93.8% with any upstream candidate.
- M3: upstream Type among the SSM's inferred Types for 87.5% (descriptive).
- M4: full minus ablation -0.0181 (p = .017) where the inferred Focus is verified (n = 211);
  -0.0104 (p = .47) where it is not (n = 62). Conditioning does not help where the Focus is right, so
  recognition error does not explain the null.

Reading as specified: consistent with the redundancy account; the upstream-error account is not
supported. Reported in result.tex (three-explanations paragraph, RQ3.1 answer) and Appendix
`app:implicit_focus`.
