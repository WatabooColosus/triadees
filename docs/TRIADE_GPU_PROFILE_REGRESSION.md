# H2B profile regression and ablation
Prior run 47580049693: PASS fixed color only. CPU median 389 ms;
safe-all 25 layers median 1650 ms, safe-12 median 1106 ms; both
three correct responses. Default, no-FA-only, and safe-4 failed.
All software lavapipe, not physical GPU. No automatic selection.
Extend benchmark with fixed arithmetic, classification and Spanish
cases; 3 separate process runs per case for both CPU controls and
the two candidates. Keep strict expected answers and actual positive
offload evidence. A failing CPU baseline invalidates certification,
not an excuse to weaken correctness. Seven exploratory combinations
of the three conservative flags on one color case, not general
certification. Record every result, output bytes and timings.
No runtime engine/driver changes. AdrenoTools crossbuild PASS
47580361922, no runtime driver loaded. Cumulative optimization
47579740157 remains in certification. V129 untouched.
