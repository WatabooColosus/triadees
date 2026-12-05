# Curriculum restart incident — targeted regression
F2B Android fails at numbers assessment after geometry, three queries,
service stop/reopen, retained geometry query, then numbers. Earlier host
test evaluated both curricula in one Central instance before reopening.
This test reproduces the logical sequence and scope, including direct,
transfer, unknown, restart, withdrawal and second restart. It does not
reproduce Android lifecycle, JNI mutex contention, session expiry, or
service scheduling. PASS would narrow the cause, not certify Android.
No production code change, no model, no APK, no weakened gate. Existing
diagnostic run 47578476690, host Vulkan repair 47579050271 and ARM64
repair 47579243336 remain independent. No further feature accumulation
until incidents classified. V129 untouched.
