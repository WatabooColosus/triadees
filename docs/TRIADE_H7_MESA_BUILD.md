# H7.3F — Pinned Mesa source-build evidence

Agencia Digital Wataboo. H7.3E specific audit run 47602155800 succeeded; general CI status is independent. Select Mesa 25.3.6 (2026-02-19), a fixed bugfix release for an initial reproducible-input experiment, not a claim of latest or security support. Official release SHA-256: 59217efeac3b64e7ced958324b9db7494f1e0741aeb22d780276514cc1b8f206. Build unmodified upstream release using Android NDK r28c, API 34, KGSL, Vulkan-only, pinned Meson 1.9.1, no automatic Meson dependency downloads. Record host package versions, compiler, build configuration, source/license file digests, output digest, ELF metadata and independent H7.3E dependency result. No driver binary uploaded, no device access or execution. Build tool packages are not all hash-pinned, so this is not a bit-reproducibility claim or complete supply-chain attestation. License inventory is not completed license review. Catalog remains empty; no driver admitted. Fail closed if dependencies or SONAME differ. Future work: review actual evidence, source/license and ABI, then isolated private loader admission; no stock driver replacement, no root, no changes to V129 or H6.4 candidate. Bodega remains deferred.

References:
- https://docs.mesa3d.org/relnotes/25.3.6.html
- https://docs.mesa3d.org/android.html
