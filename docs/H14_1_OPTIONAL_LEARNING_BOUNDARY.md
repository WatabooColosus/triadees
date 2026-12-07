# H14.1 — Optional desktop learning boundary

QualiaBus no longer imports LearningPipeline at module load. The desktop
default remains enabled; its real implementation loads only on immediate
ingestion with an actual candidate. A restricted caller sets
allow_default_learning_pipeline=False. Without an injected backend, immediate
learning with a candidate fails before publication; explicit no-ingestion
and deferred publication remain available. Deferred intent is a candidate,
not execution. Five regression cases prepared, including a fresh subprocess
that forbids imports of triade.learning and reopens SQLite journal evidence.
No stub learning module. No change to identity, formulas or promotion.
This is not the full mobile package closure: reports, package initializer,
other transitive modules and migration compatibility still require testing.
Default desktop backend can still fail after commit; no new transactional
guarantee for external ingestion. Caller policy is not an auth boundary.

Native run 47930186131 completed successfully; Android log marker:
H13_UNCERTAINTY_MEASURED calls=96 production=false decision=regressed.
Artifact 16110518198, reported ZIP SHA256
7a1e3dc56bf7cd4b86e0417abf57a184aa1620b47dcce775a358404279cc71ad.
Raw rows not inspected at this checkpoint. No competence or promotion.
