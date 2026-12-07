# H13/A09 — candidate repair (#220)

Experimental branch only. #218 remains open. Do not merge or integrate Android
until governance and teaching gates are satisfied.

Changes: original QualiaBus packet construction accepts MeaningEngine's
identity_alignment, retains evidence references (not independently verified),
and uses a SHA-256 summary hash. Crystal's candidate adapter consumes original
packet metadata with bounded checks and requires explicit same-run Hypothalamus
PV-7 and Bodega memory packets; it does not substitute urgency or novelty for
virtues. The historical formula is unchanged. Continuity uses actual SQLite
with append-only anchors, parent-run checks, ancestry validation and visible
write failures. Database scope is assumed to be isolated; authentication and
cross-identity authorization are not provided by this contract.

Tests use synthetic databases, not production. Full CI, lint/format, legacy
schema compatibility, transactionality of entire QualiaBus publishing, evidence
verification, adversarial DB corruption and Android runtime are pending.
No stable identity or Bodega promotion is authorized.
