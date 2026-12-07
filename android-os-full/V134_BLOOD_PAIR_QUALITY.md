# Blood pair quality — independent V134 laboratory

Parent: 6e5ea09e8f3d0f1ddb03417daedad4de92900a24, whose Android emulator
certified one load and one reuse with release, not answer accuracy.
This separate branch keeps the V134 chat candidate unchanged.
Same pinned Qwen model, CPU, system prompt, two fixed arithmetic questions,
eight-token budget, greedy decoder, fresh context per query. Compare
two independent calls with a single paired call. Require exact 12 and 14
(with optional final period and whitespace) in both paths, not just
non-empty generations. Count model loads/reuses, context setup, native
and inclusive wall duration, and verify the shared engine is empty after
each independent call and after the pair. No performance threshold based
on one emulator run. Model SHA checked by the existing verified store.
No production caller or persistent cache, no user questions, no GPU claim.
Does not certify general semantic accuracy or physical device speed.
Tests pending. Keep the official V133 and candidate V134 chat separate.
