# H13/A09.3 · isolated ontology context candidate

Implements a read-only projection of the existing kg_nodes, kg_edges and
kg_contradictions tables, with explicit node IDs and domain, a 16-node and
64-edge budget, bounded text, stable ordering and SQLite read-only mode.
It returns candidate context keyed to an existing Qualia packet, reports
contradictions without foreign content, and marks provenance as declared
rather than verified. No changes to packet, graph, formula, stable Bodega
or identity; no inference or native runtime integration.

This is not an authorization boundary. The caller must establish permission
to access the selected database and domain; do not expose it via API until
authorization and cross-profile isolation are independently tested. Raw
contradiction edges conservatively block consolidation even if a resolution
exists. No automatic knowledge promotion is implemented.

Synthetic tests are included; certification requires actual CI results and
#218/#220 closure. No APK release or merge authorized by this candidate.
