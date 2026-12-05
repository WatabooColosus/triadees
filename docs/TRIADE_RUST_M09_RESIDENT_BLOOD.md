# M09.5B — Bounded resident Blood
Single CPU llama model cache per process, same existing native mutex.
A successful resident call retains model weights, not context or sampler.
Next admitted call may reuse the same model; different path or failed
generation does not retain a model. Explicit unload, lazy expiry at 60s
(on next control/call, not timer), release on blocked/error/denied bridge
return. One-shot legacy ABI remains available with cache-conflict denial.
Actual load/reuse counts read from native engine; no mock counters.
Rust hybrid admits Load or Reuse only for pinned verified Qwen CPU under
the existing conservative memory floor. Native cache status is sampled
before the call; adapter is a cooperating serialized laboratory process,
not a general concurrent service. Fresh telemetry supplied per request,
but Central still reopens per JNI call, so adaptive cooldown is not
persistent. No continuous thermal cancellation or automatic idle timer.
Blood journal now appears in Crystal as distinct model episode namespace;
proposal/abstention/rejected output are not facts. Uncertain call triggers
Qualia reconciliation advice, no replay. Host panic/reopen test uses mock
callback, Android resident test uses actual model. Test requires one load,
one reuse, unload on deliberately missing thermal sample, three retained
Blood records across processes. No production acquisition or model download
manager, no authenticated session, no physical hardware test. V129 intact.
M09.5A was still executing when branched; cumulative gate must pass.
