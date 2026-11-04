# Enterprise plan

Status: plan only, nothing built. Facts below come from reading Odoo's own code (19.0+e 2026-06-26 and 20.0+e 2026-09-20) unless marked otherwise.

## What Enterprise already has

- **Odoo 19 Enterprise has no MCP server.** There is no `ai_mcp` module in that tree.
- **Odoo 20 Enterprise has `ai_mcp`** (OEEL-1, `auto_install`, depends on `ai`).
- **`ai` needs the PostgreSQL `pgvector` extension.** Without it, install stops with an error. We hit this on 19. The 20 code has the same check.

| | Odoo `ai_mcp` (20 EE) | Our module |
|---|---|---|
| Endpoint | `/mcp` | `/dotbd/mcp` |
| Odoo versions | 20 Enterprise only | 19 Community and Enterprise now; 20 planned |
| Needs `ai` and pgvector | Yes | No |
| What the AI can use | Only server actions flagged "Available in MCP" | Generic tools on allowed models, plus custom tools |
| Per-model rules | No | Yes |
| Per-field rules | No | Yes |
| Resources and prompts | No | Yes |
| `server/discover` (2026-07-28) | No: returns method not found | Yes |
| Audit log | Server log file only | Searchable table, optional field values |
| Rate limit | None found in the code read | Yes, shared across workers |
| Tool execution | `sudo` after an access check | As the calling user |
| OAuth token | An API key with a chosen duration, no refresh | 1 hour token, rotating refresh |
| Read-only consent | Not on the consent parameters read | Yes, the default |
| Client registration | CIMD allow-list (ChatGPT, Claude, Grok); DCR off by default | CIMD open to public https; DCR on by default, can be switched off |

Odoo's approach has real strengths: it is built in, a curated list of actions is a small attack surface, and its CIMD allow-list is stricter than ours.

## What we can offer

### 1. Same module, sold to Enterprise too (no new code on 19)
All 132 tests pass on 19 Enterprise without `ai`. On 19 Enterprise this is the only MCP route short of waiting for 20. Update the store page to say so.

### 2. `dotbd_mcp_server_enterprise`: governance for Odoo's own `/mcp` (Odoo 20)
For customers who want to keep Odoo's endpoint. It inherits `ai.mcp.request.dispatcher` and adds, without copying Odoo code:
- Our audit log on every `/mcp` call
- Our rate limit
- Resources, prompts and `server/discover` on `/mcp`
- `use_in_mcp` server actions also listed on `/dotbd/mcp`, so one client sees everything

### 3. Enterprise tool packs (one add-on per app)
Curated verbs for modules only Enterprise has. Candidates, all present in the 20 tree:

| App | Example tools |
|---|---|
| `account_reports` | Profit and loss, balance sheet, aged receivables |
| `approvals` | List pending, approve, refuse (always through approval queue) |
| `documents` | Search, read, file a document |
| `helpdesk` | Open tickets, overdue by team, add a note |
| `planning` | Who works when, open shifts |
| `knowledge` | Search and read articles |
| `sign` | Status of sent documents, send a reminder |

Each needs its methods checked against the source before building. None has been checked yet.

### 4. Ideas to adopt in the Community module too
- A CIMD allow-list option, seeded with Odoo's three URLs, and possibly DCR off by default. Decide after testing with real clients, since some may rely on DCR.
- A per-connection expiry choice on the consent screen.

### 5. To investigate before committing
- `ai_agentic` and `ai_server_actions`: could our tools appear inside Odoo's own AI agents?
- Whether our module and `ai_mcp` both install cleanly on 20 Enterprise. Both touch `res.users.apikeys.description.make_key`, and `ai_mcp` adds its own `scope` choice. This has to be tested during the 20.0 port, and it needs a PostgreSQL with pgvector.

## Order

1. Finish Community 19 and release.
2. Port to 20.0 and test side by side with `ai_mcp` (needs pgvector).
3. Build `dotbd_mcp_server_enterprise` (item 2).
4. Build the `account_reports` and `approvals` packs first, because finance questions are the likeliest reason to pay. This is a judgement call, not measured demand.

## Business risks

- Odoo can add per-model rules or an audit log to `ai_mcp` at any time. Governance features can lose value quickly, so tool packs are the safer long-term bet.
- Enterprise add-ons depend on OEEL-1 modules. We must copy no code from them, and customers need their own Enterprise licence. Check Apps Store rules for Enterprise-dependent modules before listing. `dotbd_voip_enterprise` is an internal precedent to compare.
- Odoo Online cannot install custom modules, so this only reaches on-premise and Odoo.sh customers.
