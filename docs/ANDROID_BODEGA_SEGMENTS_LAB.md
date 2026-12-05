# Bodega: source segmentation laboratory

This step is intentionally isolated from the signed V128 and resident candidate.

- UTF-8 spans of at most 512 bytes; at most 64 KiB of original input per request.
- Exact reconstruction, byte offsets, ordinal, SHA-256; no generated summaries.
- Host tests cover multibyte characters, whitespace, missing spans, corruption and size bounds.
- A whitespace-only span is preserved for reconstruction but must not be sent to Nomic.
- NOT integrated: durable per-segment queue, Nomic vectors, transactional publication, retrieval, consent migration or long chat input. Existing deferred records remain deferred.
- Next gate: one segment per idle cycle, resume after interruption, validate current source hash and owner at commit, publish only complete source manifests, retain original history and respect deletion/exclusion. Never treat generated answers as established facts.
