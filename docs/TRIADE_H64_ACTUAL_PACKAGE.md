# H6.4.31 — Verify actual baseline bytes
Agencia Digital Wataboo. Independent lightweight CI fetches the pinned
successful source run and artifact metadata, then downloads the original
ZIP using GitHub's read-only Actions token. Exact ZIP size/digest and APK
hash, actual Android SDK signature, package, permissions and contents
are checked. The token is not published, no new APK is built or installed,
and only the verification JSON is uploaded on success. Strict ZIP layout
and digest are fail-closed. If GitHub serves a different ZIP representation,
the gate fails; do not silently substitute another digest.
Host synthetic verifier 47592186413 PASS. Actual workflow pending.
Physical test remains NOT_RUN, temporary signing not production identity.
V129 untouched; V130 closed.
