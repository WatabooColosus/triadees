# H13/A11.9 — atomic Qualia bundle

Source audit: QualiaStore.persist_bundle previously called four methods,
each opening and committing its own ClosingConnection. A failure in the
last write could leave an experience, signal and central packet visible
without its corresponding storage packet.

Candidate repair: BEGIN IMMEDIATE, identity consistency checks, reject
existing IDs from foreign runs, and one shared connection for the four
writes. nullcontext borrows the connection without triggering its
commit/close. Standalone store methods retain their existing semantics.
Same-run retries remain allowed; a failed retry rolls back to prior rows.

Four regression tests use isolated real SQLite, including an abort trigger
on the final write, rollback of an attempted replacement, foreign run
collision and inconsistent child identity. Pending execution in CI.

This is atomicity of the four-row bundle, NOT the entire Qualia publication.
State computation, continuity anchor, learning ingestion and packet
construction still occur in separate steps. Same-run replacement remains
possible, and run ID checks do not authenticate a user/profile. Full
publication atomicity, authenticated scope and read-time ancestry
validation remain open. Do not activate the native integration or
modify stable memory or Crystal's formula.

Native run 47924985210: compile PASS, android-cpu benchmark in progress.
Prior convergence suite 3094 PASS, 20 SKIP. No native teaching scores yet.
