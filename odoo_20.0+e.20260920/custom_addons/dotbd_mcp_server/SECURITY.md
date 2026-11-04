# Security

## Access layers

A request must pass every layer. Each layer can only narrow access.

| Order | Rule | Default |
|---|---|---|
| 1 | Master switch | Off |
| 2 | Internal user in the MCP User group | No users |
| 3 | The person's AI Access on the user form: blocked, level per module, blocked models, apps and keys | Allowed |
| 4 | Connection scope (OAuth) | Read-only unless the user ticks write at consent |
| 5 | Model listed under Exposed Models | No models |
| 6 | Allowed operation on that model | Read only |
| 7 | Field rules per model | Sensitive fields hidden |
| 8 | Odoo access rights and record rules | Always applied |

API keys have no read-only scope: a key can do what the rules above allow. Use OAuth, or limit the model's operations, for read-only access.

## User levels

Nobody gets more through AI than they have in Odoo. Every tool runs as the connected user, so Odoo's groups, record rules and company limits decide, and the MCP rules can only narrow further.

| User | Through AI |
|---|---|
| Administrator | What an administrator can do in Odoo, on exposed models only. The block list, delete-off and read-only `res.users` still apply |
| Normal user | Their own Odoo rights on exposed models. Limited-group fields, other companies and records hidden by rules stay out of reach |
| Light user (Odoo 20) | Light rights only. Being given MCP User does not promote them to a regular user |
| Portal or public | Cannot connect |
| OdooBot | Cannot connect, because it would run as superuser |

Removing a group or an Odoo right, or setting AI Access to Blocked, works on the next call. AI Access is stored per person and only MCP Administrators can see or change it.

AI apps are known by the OAuth client they log in with. An API key does not say which app uses it, so turn off **Allow API Keys** when you limit apps. **Blocked AI Apps** can be avoided by registering the same app under a new name while **Allow Dynamic Client Registration** is on, so use **Only These AI Apps** when it has to hold. **The server cannot see which language model an app uses**, such as one Claude or GPT version over another, so it cannot block by language model.

## Rules with no setting to turn them off

- Tools run as the connected user, never as superuser.
- Tools can be called only through the MCP endpoint, not through Odoo's external API.
- These can never be exposed: every `ir.*` model, `auth.oauth.provider`, `auth.passkey.*`, `auth.totp.*`, `auth_totp.*`, `bus.*`, `fetchmail.server`, `iap.*`, `mail.ice.server`, `mail.mail`, `mail.template`, `payment.provider`, `payment.token`, `res.device*`, `res.groups*`, `res.users.apikeys*`, `res.users.log`, `sms.*`, `website*`, `base.*`, any model built on a blocked one through `_inherits`, and this module's own tables. Attachments are reached only through the record they belong to.
- `res.users` can only be read, never changed, even if exposed.
- Fields pointing at those models cannot be read, filtered on or written, for example `res.users.group_ids`.
- Fields limited to a group are refused to everyone outside it, in reads, filters, sorting, grouping and writes.
- Paths through fields where Odoo skips record rules, such as `res.users.partner_id`, are refused. Those fields can be filtered by id only.
- Filters are checked at every step of a path such as `partner_id.country_id.code`, and each model on the way must be exposed. Sub-domain operators such as `any` are refused.
- Field names that look like credentials (password, secret, token, API key) are hidden, unless the field is put on the model's "Only the listed fields" list.
- Binary fields are never returned by read tools.
- Aggregates are limited to count, sum, average, minimum, maximum and similar. `array_agg` and `recordset` are refused, because they return one value per record.
- Links to a model a person is blocked from are refused too, because reading the link would show the linked record's name.
- Only a system administrator can decide who runs a custom tool. An MCP Administrator cannot change it.
- `call_method` runs only methods listed on the rule. Private methods, `@api.private` methods, `web_*` and anything every model inherits, such as `write` or `sudo`, are refused. A `context` argument is refused.
- One2many and many2many values accept plain id lists only. Raw create and delete commands are refused.
- Changing a one2many needs write on the child model's own rule, and delete too if removing a child would delete it.
- A failed tool undoes its changes. Clients never see tracebacks.
- API keys and tokens are refused in URLs. OAuth tokens are stored only as hashes.
- Requests over 10 MB are refused. Writes are capped at 100 records per call.

## OAuth

Authorization code with PKCE S256 only. Redirect URIs match exactly, except that a loopback address may change port. Codes last 10 minutes and work once. Access tokens last 1 hour. Refresh tokens rotate, and reusing an old one ends that whole connection. The consent page cannot be framed by another site. Redirect responses carry `iss`. A redirect address cannot hold a username. Reusing a code ends the connection it created. Changing a user's password ends that user's OAuth connections; API keys keep working, as in core Odoo.

Client ID Metadata Documents are fetched only from public https addresses, with no redirects, a 64 KB limit, an 8 second limit on reading and a limit of 30 fetches per minute. Only a logged-in MCP user can start a fetch.

## What the audit log keeps

Tool calls and resource reads are logged. By default: when, user, login type, client name, IP address, tool, model, method, argument names, record IDs, record count, outcome and duration.

With **Log Field Values** on, it also keeps the values written and the old values on updates. Credential-looking fields are masked. Only MCP Administrators can read the log, and nobody can edit it through the interface.

Search and read results are never logged.

## Known limits

- **Prompt injection:** the AI reads your data, and a customer's email could contain instructions. The server tells the AI to treat data as data, but that cannot be guaranteed. Your real protection is limiting what each model allows. Messages that notify followers can email outsiders, so they stay off unless you turn on **Allow Messages That Notify Followers**.
- **Data leaves Odoo:** anything a tool returns goes to the AI client and its provider. Check that this suits your privacy duties before exposing personal data.
- **Deletes have no approval step yet.** Delete is off for each model until an admin enables it. Once enabled, it runs straight away and cannot be undone.
- **Archiving is not deleting:** with delete off, a user with update rights can still archive a record, because that is a normal update. It can be undone.
- **Read-only fields can be written**, the same as through Odoo's own API. Hide them with field rules if that matters.
- **Self-registered apps:** anyone can register an app and send a user a consent link. The page warns about this, but clicking Allow gives real access. Turn off **Allow Dynamic Client Registration** if your clients don't need it.
- **`display_name` is always visible** on an exposed model, and many2one values include the linked record's name. Search-by-name tools use it too, even if `name` is on a deny list.
- **Custom tools:** a server action marked read-only is trusted to be read-only. Odoo cannot prove that for you.
- **Metadata documents:** the address check runs just before the fetch, so a fast DNS change could get past it. Put outbound filtering in front of Odoo if this matters to you.
- **Behind a proxy:** set `proxy_mode = True`, or IP addresses and failed-login limits will be wrong.
