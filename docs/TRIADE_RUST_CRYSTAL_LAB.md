# M05 Cristal baseline numeric port

Original source: triade/core/crystal.py v2 1.8F. Ports its baseline PV7,
intensity, stability, ethics, depth, creativity, relation, Q_cristal,
s_rel and phi_memory calculations. Differential gate compares 768 finite
bounded fixtures against the original Python implementation (Python remains
a test oracle only). Rust rejects nonfinite input and invalid confidence;
this is intentional stricter validation. No temporal history, Qualia adapter,
full ethics vector or original decision-note schema yet.

A new lab-only conservative policy adapter uses independent risk and memory
confidence: high/critical blocks ordinary generation, absent/low-confidence
memory caps token request at 32. This is a new policy, not original numeric
parity, and not a substitute for Safety. Real two-call integration applies
the cap to Central and adds a no-verified-memory instruction. Risk and
resource values remain fixtures, so no production decision is certified.
V129 remains untouched. Packet formatting failure corrected; strict fmt,
clippy and existing parity gates retained.
