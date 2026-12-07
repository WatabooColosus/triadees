# H14.0 — Convergence baseline and Android integration gates

## Frozen references (7 December 2026)

- Android convergence: e7f117d1af5d3b8c65be0562fd1440918e6571c0
- Cognitive candidate including exact Ruff correction: 99b5adce9025ea4cd91ae082a5341dd5450345a2
- Native uncertainty lab: 04e41055ddd973c303f22af79972617e1c7a738c
- Original draft PR #221 remains open; do not merge it as-is.
- Published APK v133 is a prerelease, not this candidate.

## Reconciliation

Android convergence added two commits since common base b2592c90.
They affect five paths. Four are byte-identical in the candidate:
README, missional architecture, SVG, architecture_contract.py.
The fifth, architecture test, differs by one negative case. Retain both
the contradictory/unverified and invalid-boolean cases. The merge tree
uses the candidate tree with this test union and this audit note.
Create a two-parent commit, not a merge to the live branch.
Verify diff against both parents. Do not merge the native laboratory
wholesale (different lineage, 419 commits ahead and 4 behind at audit).
Do not move any branch running certification.

## Mobile package findings

At native lab 04e41055, explicit package_mobile.py manifest omits:
- qualia_packet, continuity, publication_journal, curiosity_review,
  historical_contrast, ontology_context, prompt_profile, evidence_profile,
  communication_shadow, budget_review, QualiaBus, LearningPipeline.
- Knowledge graph migration 005 is not listed.
QualiaBus imports LearningPipeline eagerly, even if ingest_learning=False;
LearningPipeline imports Ollama client, model policy, semantic governance,
semantic store and trust store. Do not copy the entire desktop learning
stack or pretend it is available. First isolate its optional dependency
without replacing behavior; separately test explicit unavailable paths.
Check package migrations and imports in isolated packaged Python, not
just desktop tests. Verify actual manifest hashes and runtime entrypoints.
Read-only ontology projection still requires authorized domain and IDs.
Candidate communication and budget review do not authorize execution.
Native learning evidence and Crystal admission remain governed.

## Gates, in order

1. Full Python suites and style for accumulated cognitive candidate.
2. Reconcile with latest Android base, no loss of tests or identity.
3. Explicit mobile dependency closure and migrations; isolated import and
   execution with no Ollama/network assumptions. No dummy modules.
4. Native Android benchmark and protected-state checks; actual outcomes,
   including negative results, preserved.
5. Integrated signed APK candidate, SHA256 and manifest; no production
   release before evidence and user review.
6. Physical tablet: offline recovery, RAM/thermal/battery, model lifecycle,
   permission boundaries, GPU only when genuinely measured.

148 focused functional tests and 8 runtime concurrency jobs passed at
42e5f672. Two full suites active at inspection; formatter correction
99b5adce not yet certified. Native 96-call benchmark active; no scores.
This reconciliation is a detached candidate only, not a certified APK.
