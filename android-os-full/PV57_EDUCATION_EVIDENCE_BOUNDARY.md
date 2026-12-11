# PV57.0 — Education evidence CPU boundary

The offline curriculum and transfer reviewers now enforce exact integer CPU resource fields and reject contradictory optional backend or offload declarations. The fixed educational profile remains two CPU threads, zero GPU layers and 1024 context. Preserve explicit backend claims at the native capture boundary instead of dropping them. Legacy receipts without optional declarations remain accepted as before; absence is not independent hardware attestation.

The existing education pipeline fixture now checks rejection of malformed and accelerator receipts in both curriculum and transfer review; an additional capture test ensures the optional fields survive. The cumulative workflow invokes the existing educational suites with generated mobile dependencies and experimental source modules. No candidate is promoted; no actual model weights change, no new neuron runtime or APK is produced. General CI must also finish before release convergence.
