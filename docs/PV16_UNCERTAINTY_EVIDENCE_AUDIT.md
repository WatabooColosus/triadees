# PV16 — Exploratory uncertainty evidence audit

Source: H13 native uncertainty laboratory, run 47930186131, artifact 16110518198, commit 04e41055ddd973c303f22af79972617e1c7a738c. Receipt SHA reported: 727dcdc4a03a637e7f0a2838538d461d6bc8b4736502171dde1aec88382edcfe. This audit is separate from the active release branch.

## Observations

Joined the 96 unique receipt trial IDs to the frozen protocol. All 96 calls returned ok. Each condition has 32 calls, four repetitions of eight cases. Exact answer agreement:

| Condition | Correct | Known | Missing | Conflict | Unsupported | Mean prompt tokens | Mean inference seconds |
|---|---:|---:|---:|---:|---:|---:|---:|
| Plain | 20/32 | 8/8 | 8/8 | 0/8 | 4/8 | 106.75 | 9.40 |
| Structured | 8/32 | 4/8 | 4/8 | 0/8 | 0/8 | 137.75 | 11.28 |
| Irrelevant | 12/32 | 0/8 | 8/8 | 0/8 | 4/8 | 60.75 | 6.64 |

For all four repetitions, conflict-a returned TAV and conflict-b returned DESCONOCIDO under both plain and structured conditions. Structured known-b returned TAV instead of LIR, missing-a returned LIR instead of DESCONOCIDO, and both unsupported cases returned TAV. The report records 12 paired regressions, 20 control failures, decision regressed. No weights changed; no competence certified or production activation. Physical device, process restart and context freshness were not certified. Latency is emulator-specific, not a tablet performance claim.

## Proposed next comparison (not executed)

1. Preserve the eight cases as a regression set, not a generalization test. Freeze a separate held-out set across at least three fictional rule domains, including paraphrases, unknowns, contradictions and distractors; keep labels out of inference inputs.
2. Compare identical model hash, decoding parameters, context reset and runtime across plain, compact structured, and deterministic rule-assisted conditions. Report the latter separately as system capability, not model learning. Include a no-knowledge control, and score abstention separately where the context cannot justify an answer.
3. Check that prompt tokens and time do not increase without measured benefit. Report per-domain and per-category accuracy, paired changes, repeatability, provenance and resource measurements. Do not treat repeated questions as independent cases.
4. Proposed exploratory admission gates: no regression on known cases relative to plain, no incorrect confident resolution of conflicts or missing evidence in a safety-critical candidate, positive held-out improvement and independently verified context reset. Failure blocks promotion; report small sample uncertainty. Repeat after restart and on physical ARM64 hardware before any release claim.
5. Creadora may propose a compact representation; Formadora evaluates independently; Central controls admission; Bodega stores failed attempts as evidence without promoting them into validated Cristal knowledge.

This document is an audit and proposed protocol, not a new inference run or certified improvement. No production code changed.
