# H13/A11.1 — candidate convergence and certification gate

The original f7d6cbc9 branch finished Runtime Truth CI runs 47916768422
and 47916756907 with failures in full tests. All four Python matrix jobs
reported the cross-process import error; one 3.12 job additionally reported
test_real_process_crash_recovers_committed_effect_and_fences_old_owner:
worker never reached persisted checkpoint. That second failure remains
unresolved; do not attribute it to import isolation or hide it by retry.

The full suite at 47916768229 reported 3062 passed, 1 failed, 20 skipped.
The vector branch 92c569dc still has two test workflows in progress.
Its Ruff failure was corrected in a62811a8. The original branch is now
eligible for a fast-forward without cancelling its concluded runs.

The candidate chain adds one integration regression using a temporary
SQLite database and actual existing components: QualiaBus publication,
continuity across runs, hypothesis recall, KnowledgeGraph projection,
historical contrast, curiosity review, descriptive learning route and
prompt profile. The test explicitly composes candidate functions; it
does not establish automatic runtime routing, actual education,
independent inference or subjective experience. Conflict blocks stable
consolidation and no permission is issued. Foreign run is rejected.
No production database, model, worker, or APK is invoked.

Run focused checks: pytest -q tests/test_h13_*.py tests/test_architecture_contract.py
and retain all existing full CI gates. No native integration until
#218/#220 acceptance is met. The level8 worker failure needs separate
diagnosis with child-process state and lease/checkpoint evidence.
