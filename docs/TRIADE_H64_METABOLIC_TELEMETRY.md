# H6.4.28B.2 — bounded metabolic telemetry
Agencia Digital Wataboo. Optional Android battery and resource samples
from watchdog arming to receipt preparation, not exact native interval.
Thermal status (0–6, not Celsius), battery temperature (tenths Celsius),
minimum available system RAM, charge counter (uAh), remaining battery
energy counter (nWh), battery level and supply mode. Maximum sample
gap 5s; missing, increasing, plugged or invalid energy readings are
unavailable, not imputed. Energy delta is whole device, not attributable
to CPU/GPU. Zero is an observed unchanged counter, not proof of zero
consumption. Sampling is bounded; only optional summary reaches UI.
No new permission, no routing or promotion. No persistent telemetry
schema yet; summary lost after UI close; no physical or comparative
energy claim. Synthetic host tests and cumulative Android compilation
prepared. Android receipt test permits unavailable telemetry.
Next: persist exact raw provenance, matched power/cooling baseline,
then compare physical trials. V129 unchanged.
