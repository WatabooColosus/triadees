# H7.2D — isolated OpenCL admission fixture
Agencia Digital Wataboo. H7.2C host 47596814073 PASS.
OpenCL fixture inherits shared private model lease, fixed model hash,
preload resource admission, watchdog, device telemetry, one-shot
same-UID IPC and child retirement. Its generate method is deliberately
fail-closed; no native library load or CPU fallback. Disposable test
package has no model, native libraries or additional permissions.
Instrument actual three service admissions while lease owner holds lock,
verify distinct PIDs and zero monitor samples, owner death recovery,
and OpenCL rejection without model. Not an inference test and no
resource watchdog trip during inference. Production candidate untouched.
Next: real OpenCL JNI with independently verified device identity and
bounded offload evidence; app namespace availability remains unverified.
