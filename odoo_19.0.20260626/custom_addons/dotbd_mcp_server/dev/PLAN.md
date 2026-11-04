# dotbd_mcp_server: build plan

Status: Phases 0 to 6 built and tested on Odoo 19, 2026-11-01. See TASKS.md for what is left.
Background: `~/Downloads/MCP MODULE ODOO/research/RESEARCH.md`.

## Decisions

| Topic | Decision | Status |
|---|---|---|
| Edition | Odoo Community, no Enterprise dependency | Confirmed |
| Licence | OPL-1, paid on the Apps Store | Confirmed |
| Versions | 19.0 first, then port to 20.0, then consider 18.0 | Confirmed |
| Product | One module: MCP server only, no in-Odoo AI chat | Assumed, not confirmed by the user |
| Endpoint | `/dotbd/mcp` | Built |
| Delete tool | Off for every model until an admin enables it. Once the approval queue ships, every delete also needs approval | Confirmed |
| Audit log | Argument names and record IDs by default. Optional admin setting also logs field values | Confirmed |
| Per-person access | AI Access on the user form: allowed, restricted by module or blocked, with blocked models, apps and keys. It only narrows access | Built |
| User levels | Admin, normal and light users get their own Odoo level, never more. Portal, public and OdooBot cannot connect | Confirmed, built |
| Price | Set before publishing, after checking the finished feature set | Open |

Paid-phase features (approvals, dashboards, exports) ship in later versions of this same module.

## Rules for the whole build

- Write all code fresh. Reference modules are for ideas only, and no code is copied from them.
- Each tool runs as the logged-in user. `sudo` is allowed only for token lookup, config and log writes, each with a comment saying why.
- Secure by default: server off, no users, no models, read-only.
- Check libraries and spec details against current upstream sources while building, not from memory.
- Each phase ends with passing tests before the next one starts.

## Module layout

```
dotbd_mcp_server/
  controllers/   mcp.py, oauth.py
  core/          protocol.py (versions, JSON-RPC), tool.py (@mcp_tool), schema.py, errors.py
  models/        mcp_server.py (tool registry), mcp_tools_*.py, mcp_model_access.py,
                 mcp_field_rule.py, mcp_custom_tool.py, mcp_log.py, mcp_rate_limit.py,
                 mcp_oauth_*.py, res_users.py, res_config_settings.py
  wizards/       setup, connection test, tool tester
  views/  security/  data/  static/  tests/  migrations/
```

## Phases

### Phase 0: Prepare
- Set up a clean Community 19 database and a test Community 20 database.
- Read the 2025-06-18, 2025-11-25 and 2026-07-28 spec pages directly, including `server/discover`, CIMD and required headers.
- Check how Community 19 and 20 handle bearer auth and API key scopes.
- Decide where the code lives and how it reaches the `dbsl_store` Apps Store repo.

Done when: a short notes file lists the exact API and spec details, with sources.

### Phase 1: Transport and protocol
- `POST /dotbd/mcp` with JSON-RPC validation, notifications (202) and clean errors.
- `GET` returns 405. `/dotbd/mcp/health` reveals no private data.
- Version negotiation for all three revisions, including `initialize` and `server/discover`.
- Origin allow-list, 10 MiB body cap, master on/off switch.

Done when: the official `mcp` Python client connects and lists an empty tool set on each revision it supports.

### Phase 2: API keys and access rules
- `mcp`-scope keys, "Generate MCP key" button, MCP User and MCP Admin groups.
- Correct 401 and 403 behaviour, with no keys accepted in URLs.
- Model allow-list with per-operation flags, field allow/deny rules, and the permanent block list.
- One central check that every tool must pass through.

Done when: tests prove a user cannot go beyond their Odoo rights or the MCP rules.

### Phase 3: Core tools
- Registry using `@mcp_tool`, so other modules can add tools.
- Discover, read, write, files and chatter tools, as listed in the feature list.
- Savepoint per call, smart default fields, sensitive-field filter, result and batch caps.
- Safe `call_method`: disabled by default, with named methods only.
- Resources and prompts.

Done when: every tool has allow and deny tests, including record rules and a second company.

