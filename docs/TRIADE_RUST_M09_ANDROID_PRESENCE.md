# M09.7D — Android presence
A small 48dp user-enabled WindowManager TYPE_APPLICATION_OVERLAY marker.
Gray = stale/unavailable snapshot, green = fresh running, amber = other
fresh state. No screen capture, accessibility service, key interception,
full-screen overlay, automatic boot start, persistent permission override
or hidden service. Tap opens dashboard, long press hides. Notification
also opens dashboard. Explicit start and opt-in required each service
session; Android permission granted separately through system settings.
Minimize moves Activity task to background without stopping service.
Hide keeps pulse; stop removes overlay; revocation checked periodically.
Android can hide overlays or kill the process; never claim unkillable
or unrestricted OS control. Instrumentation uses its test-only UI
automation to observe the overlay, capture evidence, click and verify
foreground return, hide and stop. Cumulative navigation gate retained.
No production release, V129 unchanged. Parent navigation certification
still pending at branch creation; both gates must pass.
