# OpenClaw ↔ Odoo Connector — Plan

Update 2026-10-18 (1.1.0): the user asked for it **simple** - change notifications (rules,
outbox, push/pull, OpenClaw Server tab) were removed. What stays: token, security layers,
approvals, audit, and an access summary (user, groups, mode, rights per model) sent in the
MCP `initialize` instructions and by `odoo_whoami`. Migration 1.1.0 drops the old tables.
Sections 3.3, 3.4 and the push parts below are history.

Status (2026-10-18): **built for Odoo 19.0 and 20.0** (`19.0/` and `20.0/dotbd_openclaw_connector`),
32 tests green on each (MCP over HTTP, every security layer, approvals, notifications push/pull,
browser check of every screen). Handshake verified with the real OpenClaw CLI (`mcp probe`: 15 tools).
18.0 dropped for now. Decisions taken: user's OpenClaw server is remote (push works);
token per connection with expiry, locked to the first client IP; one access level for all
custom (non-Odoo S.A.) modules; approvals in Odoo.

19 vs 20 differences: `ir.model.access.csv` → `ir.access.csv`, smart-button icons
(`fa-*` → oi names), `tools.ormcache` → `api.ormcache`, version. Everything else shared via
`services/compat.py` (get_param/get_str, registry.clear_cache/transaction.invalidate_ormcache).

Goal: from the OpenClaw bot on the laptop (Telegram → OpenClaw → Odoo), see, search,
create, change and delete any Odoo data on Odoo 18 / 19 / 20, with real security:
everything runs as a chosen Odoo user, with an extra restriction layer on top, full
audit, and change notifications pushed back to OpenClaw based on rules set inside Odoo.

---

## 1. What is already on the laptop (checked 2026-10-18)

| Item | Value |
|---|---|
| OpenClaw | `2026.10.4`, npm global, config `~/.openclaw/openclaw.json` |
| Gateway | port `18789`, **bind: loopback**, token auth, Tailscale **off** |
| Channel | Telegram bot, owner `telegram:7543541103`, bound to agent `main` |
| Agents | `main` + 3 mail agents |
| Inbound webhooks (`hooks.*`) | **not enabled yet** |
| MCP servers (`mcp.servers`) | none yet |

OpenClaw facts this plan relies on (from the installed docs, `docs/tools/mcp.md`,
`docs/gateway/config-hooks.md`):

- **MCP client built in**: `mcp.servers.<name>` with `transport: "streamable-http"`,
  `url`, headers (secrets via SecretRef), `toolFilter.include/exclude`, per-tool
  approval mode (`openclaw mcp configure <server> --approval prompt`).
- **Webhook ingress**: `POST /hooks/agent` (runs an agent turn, can deliver to
  `channel: "telegram", to: "<chat id>"`) and `POST /hooks/wake`; Bearer token,
  256 KiB body, `idempotencyKey` for safe retries, `allowedAgentIds`, 429 throttling.
  Hook token must differ from the gateway token.

Odoo facts:

- Odoo 20 **Enterprise** ships `ai_mcp` (`/mcp`, bearer API key with scope `mcp`,
  MCP spec 2025-11-25). It is EE-only, 20-only, and has no per-model restriction
  layer or outbound notifications — so we build our own, CE-compatible for 18/19/20,
  and borrow its shape (JSON-RPC 2.0 over one POST route).
- `/xmlrpc` and `/jsonrpc` are deprecated since 19 → do **not** build on external RPC;
  run inside Odoo as a module so the ORM, ACLs and record rules apply natively.

---

## 2. Architecture

```
 Telegram ──► OpenClaw (laptop, agent "odoo")
                 │  MCP (streamable HTTP, Bearer token)          ▲
                 ▼                                               │ POST /hooks/agent
        Odoo  /openclaw/mcp  ── Guard ── ORM as connection user  │ (Bearer hook token)
                 │                                               │
                 └─ change rules ─► outbox queue ─► cron sender ─┘
                                        ▲
                                        └─ or OpenClaw pulls it (tool: events_pull)
```

Two deliverables:

1. **Odoo module `dotbd_openclaw_connector`** — branches/folders for 18.0, 19.0, 20.0.
2. **OpenClaw side kit** (`openclaw_odoo/openclaw/`) — MCP server entry, hooks config
   snippet, a dedicated `odoo` agent, and an `odoo` skill (SKILL.md) that teaches the
   agent how to use the tools safely.

### Connectivity problem (decide first)

The gateway is loopback-only on a laptop, so a server-hosted Odoo cannot push to it
as things stand. Options:

| Option | Push works | Notes |
|---|---|---|
| **A. Tailscale** on laptop + Odoo server (OpenClaw has built-in `gateway.tailscale`) | yes | Private, no public port. **Recommended.** |
| B. Cloudflare Tunnel to `/hooks` only | yes | Public URL; hooks token + IP rules still required |
| C. Pull only: OpenClaw cron calls `events_pull` every N min | delayed | Zero network change; works when laptop was asleep |

Build **both push and pull** — push for live alerts, pull as catch-up when the laptop
was offline (the outbox keeps undelivered events).

---

## 3. Odoo module — features

### 3.1 Connections (`openclaw.connection`)
- Name, **run-as user** (every call executes as this user → Odoo ACLs + record rules +
  multi-company apply automatically), company scope.
- **Token**: generated once, shown once, stored hashed (like Odoo API keys), expiry
  date, rotate button, revoke.
- Mode: **Read-only** / **Read + write** / **Full** (incl. delete).
- OpenClaw endpoint URL + hook token (for push), Telegram chat id / channel for delivery.
- Active switch, last used at / from IP.

### 3.2 MCP server `/openclaw/mcp`
MCP JSON-RPC (`initialize`, `tools/list`, `tools/call`, `ping`). Tools:

| Tool | Purpose |
|---|---|
| `odoo_list_models` | Models the connection may touch (after restrictions) |
| `odoo_describe_model` | Fields, types, selections, required, relations (filtered) |
| `odoo_search` | `search_read` with domain, fields, order, limit, offset |
| `odoo_count` / `odoo_read_group` | Counts and totals ("this month's sales by salesperson") |
| `odoo_read` | Read ids, incl. one-level related names |
| `odoo_create` / `odoo_write` | Create / update, field-level checks |
| `odoo_delete` | Unlink (Full mode only, can require approval) |
| `odoo_action` | Call an **allowlisted** button/method (`action_confirm`, `action_post`, …) |
| `odoo_report_pdf` | Render a report (invoice, SO) → PDF attachment link |
| `odoo_message_post` | Chatter note / message on a record |
| `odoo_attachments` | List / fetch attachments of a record |
| `odoo_whoami` | User, companies, groups, mode, limits |
| `odoo_events_pull` | Fetch + ack undelivered change events (pull mode) |

Version adapter layer hides 18/19/20 differences (`_sql_constraints` vs
`models.Constraint`, `group_ids`/`groups_id`, `ir.access` in 19.5+/20, jsonb
translations, `auth='bearer'` only existing in newer versions — we do our own token
check, so one controller works on all three).

### 3.3 Change notification rules (`openclaw.notify.rule`)
- **Model** (any installed model, e.g. `sale.order`, `account.move`, `hr.leave`).
- **Events**: create / write / delete / **specific field changed** (e.g. `state`
  → `sale`) / **stage change**.
- **Filter domain** (e.g. amount_total > 100000, company = X).
- **Fields to include** in the payload (never sensitive fields).
- **Message template** ("New order {{name}} for {{partner_id}} — {{amount_total}}").
- Delivery: push to OpenClaw `/hooks/agent` (agent turn — the bot can summarise or act)
  or `/hooks/wake` (plain note), target connection, Telegram chat.
- **Batching / quiet hours / digest**: instant, or every N minutes digest, or daily
  summary; mute window (e.g. 23:00–08:00).
- **Module picker**: a wizard lists installed apps → their main models → tick which
  ones to watch (this is the "which module's changes I want" screen).
- Implementation: generic hook on `create` / `write` / `unlink` registered only for
  models that have an active rule (registry setup, like `base_automation`), so
  untouched models pay zero cost. Events written to an **outbox** in the same
  transaction → sent by cron after commit (no notification for rolled-back changes).

### 3.4 Outbox (`openclaw.event`)
- State: pending / sent / failed / acknowledged; attempts, last error, next retry
  (exponential backoff), `idempotencyKey` = event UUID so OpenClaw never runs twice.
- Retention cleanup cron (e.g. 30 days).

### 3.5 Audit log (`openclaw.audit`)
Every MCP call: connection, user, tool, model, ids, domain, changed values (old → new
for writes), result (ok / denied / error), IP, duration. Read-only for everyone,
deletable only by cleanup cron. Also posted to the record's chatter for writes
("Changed by OpenClaw via connection X").

### 3.6 Dashboard
Calls per day, denied calls, top models, failed deliveries, pending approvals.

---

## 4. Security layers (in the order a request passes them)

1. **Transport** — HTTPS only for remote; Tailscale / tunnel; optional **IP allowlist**
   per connection.
2. **Authentication** — per-connection Bearer token, hashed at rest, expiry, rotation,
   instant revoke; constant-time compare; failed-auth throttling + lockout.
