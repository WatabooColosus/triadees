# PV61.0 — Native temporal follow-up routing (V149 laboratory)

V148 physical operator feedback: resident mode normal and Hypothalamus stable. Photograph shows the weather question followed by "Y la hora y fecha?" answered with stale weather-related model content. The existing Android deviceClock bridge already provides local calendar data, but the follow-up did not match the existing router.

Reuse the existing clock bridge, local policy response, Safety path and provenance. Add narrowly scoped whole-utterance Spanish clock follow-ups; do not route arbitrary technical questions mentioning time. Native clock exceptions return an explicit unavailable answer instead of guessing or falling through to generation. Host regression reproduces weather then clock, validates fresh clock provenance, zero native generation and unavailability, and protects a technical non-clock query. No new Android permission, model or network dependency.

Physical screenshot observations are operator evidence, not a new independent certification. V148 remains published and unchanged; V149 is not yet built.
