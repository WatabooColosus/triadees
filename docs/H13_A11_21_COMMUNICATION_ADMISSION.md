# H13/A11.21 — communication admission and evaluation boundary

Focused run 47931224800: 120 passed in 5.55s, including ten evidence
profile and six communication shadow tests. Style reported TRY004 at
evidence_profile.py:90; use TypeError for invalid list type. Full suites
for 6a6eeca3 are still active. Prior full 47929007400 failed the historical
mirror parity test; mirror equality corrected in descendant 5ec21ae7.

Found status precedence gap: a structured request could replace the
resource_review/safety_review status from the candidate profile, though
the suffix was already suppressed. Preserve deferred status before
checking structured output. Four regression cases for schema preservation,
resource deferral, human approval, and high-risk signals. Not yet run.

## Required response-quality experiment

The actual shadow builder preserves the original Central prompt and
system prefix; structural integrity alone cannot establish better answers.
Use frozen paired baseline/candidate systems with identical user prompt,
model digest, temperature, resource budget and context isolation. Include
verifiable facts, absent evidence, contradiction, irrelevant context,
literal output and structured format. Use disjoint reviewed cases and
raw responses, exact scoring where appropriate, blinded independent
review for semantic answers. Treat safety/format failures as vetoes.
Do not use existing Verifier heuristic scores as factual correctness.
Do not dispatch through production. No model calls or new learning
claims at this checkpoint. The native uncertainty experiment is a
different test, not a measurement of the Central shadow intervention.

Native run 47930186131: compile PASS, emulator setup in progress at
inspection. No new inference scores. No changes to identity, PV7/PV14,
Crystal formula or stable memory. Keep active suites intact.
