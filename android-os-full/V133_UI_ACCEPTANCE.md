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

## Fix 02 and consolidation gate
Visual fixture on Ubuntu 24.04 passed all three resolutions. Both Python gates still rejected one extra blank line following the import block; remove it. Enable the existing full Android workflow on this final UI acceptance branch, with branch-specific concurrency, so the identical source revision must pass visual, Android and general CI before signing is considered. Paired model reuse remains a separate experiment and is not included in this candidate. No change to runtime application code in this correction.
