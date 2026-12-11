# PV56.0 — Qualia archive ancestry integrity

The existing archive verifies its payload checksum and anchor, but did not independently check the archived parent run against the referenced parent's anchor on restoration. Validate the parent identity, chain, depth and bridge count, including root invariants. A checksum is not an authenticity proof.

Regression modifies a child's parent run, recomputes the checksum, and verifies recovery still rejects that structurally inconsistent packet while preserving the valid parent. Existing canonical Qualia, Crystal and archive fixtures now run in the cumulative mobile workflow. No learning or promotion authority is granted; no new store, model or scheduler. Production APK lineage and physical integration are still separate gates.
