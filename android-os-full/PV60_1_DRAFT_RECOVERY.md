# PV60.1 — Recovery of the existing V148 release draft

Run 48829013400 passed all binary, signer, source and candidate checks. Release creation uploaded both assets, but querying the draft via releases/tags/android-native-v148 returned HTTP 404. The draft is present with release ID 478518456, target 689468a0ed3bf4aeadcb5baffd627a08003fb4d3 and exact APK/SHA256SUMS asset digests.

Recover only that draft by numeric ID; retain all previous binary and certification checks. Reject any other equal or newer release or draft. Verify both uploaded asset digests and sizes, target and draft state. Create the exact missing tag if necessary, verify the tag resolves to the certified build, then publish via PATCH on the numeric ID. Finally verify the public tag endpoint. No rebuild, re-signing, replacement, or deletion of existing assets. No claim of publication until actual public verification.
