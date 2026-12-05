# M06 governance and education evaluation policy

Original references: triade/core/contracts.py NEURON_STATUS_EFFECTS and
IDENTITY_CORE_FORBIDDEN_EFFECTS; triade/neurons/education_resolver.py;
triade/neurons/functional_evidence.py functional_comparison; and
triade/core/neuron_formation_pipeline.py. Preserve the status/effect matrix
with a 98-case parity gate. A request to promote is not promotion.
No API, authenticated registry or identity mutation implemented.

Evaluation requires five unique matched post runs, three distinct cases,
pre measurement strictly before lesson and post strictly after, finite
bounded fixed-point scores and case-balanced means. Unlike original
latest-pre selection, this initial API rejects duplicate pre cases and
duplicate run IDs. A negative case trend triggers a regression rollback
decision even if the aggregate improves; that is stricter than original
aggregate resolver and preserves the no-regression formation contract.
The +/-0.10 aggregate thresholds are retained. No actual rollback is
performed; the result is a recommendation only. No stable promotion.
No self-reported model score is used in tests. Unit fixtures test the
policy, not learning. Trusted assessment adapter, scoped persistent
education records, independent held-out cases and actual model teaching
are pending. V129/Bodega untouched. PV14 formatting corrections retained.
