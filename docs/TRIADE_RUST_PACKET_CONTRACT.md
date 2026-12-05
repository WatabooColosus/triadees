# Internal packet v1 — M05 bridge toward M06/M08/M09

Reference contracts: triade/core/contracts.py SignalPacket and NeuronContributionPacket;
triade/qualia/contracts.py NeuronExperience, QualiaSignal and CentralKnowledgePacket;
triade/neurons/competency_store.py; docs/ANDROID_ONTOLOGY_CONTRACT.md.
This is a bounded projection, not schema parity or a replacement for the originals.

Envelope v1 carries packet ID, run ID, scope, producer, creation time,
evidence references and an enumerated payload. Signal (tone and advisory intent),
Observation, Experience, KnowledgeHypothesis (subject/predicate/object), and
CompetencyProposal are separate payloads. All knowledge payloads require
references, but their truth is not asserted by validation. There is deliberately
no VerifiedFact variant, promotion or execution authorization. Binding
provided by the caller enforces scope/run/producer/receiver consistency;
it is not authentication. No serialization, signature, replay protection,
evidence digest verification, timestamp trust, revocation or durable storage.
IDs and payload sizes are bounded. Only signals can produce Central style
context. Intent is currently Unknown in the real two-call fixture; no
intent classification is claimed. Native integration test sends the first
actual model output via the typed signal and checks the handoff marker.
Original safety, competence evaluation and Qualia logic remain to migrate.
V129 and Bodega are unchanged.
