# PV18.9 — Physical Android acceptance protocol

Status: NOT_RUN. No physical device evidence, no release authorization.

Candidate baseline: `bb6f2ceff83db22f77f4776a9159c1a72cf95294`.
CI prerequisite: Android convergence workflow run 47948321562, plus general required checks on the same commit. If a later candidate is used, record its exact SHA and corresponding results instead.

## Release boundary

The CI debug APK is built using compile-only Google identity configuration. It is not an update for an installed production instance. Never uninstall the existing signed app, clear app data, disable signature checks or use the CI fixture as a production login. A physical candidate requires the approved release identity, verified signer compatibility with the installed APK, a monotonically increasing versionCode, SHA-256 and a recoverable user-authorized backup of the existing profile. No model downloads, wipe, root or firmware changes are prerequisites for this protocol.

## Device and measurement

Record actual model, Android/HyperOS version, APK version, candidate SHA, charging state, battery percent, thermal status, available RAM and app PSS when displayed. Do not infer GPU use from graphics or estimate CPU when unavailable. Collect only user-approved screenshots and aggregate numbers. Use existing in-app Supervisor, Recursos, Bodega, Neuronas, Laboratorio and system battery settings. Optional ADB only if already available; no PC required.

## Acceptance cases

| ID | Scenario | Acceptance |
|---|---|---|
| P01 | Signed update | Existing account and history survive; version and identity match; no destructive migration. |
| P02 | Cold start / offline unlock | Previously validated authorized account unlocks without Internet; incorrect key rejected; no test identity. |
| P03 | Shared model chat | Ordinary local conversation returns a verified trace; roles use same model identity when both observed. At most three generation transport attempts, not counting embeddings. |
| P04 | Context retry | If a real retry is observed, record generation_budget; one Hypothalamus model attempt at most. If not observed, NOT_RUN; no manufactured failure. |
| P05 | Bodega foreground | Authorized completed questions enter backlog and are indexed automatically when resources permit; no duplicate vectors. |
| P06 | Bodega minimized | Enable authorized supervisor, minimize, observe index progress when admitted. Stop/logout must pause access. |
| P07 | Privacy | Opt out a fictional test question; it must not enter semantic retrieval or formation observations. Do not clear real index just to test. |
| P08 | Adaptive rest | Check four healthy samples across nominal 90 s; status remains advisory. Resource denial or unavailable telemetry never displayed as recovered. Do not deliberately heat device or drain battery. |
| P09 | Resident continuity | Observe at least 10 min, minimize/return, inspect heartbeat and actual receipts. Stop/restart via in-app controls; record actual gaps. No claim of perpetual service. |
| P10 | Formation | Run formation.observe using authorized runtime metadata; candidates remain inactive. Empty candidate list is valid if no recurrent errors. |
| P11 | Qualia / ontology / Crystal | Run qualia.observe; hypothesis-only, no stable memory writes, no model calls. No claim of general reasoning improvement. |
| P12 | Resource comparison | 5 min idle baseline, 10 min normal chat plus supervisor, 10 min minimized. Record RAM/PSS, battery and thermal samples before/after. Stop if severe thermal or low-memory warning. |
| P13 | Display and navigation | Verify portrait/landscape, keyboard, back navigation, Supervisor panel and Bodega retry count. No clipped actions. |
| P14 | Recovery | Restart application normally, unlock if needed, verify history and pending backlog. No forced uninstall or app data wipe. |

Each case is PASS, FAIL, BLOCKED or NOT_RUN with timestamp, evidence reference and observed behavior. No numeric certification percentage until actual case results are recorded.

## Exit gates

Physical acceptance requires every critical security, identity, data-integrity and resource safety case to PASS; optional or unobserved cases remain explicitly NOT_RUN, never auto-pass. Any blocked login, lost history, cross-account leakage, crash loop or overheating stops rollout. Existing signed release remains unchanged until a valid candidate is reviewed. Full WorkerLoop, continuous model residency, autonomous learning and general ontology competence are outside this certification.

Decision record: nominal recovery is four healthy supervisor observations, not an energy percentage. The compact-context PV16 experiment was not admitted. This protocol intentionally does not repeat it or introduce new runtime code.
