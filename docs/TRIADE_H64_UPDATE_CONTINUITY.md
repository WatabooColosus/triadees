# H6.4.37 — continuity of installation identity
Agencia Digital Wataboo. Independent package verifier now extracts
versionCode from actual APK SDK badging. Advisory compatibility
compares independently verified installed and candidate receipts,
requires same package, same signer, strictly increasing versionCode,
distinct APK digest and separately established migration evidence.
Identical package/signature/version/digest means already installed.
No automatic install, uninstall, downgrade, key generation or release.
No trust in arbitrary JSON; caller must verify both artifacts and actual
installed identity. Migration boolean is caller-provided, not proof.
Signing key rotation not supported by this conservative policy.
Production key custody remains unconfigured by this work. Use an
owner-controlled existing signing identity, protected secrets and
documented recovery; never commit key material. A new experimental
signer cannot update prior ephemeral builds with same package name.
Preserve existing data and stop on signature mismatch.
Current physical certification NOT_RUN. V129 unchanged.