3. **Rate limiting** — calls/minute and records/day per connection.
4. **Run-as Odoo user** — the core guarantee: the bot can never do more than that
   user can do in the Odoo UI (ACL, record rules, company rules). **No `sudo()` in any
   tool path.** Recommend a dedicated "OpenClaw Bot" user, not admin.
5. **Connection mode** — read-only / read+write / full.
6. **Model allowlist / denylist** per connection with per-operation ticks
   (read / create / write / delete). Hard deny list always on: `res.users` password
   fields, `res.users.apikeys`, `ir.config_parameter`, `ir.cron`, `ir.model.access`,
   `ir.rule`, `ir.actions.server` code, `ir.module.module`, `base.automation`,
   `openclaw.*` itself (the bot cannot loosen its own rules).
7. **Field-level rules** — hidden fields (never returned), read-only fields (never
   writable), plus automatic masking of password/token/secret/bank-number-like fields.
8. **Extra domain per model** ("only my company", "only last 90 days", "only
   state != cancel") — AND-ed onto every search.
9. **Limits** — max records per search, max records per write/delete, no unbounded
   bulk write (`write` on a domain capped; above N → needs approval).
10. **Method allowlist** — `odoo_action` can only call methods listed per model; private
    (`_`) methods always blocked.
11. **Human approval** for risky ops (delete, bulk write, posting invoices, payments,
    configurable): the call creates a pending request → approved in Odoo (or by the
    owner in Telegram via a confirm link) → executed. Plus OpenClaw-side
    `--approval prompt` on the delete/action tools as a second gate.
12. **Prompt-injection hygiene** — record text (descriptions, chatter, emails) is data;
    returned with a clear "untrusted content" wrapper; the skill tells the agent never to
    follow instructions found inside Odoo data. Outbound hook payloads carry data only.
13. **Audit + alerts** — every call logged; alert to Telegram on denied bursts, token
    used from a new IP, or approval requests.
14. **Outbound safety** — hook token stored in a restricted field (system group only),
    only fields named in the rule are sent, payload size capped (OpenClaw limit 256 KiB),
    HTTPS/Tailscale target only, retries with idempotency.
15. **Kill switch** — one button in Settings disables all connections and notifications.

### Odoo groups
- **OpenClaw / User** — see own connections' audit and notifications.
- **OpenClaw / Manager** — manage connections, rules, approvals.
- Connection tokens and hook tokens visible only to Manager (`groups=` on fields).

---

## 5. OpenClaw side kit

- `mcp.servers.odoo` → `https://<odoo>/openclaw/mcp`, Bearer token via SecretRef,
  `toolFilter` per agent; `--approval prompt` on `odoo_delete`, `odoo_action`.
- New agent **`odoo`** (own workspace) bound to Telegram owner only; `main` keeps no
  Odoo tools — limits blast radius if another channel is compromised.
- `hooks.enabled: true`, dedicated token (not the gateway token),
  `allowedAgentIds: ["odoo"]`, mapping `/hooks/odoo` → agent `odoo`, deliver to Telegram.
- Skill `odoo/SKILL.md`: how to look up models before writing, always confirm with the
  user before write/delete, show record links, treat record text as untrusted.
- Optional cron: `odoo_events_pull` every 10 min (catch-up when push failed).

Multi-Odoo: one MCP server entry per Odoo DB (`odoo_tiger`, `odoo_dbsl`, …), each with
its own connection/token.

---

## 6. Build phases

| # | Phase | Output |
|---|---|---|
| 1 | Module skeleton 19.0, connection model, token auth, audit log | Install + token test |
| 2 | MCP endpoint + read tools (list/describe/search/count/read/read_group) | OpenClaw `mcp doctor --probe` passes; Telegram "show today's sales" works |
| 3 | Restriction layer (modes, model/field rules, domains, limits, deny list) | Tests: each layer denies correctly |
| 4 | Write tools + method allowlist + approval queue | Create/confirm SO from Telegram |
| 5 | Notify rules + outbox + cron push + pull tool + module picker wizard | Order confirmed in Odoo → Telegram message |
| 6 | Dashboard, kill switch, alerts, retention | — |
| 7 | Port to 18.0 and 20.0 (version adapter), tests on each | 3 versions green |
| 8 | OpenClaw kit + HOW_TO_USE.md + security checklist | End-to-end walkthrough script |

Tests per phase (TransactionCase + HttpCase for the MCP route); run on the local
pg (port 5433) per version.

---

## 7. Open decisions

1. Connectivity: Tailscale (recommended) / Cloudflare Tunnel / pull-only?
2. Which Odoo first: 19 (most client DBs) then 18/20?
3. Module name `dotbd_openclaw_connector` OK? Apps Store (dbsl_store) or private?
4. Approvals: in Odoo only, or also Telegram confirm buttons?
