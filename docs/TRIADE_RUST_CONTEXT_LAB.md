# M05 typed contextual handoff and Android model-store correction

Run 47556642894 passed the host store/routing gate but Android failed with
PermissionDenied during model import. The exact failing syscall is not known.
Replace hard-link publication with an app-private same-directory rename and
per-model cooperative writer lock; retain size, SHA-256, file and directory
sync, and refusal of corrupt existing content. Lock left by a process crash
requires future explicit reconciliation; no permission escalation. Android
must retest this change, not assume it fixes the failure.

Hypothalamus and Central now use the same synthetic request. First real
generation supplies a bounded enumerated tone to the Central system prompt.
Unknown or injected free text becomes Unknown and is never copied. Tone is
advisory, not evidence or authorization. The second real generation is routed
separately with unchanged resource/authorization inputs. Both outputs and
quality observations are recorded, not promoted to facts. The integration
marker proves a typed handoff and two successful calls only, not correctness.
No general intent resolver, full safety equivalence, ontology graph, learning,
persistent history, authenticated session or production APK exists here.
