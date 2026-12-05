# M09.H5A — System software tools
Eight standard Android intent capabilities: Settings, document picker,
calculator, alarm display, calendar, contacts, camera launcher, browser.
Manifest queries scoped to these intents (not QUERY_ALL_PACKAGES).
Presence of a matching activity is not proof that a vendor system app,
rather than a compatible third-party handler, will open. No package names,
personal content or installed app list archived. Qualia read-only mask
and Central launch admission, resident-only, explicit UI tap, same local
session and foreground focus rechecked before launch. No arbitrary
intent extras, arbitrary packages, URI injection, calls, messages,
calendar editing, camera capture, notification listener, accessibility
service, screen capture, root or blanket permission grants. Picker result
discarded. Opening a tool is not completion of a mission. Other app
actions require dedicated contracts and per-action consent, provenance
and evidence. H2 GPU/H3 NPU remain planned. Tests for invalid mask,
denied/no consent, unavailable, out-of-range, actual inventory and
settings opening/return in emulator. Pending CI. V129 unchanged.
