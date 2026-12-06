# H6.4.35 — fix main-thread draft instrumentation
Agencia Digital Wataboo. Run 47591938705 confirms motor-ui PASS, actual
CPU ingress and restart PASS. Tríade Tests 47591938648 and Runtime Truth
47591938617 PASS. The remaining Android failure is explicit:
COGNITIVE_JNI_FAIL IllegalStateException: main thread required, in
motor-draft. DiagnosticReceiptClient.cancel() enforces its main-thread
contract; the draft fixture previously called pause/discard on the
instrumentation thread. Move the entire fixture onto checkedMain,
preserve all existing assertions and require reconciliation availability
for the frozen draft. Include stack trace on instrumentation errors.
No production behavior or permissions changed. Cumulative rerun pending.
Physical GPU not tested; V129 unchanged.
