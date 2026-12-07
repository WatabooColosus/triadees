# H14.2 — opt-in mobile cognitive packaging

H14.1 focused run 47935875227: 152 passed, one failed (recovery test
passed str instead of Path to recover_publications); Ruff F401 unused
outer import. Correct both, preserving the subprocess isolation assertion.
Concurrency 47935875224 PASS. Full suites still active at inspection.

The candidate lineage has an older mobile packager than the native lab
lineage. Add a separate opt-in --h14-cognitive profile to this packager,
24 explicit files (18 Qualia modules, 4 architecture/communication
modules, 2 migrations). Keep previous default packaging unchanged.
Require fresh destination. Copy original sources and hash each file.
Three host regressions prepared: manifest integrity, actual packaged
SQLite Qualia continuity/journal/ontology projection/evidence profile in
isolated Python -I -S, reject dirty destination. Explicitly forbid
desktop learning/Ollama imports by module/path checks.
The ontology fixture applies the original migration and inserts a
synthetic node; full KnowledgeGraph API, scheduler and metabolism are
not integrated by this test. The native v133 MobileCentral uses a compact
prompt builder, unlike Central used by communication_shadow; no claim
of actual native communication improvement or activation.
No JNI execution, APK build, production promotion or mobile runtime
wiring. Host tests not executed yet. Native 96-call result REGRESSED
remains protected; raw rows not audited here.
