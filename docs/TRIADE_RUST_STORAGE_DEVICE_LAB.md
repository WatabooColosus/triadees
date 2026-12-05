# M03 native storage execution gate

Separate synthetic database, three distinct Android shell processes: seed,
execute and verify. Execute rejects a deliberately wrong result before committing
the real calculation. Verify reads the persisted result and checks owner-scope
filtering, no redispatch, and SQLite integrity. Host process-race and recovery
tests remain mandatory. Android x86-64 emulator is not physical ARM64 or JNI
APK certification. Clock values are controlled fixture times; no authenticated
owner binding or real lifecycle scheduling. Cargo dependency lock remains
bootstrap-only until the generated lockfile is reviewed and committed.
