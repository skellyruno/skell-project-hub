# Commerce R1 — private operator report intake

This optional CLI consumes a local aggregate report from SkellCore's commerce health tool.
It does not connect to a production database, Store, Stripe, Hub, customer accounts, or signing service.
Run from the Project Hub checkout:

`python -m desktop.commerce_review /private/report.json`

Exact schema and count validation, duplicate-key rejection, 8 KiB size limit,
15-minute freshness indicator, and consistency checks. No report can grant release
authorization. An unsigned report is a local observation, not proof of source identity.
Keep reports and their aggregate business metrics private, out of Git and CI artifacts.
A separate authenticated operator service, independent provider reconciliation,
actual production audit and GUI integration are still required.
