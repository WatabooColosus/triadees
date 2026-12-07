# H13/A11.19 — evidence-aware communication candidate

Reuse the existing prompt_profile and review_needs, rather than introducing
another prompt engine. The adapter reads a same-run packet state and candidate
ontology/history reports, conservatively treats all declared evidence as
unverified, and derives a floor on functional uncertainty. Reported conflict,
missing provenance or drift raises that floor to 1.0. This is a policy choice,
not a calibrated probability. Preserve safety and resource precedence using
existing thresholds (risk >= .75, saturation/load >= .8). Only emit fixed
candidate hints, not raw untrusted report text; keep user/system instructions,
no permission or promotion. Central must independently review the proposal.
No model prompt applied, no update to PV7/PV14, no identity or Crystal change.

Ten synthetic tests prepared: high confidence not truth, conflict/missing,
drift/history, precedence, invalid numerics and foreign IDs. Existing
candidate integration can consume this adapter after independent review.
No authenticated caller/profile or proof of evidence provenance; report
matching is consistency only. The experiment does not produce proof of
learning or improve a model by itself.

Native 47930186131 compiling at inspection, no 96-call scores.
Convergence focused 104 PASS; full prior 8803ad78 failed legacy mirror parity,
corrected in 5ec21ae7; still awaiting complete suite. Keep active runs intact.
