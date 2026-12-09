# PV36 release gate

Status: BLOCKED — experimental exact Android build only.

Requirements before any V137 publication:

- PV35 evidence review and PV36 exact Android, Runtime Truth and general tests must pass at the same candidate SHA.
- Native Central dispatch, zero-model specialist dispatch and cross-process candidate recovery must pass in the emulator.
- Instrumentation uses synthetic authority and preloaded synthetic cohort evidence. It does not attest personal authentication, a live Monitor lifecycle, or physical Xiaomi calibration.
- Real authenticated opt-in, revocation, foreground priority, Bodega maintenance and resource measurements must be exercised on-device.
- PV37 now implements resident transfer and governed candidate admission. A new fresh-directory instrumentation scenario must prove 36 real native calls and zero-call restoration across three processes. The older PV36 imported-cohort test remains separate.
- PV37 uses the real dispatcher and native host with synthetic authority, not the authenticated Monitor lifecycle. Any unscorable or contradictory cohort must remain blocked rather than force candidate admission.
- No automatic learning or production promotion is authorized.
- Review the signed updater channel, package identity, signing certificate, versionCode and rollback procedure before creating a release.

V136 remains unchanged. No signed V137 APK is produced by this lab.

## Stabilization finding

PV36.6 Android specialist dispatch failed with `specialist_evidence_unavailable`. Source availability is a plausible cause because PV32 uses inspect.getsource. The exact experimental build retains source and checks the on-device function digest against checkout bytes before native tests. This is a diagnostic candidate, not a confirmed fix until Android passes. The production packaging and startup cost remain to be evaluated. Specialist failures now report only stage and exception type. Consent generation invalidates earlier fences on every opt-in change.

### Resident scheduling

The previous fixed Bodega-before-education order could starve education if semantic indexing consumed each idle metabolic opportunity. The experimental Monitor now alternates first position only when education is due, explicitly authorized and the shared observation indicates an idle owner or no ledger. Bodega is still invoked every heartbeat; both routes keep their independent resource, consent, foreground and metabolic gates. The opportunity probe verifies the idle/rest distinction, not end-to-end fairness or physical latency. No recovery thresholds were reduced.
