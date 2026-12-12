# F1.7b — Default mobile completion dependency boundary

V149 published source: c53e3b8932224aafc313294019d98a25b35ef9d6. Stable release branch bdf68bb618e288446fdd8254a3c33adfea02b30d. Evidence closure 48911101130 passed, experimental source 1ae070aa344f93d521d8b938e1945ca1eea4c32a. Experimental source is a descendant of the V149 core (75 commits ahead at that checkpoint), not a branch to merge wholesale into the release carrier.

The canonical lease reconciler imports task_artifacts to verify a published completion. The default mobile package omitted that dependency and therefore could treat a valid uncertain completion as unverified. Move the original task_artifacts, atomic_completion and dependency-free effect_rules into the default explicit file allowlist. Do not include the desktop Runner, WorkerLoop, Pydantic effect receipts, fixtures or native education instrumentation. Existing probe packaging keeps the same canonical files. No new dispatcher, account DB migration or activation.

Certify exact source/package hashes, default-package imports, process recovery, valid vs tampered uncertain completions, duplicate rejection, and file truth rules with no site packages. Test all three Python versions and contamination denial. The host fixture test is not a signed APK or physical Android test.

Next: verify the generated default APK without experimental module injection; bind a bounded resident maintenance handler to canonical completion, real profile epoch and cancellation, with isolated storage and explicit activation. Retain existing release/update signature and account continuity. Full WorkerLoop, resident education, persistent learning, physical validation and release authorization remain open.
