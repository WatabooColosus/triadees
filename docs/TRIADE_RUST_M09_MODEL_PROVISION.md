# M09.8A — Model provisioning, isolated experimental app
Explicit download from fixed Qwen catalog URL over HTTPS, bounded redirects,
timeouts, disk-space check, cancellation, 600 MiB maximum and SHA-256 pinned
by existing BloodResources. Local content URI import via Android SAF.
Atomic move from private temp file; reject corrupt content, never overwrite
existing unverified file; no model included in APK. Download has no user
credentials, upload, or automatic external research. Runtime remains
foreground-service based. A dedicated worker avoids blocking pulse; explicit
cancel and service stop request cancellation, network read timeout bounds
normal cancellation latency; provider read may block and abrupt process death
may leave private partial file. Hash checked again on actual Blood calls.
CI tests real file installation, corrupt rejection and prior Blood tests;
network downloader and actual SAF selection not certified by fixture.
No credential integration yet, no automatic downloading without opt-in,
no productive package upgrade, no migration, no stable signing. V129 untouched.
Navigation/presence cumulative gates remain; Python legacy suite not green.
