# M03 versioned capability dispatch lab

The exact prior storage source fbfc043 passed host and Android execution in
run 47554187833. This new lab integrates the portable core with SQLite using
two compiled capabilities, sum and comparison. Mission identity includes the
operation version; unknown capability IDs are rejected and reusing an
idempotency key with another operation fails. The verifier selects the same
persisted operation and independently checks the result using widened arithmetic.
No shell, inference, permission elevation or generated code is available.

Schema version 2 is a new isolated fixture format. Version 1 databases are
rejected, not migrated; neither is the production Bodega opened. The queue is
still experimental, with caller-provided fixture times and owner labels, not
authenticated permissions. The Android test seeds two tasks, executes each
in a separate process, and verifies both after restart. Host tests include
operation substitution, wrong results, unknown operations and refusal of an
old lab schema. No claim of generalized Runner or production integration.
