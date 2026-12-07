# V133 frontend acceptance fixture
Uses the pinned Observatory UI shell, actual profile JSX and CSS from source.
Runs three viewport sizes in Chromium. Synthetic authenticated bridge only:
no Google login, Android hardware, real model execution, personal data or
backend persistence. Tests nine routes, button dispatches, stopped supervisor
clearing observed states, horizontal overflow and JS errors. Screenshots
are fixture evidence, not physical Android certification. Branch is separate
from Android CI to avoid canceling compilation. Initial state NOT_RUN.
