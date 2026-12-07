# H13/A11.20 — Central communication shadow

Read source Central._build_prompt, system_prompt and Verifier.verify:
the existing Verifier scores operational signals, not factual correctness.
Do not use its heuristic score as proof of improved model responses.
This experimental module uses the original Central prompt builder, keeps
the user prompt byte-identical across baseline/candidate and preserves
the original system prefix. Fixed hint mapping only, no raw ontology
injection. Same-run checks and explicit candidate flags; Safety and
resource deferrals take precedence, declared structured output keeps the
baseline. verify_shadow compares a captured draft to a rebuilt draft;
it is structural only, not authenticated provenance. Six tests prepared
including original builder, scope, safety/resource, hint and tamper checks.
No model calls, no automatic runtime connection, no production changes.
Exact literal format could still be affected by model behavior even with
unchanged prompt: paired real inference required before activation.
The caller must authenticate profile and rebuild expected independently.
Native 47930186131 still compiling at inspection. Prior 104 focused PASS,
8 uncertainty evaluator PASS, new ten profile tests and six shadow tests
not yet certified. #218/#220 remain open.
