# Odoo skill sources

30 Odoo skills installed here from four GitHub repos, plus the project's own `face-attendance`.

| Folder | Source repo | Path in that repo |
|---|---|---|
| `odoo-workflows/` | https://github.com/mart337i/odoo-skills | `skills/odoo/` (renamed to avoid clashing with itobetter's `odoo-overview`) |
| `odoo-17.0/` | https://github.com/mart337i/odoo-skills | `skills/odoo-17.0/` |
| `odoo-18.0/` | https://github.com/mart337i/odoo-skills | `skills/odoo-18.0/` |
| `odoo-19.0/` | https://github.com/mart337i/odoo-skills | `skills/odoo-19.0/` |
| `odoo-migration/` | https://github.com/mart337i/odoo-skills | `skills/odoo-migration/` — OCA cross-version module porting |
| `odoo-owl/` | https://github.com/mart337i/odoo-skills | `skills/odoo-owl/` — the OWL frontend framework |
| `odoo-test-writer/` | https://github.com/mart337i/odoo-skills | `skills/odoo-test-writer/` |
| `odoo-code-review/` | https://github.com/mart337i/odoo-skills | `skills/odoo-code-review/` |
| `odoo-code-tracer/` | https://github.com/mart337i/odoo-skills | `skills/odoo-code-tracer/` |
| `odoo-overview/` | https://github.com/itobetter/odoo-skills | `skills/odoo/` (renamed to avoid clashing with mart337i's `odoo-workflows`) |
| `odoo_architecture/`, `odoo_best_practices/`, `odoo_constraints/`, `odoo_controllers/`, `odoo_fields/`, `odoo_inheritance/`, `odoo_model_relations/`, `odoo_module_interaction/`, `odoo_new_application/`, `odoo_orm_api/`, `odoo_qweb_kanban/`, `odoo_security_introduction/`, `odoo_testing_core/`, `odoo_ui_improvements/`, `odoo_ui_navigation/`, `odoo_views_basic/`, `odoo_actions_buttons/` | https://github.com/itobetter/odoo-skills | `skills/<same name>/` — a full granular curriculum, one topic per skill |
| `odoo-module-builder/` | https://github.com/yzzztech/odoo-skills | `odoo-module-builder/` — Odoo 17 scaffolding |
| `odoo-integrations/` | https://github.com/yzzztech/odoo-skills | `odoo-integrations/` — controllers, webhooks, external APIs |
| `odoo-development-universal/` | https://github.com/fhidalgodev/odoo-development-skill | `SKILL.md` (repo root — versions 14 through 19, OCA conventions) |

**Not installed:**
- `sickn33/agentic-awesome-skills` — a large general AI-tooling catalog (21k+ files), nothing Odoo-specific in it.
- `odoo/tutorials` (the official Odoo tutorials repo) — exercise code, not in Claude skill format (no `SKILL.md`). Worth keeping as reference material if you want the actual tutorial exercises, but nothing to install as a skill.

Given the overlap between these (several cover ORM/security/views from different angles at different depths), if a lot of these end up unused in practice, the version-specific ones (`odoo-17.0`/`odoo-18.0`/`odoo-19.0`) and `odoo-migration` are the ones worth keeping first — they're the most specific and highest-signal of the set.
