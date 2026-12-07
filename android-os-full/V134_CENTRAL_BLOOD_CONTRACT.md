# V134 — Central/Blood single-preview contract

V133 signing source remains immutable. This isolated next-phase branch begins
from that source, without the paired-Qwen experiment. Existing V133 APIs remain
unchanged. New ABI `triade_resident_route_v134` combines the previously separate
symbolic preview and demand classifier in one read-only lock scope and evaluation.

The five-slot output contains symbolic status, proof step count, demand,
actual model calls (always zero), and inference permit (always zero).
Unknown, conflict and budget exhaustion are symbolic outcomes, not automatic
fallback requests. A recognized ambiguous interpretation is only a candidate;
unsupported requests cannot enter this bounded interpretation route.
Any denied/invalid call leaves the output untouched.

Tests extend the existing isolated resident curriculum fixture: auth, wrong
root, empty/oversized/NUL input, wrong output capacity, reviewed knowledge,
unknown, ambiguity, unsupported, unchanged dashboard, close/reopen and retained
lesson. No Android adapter, no actual Qwen execution, no GPU, no chat routing,
no general learning or personal data. Host certification pending. Future model
admission must sample resources and obtain a real engine lease separately;
a prior route decision is not an authorization and can become stale.

## Android adapter
ResidentRust uses the same authenticated foreground request, resource checks, lock and deadline, now with a five-slot validated result. The previous three-slot JNI symbol remains available for compatibility; the new route requires both execution counters and permission to be zero. Monitor distinguishes a bounded ambiguity candidate from unsupported input without issuing inference or storing prompts. The existing Android test checks both notices and repeats the persistence and revoke checks. Integrated Android workflow pending. V133 remains immutable.
