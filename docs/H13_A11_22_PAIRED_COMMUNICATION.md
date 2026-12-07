# H13/A11.22 — paired communication measurement contract

Reuse EvaluationRunner and compare_evaluations, rather than a new
quality engine. Existing runner does exact equality and persists
evaluation artifacts; existing comparison uses suite ID/version and
case IDs. The new offline adapter requires external suite/receipt hashes,
model hash, per-arm prompt/system/options hashes, alternating case order,
complete rows, declared context-isolation observation and bounded costs.
Critical candidate failures veto improvement even if baseline failed.
No normalization of exact answers. Ten synthetic cases prepared.
No dispatch, no real measurements, no production promotion.
Only exact-answer scoring; semantic quality needs independent review.
Hashes and declared isolation do not authenticate model provenance.
This adapter assumes an independently reviewed suite and trusted
capture; it does not yet bind suite construction to real shadow drafts.
Caller must supply isolated runs_dir. Full receipt is hashed before
validation, so untrusted external size limits must precede invocation.

Prior focused run 47931224800: 120 PASS in 5.55s, style failed TRY004,
corrected in parent 886b247b along with four pending precedence tests.
Native uncertainty 47930186131 compile PASS, CPU benchmark active;
no new scores. Full convergence suites active; preserve runs.
No changes to Crystal, PV7/PV14, identity or production.
