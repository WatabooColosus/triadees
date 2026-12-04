# Mission: Google-verified identity, local-first Tríade OS

Owner: Agencia Digital Wataboo.

## Production prerequisite (not provisioned by this change)
Use the owner's Firebase project, not a shared developer account:
- Register Android package `co.wataboo.triade`.
- Permanent APK signing SHA-1: `44:57:08:85:D1:59:15:CD:FB:5E:0A:B3:20:2C:4B:43:B7:62:81:E9`.
- SHA-256: `F1:BA:92:E6:79:31:FE:AE:6D:99:3E:BE:8E:F0:B8:0B:E6:FE:24:95:18:BD:BE:04:E7:A5:89:DC:4F:A5:5B:DB`.
- Enable Authentication > Sign-in method > Google, configure support email and consent/branding.
- Download the updated Android google-services.json with Android and web OAuth clients. No Google password, service account private key or OAuth client secret is required.
- Keep experimental/debug signing identities separate. Do not switch production package, release key or Firebase project after binding real profiles.

## Design
Online: Credential Manager -> Firebase signInWithCredential -> reload and forced refresh -> verified Google provider identity -> explicit local unlock enrollment. Stable local owner is linked to the Firebase project and immutable provider subject/UID, never email alone. No Google token passes to Python or WebView. Only the trusted native callback may invoke enrollment.

Offline: unlock a previously registered local account with a separate salted PBKDF2 password. Proposed maximum 30 days since successful validation; the device clock is not a tamper-resistant time source. Offline unlock does not establish current Google revocation status. Existing local-only accounts are not silently merged or deleted. Their migration must require both local ownership and fresh Google validation.

Firebase stores registration identity; it does not receive conversations, neuron activity, model inputs or SQLite contents. No Gmail mailbox scope. App-private SQLite is not per-profile encryption against root or a compromised app process. A device-bound encrypted vault is additional work.

## Build overlay
After android-os-profiles/bootstrap.sh, from android-native run
`TRIADE_GOOGLE_CONFIG=/absolute/path/google-services.json bash ../android-os-google-auth/bootstrap.sh`.
The overlay checks package, production SHA-1 and OAuth clients; missing or mismatched config blocks the build. The overlay is not yet in the official publication workflow. No simulated Google sign-in is accepted as release evidence.

## Mandatory gates
- Local identity contract test (simulated trusted SDK claims only).
- Android Java/Gradle compilation, lint and dependency audit with actual configuration.
- Live sign-in and online registration of two test Google accounts.
- Cancelled/failed Google authentication must not open the Observatory.
- Offline unlock after process restart, wrong password, identity expiry.
- Profile switching, private history, revocation/revalidation, no automatic email-based account merge.
- Signed upgrade from 119 or latest published baseline, same UID and permanent signer, no uninstall.
- Real tablet validation. Only after these gates label GOOGLE_AUTH_CERTIFIED.

Current status: adapter, local contracts and build overlay authored; live Google registration and Android build not verified. Production configuration needed.
