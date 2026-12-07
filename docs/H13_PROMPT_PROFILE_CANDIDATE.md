# H13/A10.8 — candidate input/output prompt profile

Hypothalamus already analyzes the request with rules or a local model.
Central._build_prompt preserves recent conversation, verified knowledge,
and the current user request. Central.system_prompt protects policy.
Do not replace those paths or pass retrieved data as system instructions.

The new pure helper returns fixed enumerated hints for epistemic care,
curiosity, patience and diligence, or defers for risk and load. It neither
edits prompt text nor invokes any model. Thresholds are experimental;
only a subset of PV-14 is represented. A future governed adapter must
bind inputs to same-run measured state and compare response outcomes on
held-out tasks before any activation, without changing policy or identity.
No automatic evolution, no runtime wiring, no stable memory updates.

Focused local test: 8 passed against isolated module/tests, not full
package imports or Android. CI formatting repair for the previous
persistence test is included. This commit is prepared without moving
the active branch, so ongoing tests are not cancelled.
