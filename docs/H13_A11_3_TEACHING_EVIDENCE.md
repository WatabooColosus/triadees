# H13/A11.3 — teaching evidence contract candidate

Native source audited at 73e7d782 (run 47888197638): four cases, eight
native calls, always baseline then explicit lesson, temporary DB deleted.
Formation score is specification assessment. The probe does not establish
persistent competence. Do not change the existing native probe or activate.

New standalone offline contract: 48 planned trials (4 cases × 3 conditions
× 2 reversed orders × 2 repetitions). Conditions: no lesson, relevant lesson,
irrelevant lesson. Unknown/ambiguous controls. Exact scoring, complete ordered
trial IDs, model digest and protocol digest. Externally retained receipt hash
detects modification relative to that anchor, not authenticity. Synthetic
unit fixtures are not native inference. No promotion regardless of score.

Remaining #218: run on actual native model with independent fresh contexts,
capture full responses, token/time/configuration evidence and model bytes
digest, separate persisted lesson and corpus, independently verify from
reopened process with trusted external hash, isolate profiles, test
contradictory rule and withheld retrieval, governed rollback. Current
contract does not verify transport freshness, backend truth, profile
isolation or independently held-out corpus; no claim of learning.
Existing Android workflow asserts exactly six host tests; candidate tests
are deliberately named teaching_receipt_candidate_checks.py and run
explicitly, not added to its discovery count. No production or native
workflow changes. Prepared commit only, no branch movement.

Run: PYTHONPATH=android-os-cognition python -m unittest discover
-s android-os-cognition -p teaching_receipt_candidate_checks.py
