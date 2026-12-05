# Android Nomic / hardware laboratory

Status: EXPERIMENTAL STORAGE ONLY. No native model transport, packaging, automatic
indexing, or production conversation retrieval in this branch yet.

## Next integration gates

1. Pin a licensed Nomic GGUF artifact and SHA-256; verify size, architecture, pooling,
   tokenizer and 768-dimensional output. The v1.5 model expects task prefixes
   `search_document: ` and `search_query: `. Validate Spanish retrieval separately.
2. Add a distinct JNI embedding operation; do not reuse generated text as a vector.
   Test finite nonzero output, repeatability, semantic ranking and negative controls.
3. Serialize Qwen and Nomic operations under the existing resource governor. Begin
   CPU-only, one model resident, bounded input, no silent network fallback.
4. Connect authenticated account-scoped source IDs to the experimental index. Validate
   current source hash before using a result, remove vectors when sources are withdrawn,
   and never index passwords or permission data. Treat retrieved text as untrusted.
   Index storage is app-private only after integration, not encrypted at rest by this
   primitive. Do not import production history into the lab.
5. Verify actual Vulkan compute and compare CPU versus GPU inference with identical
   model hashes and prompts; record latency, tokens/sec, memory, thermal state,
   correctness and fallback. OpenGL readback is not proof of Vulkan inference.
   NPU stays blocked until an actual compatible backend executes.
6. Keep certification and signed release on android-os-convergence separate from
   experimental development. Never mark semantic recall or GPU/NPU PASS on fixtures.

Test command (synthetic vectors only):
```sh
python -m unittest discover -s android-os-nomic -p 'test_*.py' -v
```

References: https://huggingface.co/nomic-ai/nomic-embed-text-v1.5
and https://github.com/ggml-org/llama.cpp/blob/master/docs/android.md .
