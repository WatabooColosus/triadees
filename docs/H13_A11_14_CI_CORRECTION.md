# H13/A11.14 — CI correction

Run 47928020824 at 84fb2a8e: cognitive-regression succeeded
(job 147008517369), style failed (147008518043) before lint:
ruff: command not found, exit 127. No functional failure was reported.
The progress output reached 100%; the JUnit artifact was missing.
The repository conftest changes cwd to an isolated temporary directory.
Use an absolute RUNNER_TEMP report path, require the artifact, and
override default pytest addopts to make the explicit -q -ra report
visible. Same test selections, no test suppression. Install Ruff as the
existing Runtime Truth workflow does and invoke via python -m ruff.
No source changes, no certification claim until new CI completes.
Native run 47924985210 still in CPU benchmark at inspection.
