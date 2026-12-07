# PV18 integration baseline reconciliation

Status: candidate, not merged, not a signed release.

- Experimental Android certification baseline: bb6f2ceff83db22f77f4776a9159c1a72cf95294.
- Certified integration source: dd46b21c5676d1eeb9d83c4ed68f5f397621cef8.
- Common ancestor: 68fb45f499f88194837bae8fef18583294d235e7.
- GitHub compare: 462 experimental-only commits, six integration-only commits.
- Reverse comparison enumerates six files. The README was unchanged in the experimental branch relative to the common ancestor. Four architecture files were absent. The SQLite test was modified independently in both branches; the integration version retains subprocess isolation and adds opened/closed count checks and diagnostic output.

Copy the six exact file contents from the certified integration source onto the separate acceptance branch, then verify blob identities and rerun required checks. This is selective file reconciliation, not a Git merge and not proof of compatibility across all 462 commits.

| File | Integration blob SHA |
|---|---|
| `README.md` | `6a06dff3a017d74ac28b6ae6c69e80f7d3970366` |
| `docs/TRIADE_MISSIONAL_ARCHITECTURE.md` | `09a6b5d5225c9676d407d71e32eb27d6df24721c` |
| `docs/assets/triade-os-full-architecture.svg` | `9f96142226eba816b176a163f1274017fcb6cc0e` |
| `tests/test_architecture_contract.py` | `f74e3deb00360be1bd76e00895bfa54cbb940da5` |
| `tests/test_db_connection_lifecycle.py` | `901bef2b85c3b515ab214ed188ee4b75e83ef08f` |
| `triade/core/architecture_contract.py` | `876012c49261218e5a24a884ce2f4ddeb74469ca` |

The existing Android build runs against its unchanged baseline; this reconciled candidate requires its own certification before release. Do not sign or publish an APK from a failed or unverified candidate. No new runtime capability or model change is introduced here.
