# V127 — release preparation, not a release

Source: `fd9ee273a1c1a4c6f15dffd16799b2b20c0d224c` on `android-resident-life-lab`.

Exact-source gates (all must finish successfully):
- Integrated Nomic Android preflight: 47535658843
- Runtime Truth CI: 47535658817
- Tríade Tests: 47535658947

This preparation branch does not trigger the signing workflow on push. It is not a release authorization or publication. If source changes, update all pinned run IDs and source SHA together; never transfer certification to another revision.

The candidate workflow retains the V126 permanent signer, package name, 1 GiB updater limit, embedded model hashes and isolated offline gate. It verifies in-place upgrade from published V126, installation identity and denial of unregistered resident access. Candidate APK and startup evidence are CI artifacts only. Publication requires a separate exact-artifact promotion after successful signing and smoke tests.

Known scope limits: laboratory cognition and bounded resident maintenance/Qualia/LifePulse observation; no production continuous Runner, no autonomous learning promotion, no GPU/NPU inference certification. Physical authenticated upgrade, real Google sign-in, Keystore and personal history remain unverified until exercised on device.

Latest published baseline observed: android-native-v126. No production changes in this preparation branch.
