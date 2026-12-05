# M04/M05 integrated native cognition laboratory

Prior Blood run 47555980768 passed real generation on host and Android
emulator. Router source 3a944c8 has a host formatting failure corrected here.
This branch composes the independently verified model store and MultiRouter
with real llama.cpp generation. Actual GGUF bytes are imported and rehashed
inside Rust before the provider call. Two sequential role-specific requests
exercise Hypothalamus and Central. Outputs and exact-match counts are recorded
as observations, not a competence or conversational quality certification.
No output from the first role is used as evidence or passed to the second:
this is role dispatch integration, not a complete cognitive cycle.
Authorization, resource readings and backend readiness remain fixture inputs.
No production session, ontology, persistent learning, network download,
model residency, embeddings, GPU/NPU or APK integration. The test accepts
all observed match counts while requiring two genuine successful calls.
V129 remains untouched.
