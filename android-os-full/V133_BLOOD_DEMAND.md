# V133 Blood bounded demand candidate
Separate branch; V132 release candidate and V133 Android integration remain
unchanged. Reuse the resident symbolic interpreter, with no model inventory
or telemetry supplied, to distinguish a genuinely eligible ambiguous copula
from a symbolic result or an unsupported request. A demand is not permission
to load or reuse a model. Unknown truth is not a reason to invent facts.
No model callback, no new file store, no second inference engine, no
personal Bodega, no question persistence, no GPU claims. Tests use the
same reviewed curriculum and assert unchanged resident counters.
Next gate: reconcile existing canonical model acquisition, transport lock,
real model residency, measured resource governor and bounded interpretation
callback. Do not enable any production fallback until those gates pass.

## Shared native engine observation
Source audit: existing Qwen and Nomic JNI functions both hold the same C++ gate and create model/context as local RAII objects. Therefore no model is retained between successful calls. New JNI observation tries the actual mutex, releases immediately, and reports empty-at-sample or busy-unknown-model, never a lease. No cache rehash on heartbeat. Host contention test extracts the exact new function; full Android emulator test checks the model-free observation. Existing engine execution is untouched; admission and real GPU testing remain future gates.
