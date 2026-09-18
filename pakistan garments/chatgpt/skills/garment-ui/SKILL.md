---
name: garment-ui
description: Improve dashboards, views and PDF reports in this project's dotbd_garment_planning module while preserving its garment production workflows.
---

# Garment UI development

Read [the plan](../../../CHATGPT_PLAN.md), [UI specification](../../../CHATGPT_UI_PLANNING.md)
and [checklist](../../../CHATGPT_TODO.md) for active scope.
Use client_delivery/Demonstration_Live_Build.md to understand the factory workflow.

Target the project's Odoo 19 Enterprise source, not unrelated custom addons. Keep work
inside dotbd_garment_planning. Use OWL client actions and bundled assets. Retain existing
external IDs and workflows; never change approval or stock posting semantics for styling.

Read model fields before defining metrics. Garment plan qty_produced and qty_delivered
are computed, not stored: do not use SQL aggregation or native graph measures on them.
Do not add kg to pieces or sum multiple currencies. Distinguish a present-state order
cohort from dated production events. Stock quants are current balances, not history.
Use ORM rights and company rules, never sudo for dashboard convenience. Protect money
at the server, not merely by hiding HTML. Mark unavailable sources separately from zero.

Validate on an isolated database using tools/run.sh and tools/shell.sh. Include meaningful
checks of filtered totals, currency separation, restricted access and rendered OWL/PDF.
Update the project checklist with actual evidence; never mark unrun checks as passed.