### Phase 4: Audit and rate limiting
- Denied and failed calls survive a rollback. Built with a savepoint around each tool and the log row written after it in the request's transaction, not a separate cursor. The result is the same with fewer connections.
- Retention setting and cleanup cron.
- "Log field values" setting, off by default, admin only. It records the values sent in write calls, and old and new values for updates. Sensitive and denied fields are masked, and only MCP Admins can read these values.
- Rate limit shared across workers, using the database, with `Retry-After`.
- Throttle failed logins and log writes, so a flood can't overload the database.

Done when: the limit holds with several workers running, a failed write still leaves a log row, no values are stored with the setting off, and sensitive fields stay masked with it on.

### Phase 5: OAuth 2.1
- Discovery documents, consent page with read-only option, authorization code with PKCE.
- DCR and CIMD client registration, `iss` parameter, audience checks.
- Hashed tokens, refresh rotation, revocation, user and admin connection screens.

Done when: the full flow passes in automated tests, and a real Claude.ai connection works over public HTTPS.

### Phase 6: Admin experience
- Setup wizard with presets, connection test screen, copy-paste client setup.
- Custom tools from server actions, tool tester, simple dashboard.

Done when: a person who didn't build it can connect Claude using only the screens.

### Phase 7: Security review and real-client testing
- Code review plus a security pass: login bypass, access-rule bypass, injection through domains, method calls and attachments.
- Test with Claude web, Desktop and Code, ChatGPT, Cursor, VS Code, Gemini CLI and n8n, and record the results.
- Performance check on a large database, plus a check that crons and module updates behave.

Done when: no high-severity issue remains open and the client results are written down.

### Phase 8: Release 19.0
- App Store page, screenshots, user guide, and a privacy and security page.
- Translations ready, with Bangla optional.
- Set the price, then publish.

### Phase 9: Port to 20.0
- Convert access files to `ir.access`, and handle known Odoo 20 API changes.
- Run the full test suite on 20.0, and repeat a shorter client test.

### Phase 10: Paid features
Order: approval queue, per-key limits, exports, dashboards, then tool packs. Each ships as its own version bump with a migration script if needed.

From the approval-queue version onward, every delete requires approval, with no setting to skip it. The delete tool still stays off per model until an admin enables it. Each approval works once and only for the exact records requested.

## Feature comparison with the reference and competitor modules

Checked 2026-11-01 against `RESEARCH.md`. The two paid modules' code was not available, so their rows are store-page claims. Most reference view, JS and CSS files, and most of `aypatech`, were only skimmed.

Already in this module: Streamable HTTP, three protocol revisions, API keys, OAuth with DCR and CIMD, per-model and per-field rules, CRUD, aggregates, name search, record URLs, attachments, chatter, `search`/`fetch`, resources, prompts, custom tools, `company_id`, admin instructions, audit log, shared rate limit, setup wizard, connection test, tool tester.

| Not in this module | Seen in | Plan |
|---|---|---|
| Approval queue for risky writes | Cybrosys, `aypatech` | Paid, first |
| Per-key limits on models, fields and filters | KSRO | Paid, second |
| CSV and XLSX export | KSRO | Paid |
| Dashboards, usage screen | Kalvyai, RAG, KSRO | Paid. A simple one was planned in Phase 6 and not built |
| Per-user, per-model allow-list | Troo | Undecided. Odoo groups and per-key limits may cover it |
| CRM lead and campaign tools, website editing | RAG | Tool pack, later |
| Async jobs, portal pages | KSRO | Undecided |
| Module builder, AI developer mode | KSRO, RAG | Not recommended: it lets an AI install code, against this module's security pitch |
| In-Odoo AI chat, provider settings, schedules, MCP client | `aypatech` | Excluded by the "server only" decision, not confirmed by the user |
| Telegram, WhatsApp, Discord bots | Cybrosys | Not recommended: separate product |

## Main risks

| Risk | Response |
|---|---|
| A security bug in a module that exposes business data | Central checks, deny tests for every tool, Phase 7 review |
| Clients behave differently from the spec | Test real clients early (end of Phase 5), not only at the end |
| Spec changes again | Keep version logic in `core/protocol.py` |
| Community users without public HTTPS can't use Claude.ai | Connection test explains the problem, and local clients work with a key |
| Odoo adds MCP to Community later | Compete on security, admin experience and paid features, not basic tools |
