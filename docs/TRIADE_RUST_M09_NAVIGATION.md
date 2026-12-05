# M09.7C — Full OS navigation
Base bc0a62eeb416d6efb889f55f54f695667093186f certified PASS in runs
47573304115 and 47573304098. Isolated RSS 165116 KiB, available 4254872 KiB.
Separate native sections Inicio, Central, Hipotálamo, Misiones, Recursos.
Persistent supervisor header and one resident service; navigation does not
reopen Central. Restore selected section on Activity recreation; Back goes
to Inicio before exiting. Add explicit bounded Runner diagnostic control
through private service, show success only from verified mission ID; report
failure code, suppress duplicate pending requests, no automatic retry.
Cumulative Android test exercises pages, pulse continuity, symbolic query,
second verified diagnostic and clean stop. Screenshot retained.
No production APK, no overlay, no general Runner or user authentication.
V129 unchanged; Bodega UI deferred. Certification pending.
