# H13/A11.7 — offline report verification

Local Python 3.13.5: 23 unittest checks PASS in 1.459 s, including
five new synthetic checks of the exported report. The verifier reuses
the existing scoring contract and recalculates evaluation from raw rows,
checks the declared model/backend, protocol and scope, lesson/receipt
anchors, token counts and positive bounded durations. It requires a
caller-supplied expected report digest. A digest computed from the same
untrusted report is NOT independent authentication. Tests use synthetic
fixtures, not native responses. This verifier is not wired into CI yet.
Malformed schema may raise KeyError/TypeError rather than ValueError.
No native provenance, context isolation or learned competence certified.
Exact Ruff import repair from job 146997779944 included. The Android
workflow 47924985210 is compiling; do not move its active branch.

Reproduce in android-os-cognition:
python -m unittest -q teaching_receipt_candidate_checks teaching_receipt_store_checks teaching_lesson_checks teaching_report_verifier_checks
