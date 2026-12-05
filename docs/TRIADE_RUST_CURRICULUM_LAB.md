# M06 curriculum provenance policy laboratory

Source references: triade/neurons/curriculum.py and
triade/neurons/education_cycle.py. Preserve known domain vocabularies and
candidate truth status. The new bounded Rust adapter checks content identity
with a catalog SHA-256 before selection; requires exact domain match and
lexical relevance; selects at most five distinct origin groups and unique
content digests; requires at least two groups. This differs from original
host-specific lexical thresholds and fallback ranking; it is an explicit
conservative policy, not differential parity. The learning vocabulary is
a new laboratory addition. The original education cycle remains reference.

The caller is responsible for obtaining and validating catalog metadata,
origin ownership and actual source independence. The code does not fetch
URLs, infer trust from hosts, verify signatures, prove truth, or promote
knowledge. It returns references only, not arbitrary source instructions.
No network, autonomous research, lesson generation, persisted registry or
production integration. All new unit tests use synthetic fixtures. Core
formatting correction from prior Qualia failure is included. No V129 or
Bodega change.
