# H13/A10.3 — confidence is not verification

Candidate patch prepared against f7d6cbc9. QualiaRouter no longer labels any
experience verified solely from confidence and risk. Existing historical
records are preserved unchanged; the memory adapter exposes them to Central
as hypotheses and retains original_status for audit. Declared references are
not validated evidence. This patch does not implement independent verification,
change the Crystal formula, migrate stable memory, or authorize execution.

Scope is the router and the Central recall adapter; other consumers of the
raw store still require audit. Existing store CRUD behavior remains unchanged.
New and updated regression tests are provided but must run on the full
repository before merge. Keep the currently certifying branch fixed until
its CI has a conclusive result. No native integration or promotion.
