# M08.6 Semantic ontology adapter
Dynamic vocabulary is obtained from current scoped graph labels; accent and
case normalization and token-span matching support multiword labels. Overlap
or homonym collision is ambiguous. Explicit relation phrases support a narrow
Spanish yes/no grammar; no fixed question catalog. Bare copula, compound,
negative and unsupported input abstain for a future hybrid interpreter.
Graph answers retain proof, unknown, conflict and budget distinctions.
"Resolved" means a structured parse, not necessarily a supported proposition.
No general semantic classifier, embeddings, synonym learning, pronoun resolution,
domain selection, arbitrary natural-language answering or Blood dispatch yet.
No authenticated scope or adversarial semantic guarantee. Limits: 2048 bytes,
64 tokens, 128 label occurrences and 12 tokens per label. The SQLite adapter
replays its existing journal before interpretation; storage integration not
executed by this core workflow. Synthetic tests cover varied relation phrases,
dynamic vocabulary, ambiguous/fallback cases and zero model calls.
V129 and production Bodega unchanged.
