# H13 · Ontology integration preflight

The approved architecture makes the existing knowledge graph a resource of
Qualia, not an additional core. Inspection of `triade/os/knowledge_graph.py`
at 77a3353 confirms SQLite-backed facts, concepts, entities, claims,
hypotheses, edges (supports, contradicts, refines, depends_on, originates_from,
related_to), search, traversal and contradiction resolution. Existing tests
are in `tests/test_triade_os_knowledge_graph.py`; they are not evidence that
Qualia currently consumes the graph.

Proposed next step: a bounded, read-only graph projection into Qualia's
experience context; explicit authorized domain and node IDs, provenance,
contradictions and evidence level; no automatic truth promotion, no
mutation, no model call, no formula changes. Reject missing/foreign nodes
and edges without provenance for use as evidence; distinguish candidate
relations from verified facts. Verify same-run and identity authorization
before runtime integration. Use synthetic SQLite tests, compare before/after
retrieval across independent processes, and bound edge counts and memory.

Blocked from native integration until #218 and #220 are certified. This is
a design preflight, not implementation or a runtime result.
