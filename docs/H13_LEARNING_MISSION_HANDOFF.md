# H13 — candidate learning mission handoff

Uses the existing QualiaState and NeuronExperience contracts to describe a
Central-led learning route. An explicit proposed learning need and references
are required; curiosity alone cannot invent a mission. Reuse is preferred
when a caller identifies an existing capability, not automatically certified.
Risk and saturation trigger review or deferral. The thresholds (risk 0.75,
saturation 0.8) and payload budgets are experimental choices, not measured
metabolic limits. Actual metabolism, permissions, authorization and capability
selection must be independently checked before execution.

Reuses the v1.1 architecture contract. Existing MissionPlanner,
NeuronMissionStore, NeuronCreator, NeuronTrainer and NeuronEducationCycle
remain the intended execution infrastructure. The adapter does not enqueue
work, mutate a database, call a model, certify evidence, or update Crystal.
No runtime wiring or native integration until #218/#220 are certified.

Tests: python -m pytest -q tests/test_h13_learning_mission.py
