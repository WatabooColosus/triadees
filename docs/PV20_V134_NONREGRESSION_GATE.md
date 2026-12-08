# PV20 / V134 non-regression integration gate

Status: BLOCKED for signed upgrade until combined source is certified.

## Exact sources
- V134 signed candidate source: 149e2ec1e82adbd13c31ae1ed0bc5e1ec5612899.
- V134 signed candidate workflow: 47740624920 (success). This does not establish publication or installed version.
- PV20 experimental source: 3905f17e5fa4151d76dd2c532b85f329543f86d2.
- PV20 Android certification: 47956611402 (in progress at audit).
- Common ancestor: 660d6491e7b44a6b3998e2b9ca7107e665e0a37c.
- GitHub compare: diverged, PV20 ahead 424, behind 66; file listing limited to 300.

## Verified incompatible surfaces
| Path | V134 blob | PV20 blob |
|---|---|---|
| android-os-google-auth/bootstrap.sh | e4eb3669d911fb861e4ffc88fbd7738039e30a9a | ead2156db04f3eb3309b7dc6467ced25fcf4b515 |
| android-os-profiles/bootstrap.sh | 530d292fddf4be1328a7db264c9df4bcc771a552 | c1e4efc6d42a021d72bc62122427ccc91d671765 |
| android-os-profiles/profile-ui.jsx | 9d3ee8127bda5921693af97b7c8abe1aa84dcb99 | c42dd4f65e1348f339b28a225806c2495d30835f |
| android-os-profiles/local_profiles.py | 8ce8b65fb94048e3e9347516dc4d6a9dc4e96a97 | f08c1316a81848376200ff6114e0b4898bdbc366 |
| android-standalone/inference-bootstrap.sh | 88ffc565d1c41df96a134dc27ad12ff6fc439174 | 88e9bfe1cef99c21c8c911e8e81d926c1e6a98f8 |

PV20 does not contain android-os-full/private_ontology_bridge.c or android-os-full/ResidentRust.java at the inspected SHA. Its profile UI lacks OrganismHome, and its account path lacks rust-resident-symbolic. The V134 bootstrap supports optional model bundling, unlike the inspected PV20 bootstrap.

## Integration order
1. Use this branch based on exact V134 source. Preserve Rust JNI, private ontology, resident routing, organ UI, account and updater contracts. No wholesale replacement from PV20.
2. Compare canonical Crystal, Qualia, continuity, educator, registry and architecture contracts at both tips and common ancestor. Port compatible changes and targeted tests first.
3. Reconcile mobile package manifest, scoped formation/Qualia diagnostics, metadata privacy, semantic retry and generation budget individually. Preserve Rust symbolic path. Resolve source-level overlaps with explicit tests.
4. Reconcile supervisor telemetry and adaptive rest without duplicating services or changing existing authorization. No production learning or promotion based on synthetic evidence.
5. Test model-free build and on-demand acquisition, both ABIs and Rust JNI. Test old signed installation identity, offline gate and authorized account history where evidence allows.
6. Require general tests, combined Android CI and signed candidate smoke tests on exact combined source. Compare actual published release and installed version before assigning a higher versionCode. Never downgrade or uninstall. No release publication until gates pass.

No production signing workflow is activated by this document. No private signing material is requested or stored. The PV20 certification remains on its unchanged source. This is an integration plan, not a completed merge.
