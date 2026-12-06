# H6.4.21 — durable motor-learning memory
Agencia Digital Wataboo. Separate experimental branch. Scoped evidence
journal schema v2 adds two bounded tables (32 proposals, one assessment
per proposal), exact foreign keys to immutable receipt references.
Transactional migration after scope and receipt validation; previous
binary will reject v2. Every reopen and assessment recomputes from
referenced observations and checks stored verdict, foreign keys and
limits. Duplicate proposals and assessments denied. Central requires
both learning and diagnostic grants. Assessment persists successful
or negative completed comparisons, not malformed attempts; underlying
failed trials remain in journal. No automatic Creator/Trainer dispatch,
physical attestation, competency promotion or routing. Synthetic restart
test and grant/replay checks, v1 migration test still pending. No APK
or stable database updated by this source commit. V129 unchanged.
