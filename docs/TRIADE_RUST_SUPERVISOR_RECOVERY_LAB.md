# M07 Supervisor interruption recovery laboratory

Reference: triade/metabolism/recovery.py and Android metabolic continuity.
Heartbeat schema v2 rejects v1 rather than migrating it. Every cooperating
writer acquires a SQLite BEGIN IMMEDIATE reservation on a separate stable
sidecar path; release on clean stop or process death. Explicit reconciliation
records the old heartbeat identity and marks it interrupted in one transaction.
No recovery based merely on unreadable procfs. Never delete the lock database.
Requires a private canonical path, no aliases, no external writers, and no
untrusted modifications to either DB. Not a distributed lock.

New same-boot experiment: complete one real arithmetic mission, reject a second
reconciler while the writer is live, start and compute another mission without
committing it, exit with code 77 without destructors, reopen and reconcile,
wait for real lease expiry, quarantine the uncertain mission, run a new one,
then verify both completed missions and the quarantined one in a third process.
No automatic replay. All fixtures isolated, no V129/Bodega change.
No cross-database atomicity, boot identity, reboot recovery, OS kill certification,
automatic restart, external effects, production scheduling or 24h endurance.
This is an explicit laboratory recovery command, not an unattended supervisor.
