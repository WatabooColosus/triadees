# H13/A11.18 — native uncertainty lab

Host run 47929683290: 8 tests PASS (0.009s). Frozen protocol SHA256
c163a72bc7496c52b9b45545266fd782cdc02000093c59f140130ae3f32e60ff.
Separate Android branch packages the unchanged protocol and invokes 96
real native provider calls. Replaces only the 48-call experiment within
this new lab; prior branch, result and artifacts preserved. Original
8-call baseline lab and all other instrumentation assertions retained.
Same Qwen 0.5B digest, 2 threads, ctx1024, GPU0, 16 token limit.
Record partial rows atomically per call and final report; export partial
on exit even if instrumentation fails. Extended CI timeout for increased
planned call count; no change to device execution budgets.

Host tests are synthetic. Corpus not blind or independent. Source audit
did not establish native context reset; do not claim context freshness
or learning across process restarts. No external authentication of
self-reported receipt digest. No competence, weight change, or
production promotion. New Android run pending. No Hypothalamus runtime
adaptation enabled: assess raw model behavior first.
