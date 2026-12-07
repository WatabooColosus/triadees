# H13/A10.4 — historical experience contrast candidate

Existing MeaningEngine novelty is process-local and FragmentationDetector uses
lexical polarity within a run. Neither proves longitudinal semantic novelty or
contradiction. This candidate reads the existing qualia_experiences table in
SQLite read-only mode, compares explicitly selected experience/run IDs in a
single snapshot, checks mission/source/neuron scope and earlier aware timestamps,
and returns SHA-256 fingerprints of observation, pattern and proposed learning.
Identical content is not independent corroboration; changed content is not
a contradiction. Shared or new declared references are counted, not verified.

Limit: 16 historical experiences, 8192 characters per selected field. No
automatic selection, no new model, no DB writes, no changes to historical
formula or stable memory. Scope comparison is not access control; caller
must authorize the database and IDs. Current historical storage permits
INSERT OR REPLACE, so fingerprints are not an immutable chain or tamper proof.
Raw semantic interpretation, provenance validation, independent contradiction
resolution and governed promotion remain separate tasks. No runtime wiring.
Tests added but not executed; keep the existing certifying branch unchanged.
