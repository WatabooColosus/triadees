# PV54.0 — Metabolic closure monotonicity

The existing ChatMetabolicTurn returned not self.failed on a repeated finish. A final resource or authority rejection can occur without setting failed, so a repeated finish could incorrectly return true. The no-reservation branch also ignored an explicit unsuccessful outcome.

Cache the final accepted flag, initially false. For a native reservation, set it only after the existing owner has successfully finished the durable recovery record. For a turn without reservation, respect the explicit result. Repeated closes cannot convert a failed or interrupted completion into acceptance.

Three new fixture regressions cover revoked authority at close, unsuccessful no-model turns, and a durable finish exception. Existing metabolic tests run against the generated mobile package. No new scheduler, model instance, database, production APK, or release authority. Android host binding and real-device lifecycle still require verification.
