# PV36 release gate

Status: BLOCKED — experimental exact Android build only.

Requirements before any V137 publication:

- PV35 evidence review and PV36 exact Android, Runtime Truth and general tests must pass at the same candidate SHA.
- Native Central dispatch, zero-model specialist dispatch and cross-process candidate recovery must pass in the emulator.
- Instrumentation uses synthetic authority and preloaded synthetic cohort evidence. It does not attest personal authentication, a live Monitor lifecycle, or physical Xiaomi calibration.
- Real authenticated opt-in, revocation, foreground priority, Bodega maintenance and resource measurements must be exercised on-device.
- Resident transfer evidence acquisition and governed candidate admission are not yet implemented end-to-end. The test imports the lab candidate into cache only.
- No automatic learning or production promotion is authorized.
- Review the signed updater channel, package identity, signing certificate, versionCode and rollback procedure before creating a release.

V136 remains unchanged. No signed V137 APK is produced by this lab.
