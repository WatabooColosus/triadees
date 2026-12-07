# V133 frontend acceptance fixture
Uses the pinned Observatory UI shell, actual profile JSX and CSS from source.
Runs three viewport sizes in Chromium. Synthetic authenticated bridge only:
no Google login, Android hardware, real model execution, personal data or
backend persistence. Tests nine routes, button dispatches, stopped supervisor
clearing observed states, horizontal overflow and JS errors. Screenshots
are fixture evidence, not physical Android certification. Branch is separate
from Android CI to avoid canceling compilation. Initial state NOT_RUN.

## Fix 01
First run reached dependency setup after passing node policy checks and building the UI bundle. Playwright 1.51.1 rejected Ubuntu 26.04, the newly selected ubuntu-latest image. Pin browser fixture to Ubuntu 24.04. General Python gates also rejected four lint issues (import order and regex flag aliases) in the fixture extractor. Corrected without relaxing any checks. No browser interaction had yet executed; all visual acceptance still pending.
