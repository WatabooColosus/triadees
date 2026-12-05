# Segment queue laboratory

One verified UTF-8 span per call; account ownership, explicit permit, source hash,
resource checks, durable SQLite progress and idempotent completion. No production
chat wiring, no retrieval, no resident scheduling, no generated answers.

The separate experimental table has an 8192-row quota per account. Source changes
block progress rather than silently mixing versions. Excluded sources are denied.
A lab-only clear operation removes its rows; production privacy/deletion integration
is required before connecting it to real conversations.

Tests use synthetic profiles and a fixture transport, not native model execution.
