# Semantic acceptance incident
Run 47580654218 failed CPU_BASELINE_NOT_VALIDATED. CPU and both
conservative Vulkan profiles returned hex 43c3a16c69646f2e = Cálido.
The previous scorer expected caliente only. Both are valid antonyms
of frío. Add explicit synonym after original ASCII case/space/period
normalization; no fuzzy match or arbitrary accepted strings.
CPU and both conservative GPU profiles had 9/9 correct on remaining
cases and identical Cálido. on three Spanish repetitions each.
The old strict run remains FAIL; repeat all four cases and both CPU
controls, offload evidence and exploratory ablations. No promotion
based on retrospective scoring. Host software Vulkan only.
H2D.2 Android integration remains a separate pending gate.
