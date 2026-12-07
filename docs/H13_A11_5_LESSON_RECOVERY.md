# H13/A11.5 — lesson recovery and control separation

Local Python 3.13.5: 18 checks PASS in 1.502 seconds (11 existing
receipt checks plus 7 new lesson checks). Real child-process recovery,
baseline withholding without opening database, irrelevant control,
duplicate and foreign scope rejection, protocol mismatch and tamper,
archive field separation and unknown condition rejection.

Separate synthetic SQLite archive stores context, scope and protocol
digest, not case question/answer fields. Reopened read-only using the
caller-retained anchor. This does not prove that arbitrary caller-supplied
lesson text excludes test answers; the current lesson is the fixed
synthetic protocol. This is not a security boundary, a trusted anchor
service or evidence of transport-level isolation. Model inference has
not run. No actual competence, promotion or weight update is certified.

Reproduce from android-os-cognition:
python -m unittest -v teaching_receipt_candidate_checks teaching_receipt_store_checks teaching_lesson_checks

Convergence f7a55f9d: Python Tests 47921076035 and 47921061965
both 3094 passed, 20 skipped. Tríade Tests both success. Original branch
fast-forwarded to 3e9800cb after its full runs finished, retaining prior
Ruff repair and Level8 diagnostics. Runtime Truth still needs verification.
Separate teaching candidate branch object only; no stable integration.
Next gate: actual native capture with recovered context and independent
fresh generation contexts, distinct withheld/irrelevant controls,
contradiction cases, trusted model digest and measured post-restart
application. #218/#220 remain open.
