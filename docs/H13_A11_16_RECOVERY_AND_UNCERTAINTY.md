# H13/A11.16 — focused recovery certification and uncertainty experiment plan

Run 47929007849, commit 1fe55b3b: 104 tests passed in 6.00s.
The Level8 real-process recovery tests ran in that selection.
JUnit artifact 16108706632 was uploaded. Ruff check passed; formatter
reported five wrapping changes in three files. Apply only the exact
reported formatting changes. No functional change or weakened assertion.
Full suite and Runtime Truth at that commit still need final status.

## Separate future native experiment (design only, not executed)

Keep 47924985210 and teaching-candidate-1 unchanged: baseline 4/16,
lesson 8/16, irrelevant 4/16; eight of eight missing/ambiguous lesson
controls failed. Do not reinterpret that result as successful learning.

Hypothesis: teaching explicit evidence-state classification before answer
selection improves handling of absent and contradictory facts without
sacrificing valid answers. Compare original teaching style against
a structured rule prioritizing exceptions, plus an irrelevant control,
with the same model digest and resource limits. Example new fictional
domain: Oria, blue stamp -> TAV, amber stamp -> LIR; no supported stamp
-> DESCONOCIDO; conflicting stamps -> CONTRADICTORIO. Proposed cases
are not the held-out test corpus and must not be passed as answers.

Freeze a disjoint evaluation corpus before generation, with eight cases
(2 confirmed, 2 missing, 2 contradictory, 2 unsupported/irrelevant),
two condition orders, three conditions, two repetitions: 96 planned
calls. Keep outcome labels separate from model prompts. Compare both
teaching variants on identical cases, no output substitution. Record
raw responses, token counts, latency and order, validate context reset.
Reject if any control case fails under revised teaching or any previously
correct case regresses. Improvement is contextual behavior only, not
weight learning. A deterministic ontology guard may be evaluated later
as a separate system-level arm, not credited to the model.

The exact prompt, cases and evaluator still need implementation and
independent review; no native run has been started for this design.
No production, memory promotion or formula changes. #218/#220 remain open.
