# Android Full: Bodega semantic retrieval acceptance

Status: BLOCKED_NATIVE_EMBEDDINGS. Do not claim Full integration.

Observed in release 120: native Qwen generation, authenticated profile, SQLite
history, local arithmetic diagnostic and technical trace. The mobile provider
`android-os-bridge/android_native_provider.py` explicitly reports
`embeddings_supported: False` and its embed method returns failure.
The mobile cognitive slice marks semantic recall unavailable. The original Full
Runner device experiment is also blocked by Python native dependency packaging.

## Model selection
Retain the existing Nomic Embed Text intent; test official GGUF v1.5 first.
Compare official v2-moe multilingual GGUF for Spanish retrieval. Do not select
or download a production model without measuring actual Android memory peak,
latency, retrieval quality and total package size.
Sources:
- https://huggingface.co/nomic-ai/nomic-embed-text-v1.5-GGUF
- https://huggingface.co/nomic-ai/nomic-embed-text-v2-moe-GGUF

## Required implementation and certification
1. Pin exact model revision, file SHA-256, license, vector dimension and supported
   llama.cpp version. No remote fallback or fabricated embeddings.
2. Extend real JNI provider with an embedding operation; validate finite,
   nonzero vectors, dimensions, correct model hash and task-specific prefixes
   (search_document/search_query as specified by selected model).
3. Keep Qwen and Nomic behind a shared resource admission gate. Load one at a
   time; measure actual PSS peak, RAM, thermal condition and duration.
4. Persist index in app-private SQLite per authenticated owner; index real saved
   turns with source IDs, model revision and text hash. Reindex safely when
   model identity changes. No mixing of different embedding spaces.
5. Retrieve by owner and relevance; pass bounded, attributed text to Central
   as data, not instructions. FTS5 fallback explicitly labeled lexical,
   never semantic. Preserve existing conversations and do not silently delete.
6. Test Spanish paraphrases, unrelated distractors, user isolation, restart
   recovery, deleted text removal, resource refusal and offline JNI execution.
7. Connect original Bodega and Runner contracts; verify complete real cycle,
   no synthetic model evidence; test Creadora/Formadora independently.
8. Publish only signed in-app updates after gates. If the model exceeds APK
   constraints use a verified in-app model download with independent hash,
   license and resource validation. No Termux, Ollama or root required.

This is an acceptance specification, not a completed implementation.
