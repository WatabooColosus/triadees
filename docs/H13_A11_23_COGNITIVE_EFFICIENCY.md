# H13/A11.23 — measured cognitive efficiency

Original native evidence: run 47924985210, artifact 16107927150.
ZIP bytes rechecked locally, SHA256:
9cbf3740a43184edba27a62a431abf8d835af84fef57b962f7ec5629f4655e00.
Read teaching-report.json and pair trial rows in their recorded order.

| Arm | n | Correct | Prompt tokens | Generated tokens | Duration s |
|---|---:|---:|---:|---:|---:|
| baseline | 16 | 4 | 584 | 64 | 83.113286332 |
| lesson | 16 | 8 | 1336 | 40 | 126.053871785 |
| irrelevant | 16 | 4 | 792 | 52 | 94.182623126 |

Total 303.349781243 s of recorded inference, not total wall-clock
laboratory runtime. Lesson duration +51.66%, input token count +128.77%.
Time per correct answer 20.7783 s baseline versus 15.7567 s lesson.
Total tokens per correct: 162 versus 172. These ratios are descriptive
and do not override the eight failed lesson uncertainty controls.
Decision remains REGRESSED; no competence, promotion, or weight update.
Emulator results are not measurements on a physical Xiaomi Pad 7.

Paired communication evaluator now requires prompt-token counts and
reports combined tokens and elapsed inference duration per correct
answer. Zero correct -> unknown ratio, never zero cost. RAM peak,
process CPU time and energy remain explicitly null/not_measured.
Two additional tests prepared; total 12 paired tests not yet executed.
No provider dispatch or new measurement claims. This is a stricter
experimental receipt schema; old synthetic fixture updated, no production
consumer changed.

Metabolism source review: ResourceUsageReceipt defaults CPU/RAM/duration
to zero, and BudgetTracker cycle check reads cumulative CPU/RAM but
compares only each estimated request against per-cycle limits. Failed
usage queries return zero. Global period query filters n.kind by the
metric name passed as kind. These deserve independent regression audit
before using them as admission authority. Do not map wall-clock latency
to CPU seconds, or sum RAM snapshots as peak RAM. Do not manufacture
energy from elapsed time. No changes to production budget tracker here.

Current native 47930186131 compile PASS, CPU benchmark active at
inspection. Full convergence active; do not interrupt. #218/#220 open.
