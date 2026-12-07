# V133 paired Blood model reuse candidate
A bounded diagnostic reuses weights for exactly two fixed synthetic queries
under the same shared Qwen/Nomic native mutex. Each query creates a fresh
context, sampler, batch, deadline and prompt. RAII and explicit reset release
the model before returning. No idle cache, timer, production caller, second
engine, GPU offload or conversation memory. The Java diagnostic rejects
non-debuggable APKs. Refactored ordinary generation shares the same decoder.
Full app debug CI installs the exact SHA-verified Qwen into the existing
private canonical cache after APK installation; APK assets remain model-free.
The test runs normal generation and the pair, checks actual token counts
and empty engine before/after. Timings are evidence, not a promised speedup.
Emulator test pending; physical ARM64 performance not certified.

## Fix 01
The full application bridge rewrites the native system message after base inference generation. Refactoring had moved the template into a helper without passing the system argument. Fix: explicit system parameter in the shared decoder and a corresponding bridge rewrite for the ordinary route. Fixed diagnostic prompts keep their own constant system message. The first compile failed at ARM64 before emulator execution; this correction is not yet certified.

## Fix 02
The full-app profiles bootstrap replaces the entire model() to run() Java segment, inadvertently removing the paired probe placed there. Move the diagnostic Java method into that replacement so the actual generated source retains it. Native method remains unchanged, and the diagnostic remains debuggable-only. The preceding retry compiled the native decoder but failed compiling the instrumentation Java before emulator execution. No paired inference result yet.
