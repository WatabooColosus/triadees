# M09.9 — Physical validation protocol (Xiaomi Pad 7)
Agencia Digital Wataboo. Status: PREPARED, NOT RUN.
Candidate source: 50088c49e7a45d4cf30c48985031c56775ede188.
Gate: 47576025699 must succeed, and the verified candidate artifact must
contain the APK, SHA256SUMS and package/signature receipt. Do not install
the instrumented lab APK. Record APK digest, certificate fingerprint,
Android version/build, ABI, RAM and free storage; do not record passwords,
device serial or personal data. V129 remains installed and untouched.
Do not uninstall an existing experimental install to bypass signature
conflict; first preserve its data and stop the test.

## A. Installation, identity and lifecycle
A01 Install candidate co.wataboo.triade.experimental alongside V129.
PASS: both icons and separate app settings; candidate opens locked.
A02 Cancel credential prompt. PASS: controls remain hidden.
A03 Authenticate with Android credential. PASS: UI visible, session
identifier displayed. Do not share credential.
A04 Activate organism; wait 10s. PASS: real cycle advances, no fatal
error; record cycle at start and end. FAIL if unavailable/failed.
A05 Lock application. PASS: no protected commands or input visible;
unlock and verify cycle has advanced. Test after five-minute expiry.
A06 Explicitly stop, wait until stopped; restart. PASS: no stale counts,
same installation identity and verified previous diagnostic count.
A07 Minimize, reopen, navigate all five pages. PASS: advancing pulse.
A08 Overlay consent denied then granted via OS Settings. PASS: not shown
before permission+explicit activation; tap returns; long press hides;
hiding retains pulse; explicit stop removes marker. Revocation may kill
process; record interruption rather than treating it as clean stop.
A09 Record battery policy and notification grant; no system setting
changes without user's action. Do not require root.

## B. Resources and model
B01 Resources: record RAM available/total, thermal state, ABI, CPU,
storage, network and declared Vulkan. PASS: actual values or explicit
unknown, no claim of certified accelerator.
B02 Authorize one fixed catalog Qwen download on Wi-Fi with sufficient
storage and battery. PASS: SHA-256 verified, no model bundled in APK.
B03 Cancel a new transfer if applicable; no partial file promoted.
B04 Disable network after verification. PASS: physiology and local
access still work. Never download a replacement simply to pass.
B05 On Misiones, request a diagnostic. PASS: positive verified mission
ID and count increments exactly once; retain across clean restart.
If rejected, record code and actual resource readings; do not change
limits without evidence. A locked UI cannot initiate a new diagnostic.

## C. Cognitive limitation and readiness gate
Code audit: fresh Central::open initializes schema/registry but no
ontology facts. Known triples in CI are seeded by native op1 fixture.
ExperimentalManifest excludes instrumentation; UI exposes neither a
reviewed knowledge import nor a real evidence assessment flow. The
parser needs existing concept labels, and Blood only interprets a
narrow ambiguous copula over known concepts. Thus clean candidate can
validate truthful abstention and physiology, NOT reproduce the
instrumented learning or Blood success using arbitrary text.
C01 Ask an unknown question. PASS: honest unknown/unsupported, no
fabricated proof; check experience count if visible.
C02 Record ontology/Crystal/Qualia dashboard before and after. PASS:
actual displayed counts or explicit absence; not a proof of education.
C03 Real reviewed knowledge ingestion, independent assessment, held-out
transfer, revocation and Blood on clean candidate: BLOCKED pending
M09.8F knowledge onboarding. Do not invoke fixture op1 on user device.
M09.8F must separate source provenance, user-provided assertions and
independent review; bounded explicit import, schema/consent checks,
no automatic promotion of model output. Retain existing storage
boundaries, no full Bodega redesign. Add clean-install regression.

## D. Short stability before prolonged test
Run 15-minute then 60-minute sessions with screen on/off and normal
device use; note cycle at intervals, battery % and thermal status,
unexpected stops, recovery, CPU/RSS if measured, and remaining
storage. Do not infer uninterrupted execution from two samples.
No indefinite wakelock or background bypass. Stop if excessive heat,
rapid battery drain, failed heartbeat or instability. A 24-hour trial
requires short sessions PASS, real measured continuity evidence and
explicit approval. Never claim it from emulator tests.

## Evidence record
Test ID | PASS/FAIL/BLOCKED/NOT_RUN | time | before/after | evidence |
error | repeatability. Separate screenshot of status from evidence of
actual inference. Redact private information. Preserve both failed and
successful observations. Full OS production gate remains CLOSED:
stable signing, verified migration, real cognitive onboarding and
assessment, legacy CI debt, physical ARM64 execution, GPU/NPU optional
verification and Bodega remain unresolved.
