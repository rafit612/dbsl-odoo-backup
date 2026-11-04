# Changelog

## 20.0.1.1.0 (unreleased)

Port to Odoo 20. MCP User counts as a light group, so giving it to a light user keeps them light.

## 19.0.1.1.0 (unreleased)

AI Access on the user form: allowed, restricted by module or blocked for each person, an access level per module including future ones, and blocked Odoo models, AI apps and API keys. These only ever narrow access.

Users now get exactly their Odoo rights: fields limited by groups are refused in every path, filters that would skip record rules are refused, `call_method` follows Odoo's `@api.private`, and OdooBot cannot connect.

## 19.0.1.0.0 (unreleased)

First version: MCP endpoint, API keys, OAuth 2.1, access rules per model and field, 21 tools, resources, prompts, custom tools, audit log, shared rate limit, setup wizard, connection test and tool tester.

Security review before release: one2many writes respect the child model's rules, tools are closed to Odoo's external API, resource reads are logged, messages that notify followers are off by default, and more. See `SECURITY.md`.
