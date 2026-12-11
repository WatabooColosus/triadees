# PV58.0 — Experiential ontology provenance

The Rust experiential ontology now rejects contradictory history inputs before comparing past and current graph answers. Every query episode must match its lived-query reference, historical outcome, ordered subject/object topics and absence of a mission; extra unmatched query episodes are rejected. The existing HypothalamicRuntime adapter already emits exactly this representation. Non-query associations and current graph reasoning are unchanged.

Regression exercises valid provenance, substituted historical result, substituted topic, and extra unmatched query episode. Existing cumulative Rust and mobile fixture CI remains the acceptance gate. This is structural consistency, not authentication of evidence or proof of external truth. It does not promote knowledge, modify model weights, or publish an APK.

Also fixes the precise Ruff format difference reported by Runtime Truth for PV57.0, without weakening checks.
