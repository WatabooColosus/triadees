# H13/A10.6 — PV-14 temporal stability

Repository audit: ViceVirtueState stores 14 independent values, not seven
complements. PV-7 SignalPacket and RelationalModulationStore use the seven
virtue values; the latter has session-specific baseline and bounded deltas.
The runtime names for negative poles are orgullo, avaricia, desprecio,
impaciencia, exceso, indiferencia, pereza. These are not identical to
all historical seven-sin labels; this patch preserves existing names and
does not claim equivalence to the original historical document.

Defect: the existing linear temporal decay clamps only to [0,1].
For a value 0.8 and accumulated amount 0.6 it returns 0.2, crossing the
declared equilibrium. Likewise 0.2 becomes 0.8. This makes long rest
increase deviation. The candidate caps each movement at the distance
to 0.5: x_next = x + sign(0.5 - x) * min(abs(0.5 - x), rate * minutes).
It preserves independent rates and existing 0.5 target, validates all
values before mutation, and rejects negative/nonfinite time or rates.

Unresolved: Hypothalamus.vice_virtue initializes from the seven-value mood
baseline, defaults the remaining dimensions and caches the object.
Qualia modulation currently copies PV-7 unchanged. The runtime does not
yet demonstrate durable 14-dimensional learning; audit its state lifecycle,
session isolation, relational event concurrency, provenance and verified
feedback before wiring. Never treat an unverified curiosity report as
authority to update vectors or prompts. No changes to Crystal or its formula.

Focused tests are included. The separate candidate branch retains the
previous detached commits and must pass CI before merging. No stable
memory or native Android integration is authorized by this patch.
