# V134 physical acceptance — candidate frozen, not yet released

Source candidate 149e2ec1e82adbd13c31ae1ed0bc5e1ec5612899.
Exact-source gates 47739778287 (Android), 47739778336 (Runtime Truth),
47739778275 (Tríade Tests). Signing workflow 47740624920.
Baseline android-native-v133, SHA256 7749f528917df6235079941521213d86098d671f85562e84494e30f6f4a2087f.
Do not install until published and checksum/signer checked. Do not uninstall,
clear storage, reset Bodega, repeat curricula or redownload existing models.

## Evidence to capture, using the actual updater and existing account

| ID | Action | Acceptance condition |
|---|---|---|
| A01 | Update from V133 in Actualizar; open V134 | Version 134 visible. Same account, existing chats, models and settings accessible. No forced re-registration. |
| A02 | Inicio / Central / Formación | Resident observed, at least 2 reviewed lessons and 14 relations from prior physical observation, unless a documented curriculum change explains a difference. Do not reteach to conceal a loss. |
| A03 | Conversar: new chat, send Cuadrado es un tipo de cuadrilátero? | Completed answer with 2 proof steps and provenance conocimiento curricular · 0 llamadas al modelo. No model requirement. |
| A04 | Send ¿triangulo es un tipo de cuadrado? | Scoped unknown response (No encuentro...), not an unsupported claim of false. Same symbolic provenance. |
| A05 | Terminal: ledger.status immediately after A03 or A04 (optional if chat provenance already visible) | Last turn completed, provenance rust-resident-symbolic, safety approved; symbolic_receipt scope resident_symbolic_chat_v134, status 11 or 10 respectively, proof_steps 2 or 0, demand/model_calls/inference_permit all 0. Inspect only these fields; do not share account/session details or complete history. |
| A06 | Conversar: ask ¿Cuánto es 7 + 5? | Observe actual answer, source, and Supervisor. Native answer should be 12; any rejected/incorrect output is reported, not repaired by an invented receipt. A success without echo does not prove the retry ran. |
| A07 | If a real turn is rejected, open Supervisor | Last rejected turn remains visible; global state Limitado · turno rechazado unless real system blocker takes precedence. Qwen evidence separate from symbolic chat. Do not deliberately provoke unsafe or resource exhaustion. |
| A08 | Reboot tablet normally; unlock existing account if required, open Tríade | Existing chats and both curricula recover. Repeat A03 once after resident observation. Record if supervisor or overlay did not resume; do not infer survival from an old screenshot. |

A03/A04 require the running authenticated supervisor, fresh resource heartbeat,
available RAM >=1536 MiB, thermal status below severe, no power saver, and no
competing formation or preview. If not admitted, record DEFERRED with resources
and repeat only after the condition clears. Do not bypass Android protections.
Memory auto-indexing may run independently; zero model calls refers to the
accepted symbolic turn, not every process during the entire observation window.

## Regression and limitations
Prior source 0a64734db0c1e74b0016abcee2214dc50ea99ffb emulator run 47738927922
reported symbolic_chat=true, persisted_provenance=true, no_transport=true,
physical_question_variant=true, unknown_preserved=true. This used a synthetic
local test profile, not live Google or this user's tablet.
V134 scope does not include production paired model reuse, general learning,
GPU acceleration, Full Runner, or Bodega migration. No final physical PASS
before evidence. Record each result PASS / FAIL / DEFERRED / NOT_RUN.
No private photos, credentials or personally identifying information in Git.
