# Kormi HR — Phase 0 Protocol Notes

**Date run:** 2026-09-09
**Status:** Phase 0 complete. One finding invalidates ARCHITECTURE.md §4.1 as originally written.

Everything below was executed against live Odoo servers, not read from source. Each result is
reproducible with the commands given.

---

## Test rigs

| Version | Database | Port | Seeded from | Portal uid | Employee |
|---|---|---|---|---|---|
| 18.0.20260626 | `kormi_p0_18` | 8180 | `hiktest18` | 439 | 384 |
| 19.0.20260626 | `kormi_p0_19` | 8169 | `hik_conflict` (combined suite) | 5 | 2 |
| 19.5.20260831 | `kormi_p0_195` | 8195 | `t195` | 5 | 1 |

All on the PostgreSQL cluster at `/tmp:5433`. Portal user `kormi.portal@test.local` in
`base.group_portal` only — `_is_internal()` returns `False` on all three.

Probe module: `kormi_p0_probe` (throwaway, deployed into all three `custom_addons/`).

---

## Results

| # | Assertion | 18.0 | 19.0 | 19.5 |
|---|---|---|---|---|
| T1 | API key at `/web/session/authenticate` | **Access Denied** | **Access Denied** | **Access Denied** |
| T1b | API key at `/jsonrpc` `common.authenticate` | uid ✓ | uid ✓ | uid ✓ |
| T2 | Portal → `call_kw` on `hr.attendance` | **AccessError** ✓ | **AccessError** ✓ | **AccessError** ✓ |
| T3a | Token session → `auth='user'` controller | ✓ | ✓ | ✓ |
| T3b | `sudo()` read of own attendance | ✓ 3 rows | ✓ 3 rows | ✓ 3 rows |
| T4 | Token → session-cookie bridge | ✓ | ✓ | ✓ |
| T5 | Invalid key refused | ✓ | ✓ | ✓ |
| W1 | Portal user edits **own** attendance | (blocked by unrelated DB defect) | ✓ | ✓ |
| W2 | Portal user edits **another** employee's | — | **`not_yours`** ✓ | — |

T2 is the load-bearing one and it held on every version:

```
odoo.exceptions.AccessError | You are not allowed to access 'Attendance' (hr.attendance) records.
```

Confirmed both via a password session and via an API key over `/jsonrpc` `execute_kw`. **The
two-plane architecture is necessary, not merely preferred.**

W1 on 18.0 failed on `hr_attendance_overtime_uniq` — a pre-existing data defect in the copied
`hiktest18` database, not a code path. Re-run on a clean 18.0 DB before signing Phase 0 off
completely.

---

## FINDING 1 — API keys do **not** work at `/web/session/authenticate`

**This invalidates ARCHITECTURE.md §4.1 as first written.** The mechanism exists and the source
reading was correct, but the *entry point* was wrong.

`res.users._check_credentials` consults `res.users.apikeys` only inside `if not interactive:`
(19.0 `res_users.py:386`). `Session.authenticate` hardcodes `'interactive': True`
(`odoo/http.py:1242`). So an API key presented at `/web/session/authenticate` never reaches the
apikey branch and returns a bare `AccessDenied`.

Observed identically on all three versions:

```bash
curl -s -X POST "$U/web/session/authenticate" -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","method":"call","params":{"db":"kormi_p0_19",
       "login":"kormi.portal@test.local","password":"'"$KEY"'"}}'
# -> {"error": {"data": {"name": "odoo.exceptions.AccessDenied", "message": "Access Denied"}}}
```

Keys **do** work on the non-interactive RPC entry points:

```bash
curl -s -X POST "$U/jsonrpc" -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","method":"call","params":{"service":"common","method":"authenticate",
       "args":["kormi_p0_19","kormi.portal@test.local","'"$KEY"'",{}]},"id":1}'
# -> {"jsonrpc": "2.0", "id": 1, "result": 5}
```

But `/jsonrpc` returns **no session cookie** and can only reach *model methods* via `execute_kw` —
it cannot reach `http.route` controllers. So it cannot serve our REST façade on its own.

### The fix: a token → session bridge we own

Verify the key ourselves, then finalize the session directly. Proven working on all three:

```python
uid = request.env['res.users.apikeys'].sudo()._check_credentials(scope='rpc', key=api_key)
if not uid:
    return {'error': 'invalid_api_key'}
user = request.env['res.users'].sudo().browse(uid)
env = request.env(user=uid, su=False)
request.session['pre_login'] = user.login
request.session['pre_uid'] = uid
_finalize_session(request.session, env)   # sets db, login, uid, context, session_token
request.env = env
request.update_context(**request.session.context)
```

```
$ curl -s -c c.txt -X POST "$U/kormi/p0/token_session" -d '{... "api_key": "<key>"}'
{"uid": 5, "login": "kormi.portal@test.local", "is_internal": false, "auth_method": "apikey"}
$ curl -s -b c.txt -X POST "$U/kormi/p0/whoami" -d '{"jsonrpc":"2.0","method":"call","params":{}}'
{"uid": 5, ..., "is_portal": true, "route_type_used": "jsonrpc", "finalize_style": "19.5 function"}
```

This is a **deliberate, contained bypass of the interactive password check**, so it carries
obligations that must land in `dotbd_kormi_hr`:

- Rate-limit the endpoint hard; it is a credential check reachable at `auth='public'`.
- Log every attempt, success and failure, with IP and device.
- Verify `user.active` **and** that the user is not internal-with-2FA (finalize skips MFA — that
  is correct for a key, wrong for a password).
- Never accept a key from a URL query string. POST body only.
- Keep it the *only* `auth='public'` route in the module.

---

## FINDING 2 — `finalize` changed shape in 19.5

19.5 moved `odoo/http.py` to the package `odoo/http/` and turned `Session` methods into
module-level functions. The **body of `finalize` is byte-identical** across 18.0, 19.0 and 19.5 —
only the calling convention differs.

```python
try:                                                  # 19.5
    from odoo.http.session import finalize as _finalize_fn
except ImportError:                                   # 18.0 / 19.0
    _finalize_fn = None

def _finalize_session(session, env):
    if _finalize_fn is not None:
        _finalize_fn(session, env)
    else:
        session.finalize(env)
```

The probe reports which branch it took, and it reported correctly on each version
(`"method"` on 18.0/19.0, `"19.5 function"` on 19.5).

---

## FINDING 3 — the route-type constant works, and 18.0 really does break without it

`kormi_p0_probe` installed and served on all three from one source file using:

```python
JSON = 'json' if release.version_info[0] < 19 else 'jsonrpc'
```

`whoami` echoed `route_type_used`: `"json"` on 18.0, `"jsonrpc"` on 19.0 and 19.5. ARCHITECTURE
§5.1 confirmed as written.

---

## FINDING 4 — `groups_id` → `group_ids` bites on user creation

Creating the portal user with `group_ids` on 18.0:

```
ValueError: Invalid field 'group_ids' on model 'res.users'
```

Detect, don't branch on version:

```python
GF = 'group_ids' if 'group_ids' in env['res.users']._fields else 'groups_id'
```

---

## FINDING 5 — `_generate` without `with_user` silently targets the wrong account

ARCHITECTURE §4.1 warned the key lands on "the admin's own account". It is worse: `sudo()` sets
`env.user` to **uid 1 (OdooBot)**, not the calling admin.

```
KEY_OWNER_UID=5      # with .with_user(portal_user).sudo()._generate(...)   ← correct
NO_WITH_USER_OWNER_UID=1   # with plain .sudo()._generate(...)  (admin is uid 2)
```

No error is raised. The key simply authenticates as OdooBot. **Assert the owner after minting.**

---

## FINDING 6 — `session_info` confirms the §4.3 simplification

19.0 portal session returned `uid: 5, is_internal_user: False, is_public: False`,
`server_version: "19.0-20260626"`. 18.0 returned the same keys. No `sel_groups_1_10_11` needed on
any version — one code path is correct.

---

## Isolation (19.0)

Second employee (id 3) with attendance id 4. Portal user (employee 2) attempted to edit it:

```
{"error": "not_yours", "owner": 3}
```

Their own list still returned exactly their 3 records, and `hr_attendance` id 4 was byte-identical
afterwards in the database. Ownership re-derivation server-side works.

---

## Environment defects found along the way

Not ours, but they will bite anyone using these workspaces:

1. **`hik_conflict`** — `res_users_settings.color_scheme` and `calendar_default_privacy` are
   `NOT NULL` with no default, so *any* new user's first login 500s with
   `ValidationError: Missing required value for the field 'color_scheme'`.
2. **19.5 `fraud_check_bd`** — `_register_hook` writes `state` to `payment.provider`, a field
   removed in 19.5. `KeyError: 'state'` fails registry load for the whole database. Blocks any
   19.5 work in that workspace until fixed.
3. **19.5 / 18.0 `odoo.conf`** both point at `db_host=/tmp, db_port=5432`, where nothing listens.
   The usable cluster is `/tmp:5433`. Override with `--db_port=5433 --db_host=/tmp`.
4. **`hiktest18`** — duplicate rows violating `hr_attendance_overtime_uniq` on write.

---

## Reproducing

```bash
bash /home/odoo-dbsl/Downloads/odoo/pg-start.sh          # cluster on /tmp:5433

# 19.0
cd /home/odoo-dbsl/Downloads/odoo/odoo_19.0.20260626/odoo-19.0.post20260626
../venv/bin/python -m odoo -c ../odoo.conf -d kormi_p0_19 \
    --db-filter='^kormi_p0_19$' --http-port=8169

# 19.5 (isolated addons path — avoids the fraud_check_bd defect)
cd /home/odoo-dbsl/Downloads/odoo/odoo_19.5.20260831/odoo-19.5.post20260831
../venv/bin/python -m odoo --db_port=5433 --db_host=/tmp --db_user=odoo \
    --addons-path="<scratch>/addons195,$PWD/addons,$PWD/odoo/addons" \
    -d kormi_p0_195 --db-filter='^kormi_p0_195$' --http-port=8195

# 18.0
cd /home/odoo-dbsl/Downloads/odoo/odoo_18.0.20260626/odoo-18.0.post20260626
../venv/bin/python -m odoo --db_port=5433 --db_host=/tmp --db_user=odoo \
    --addons-path="<scratch>/addons18,$PWD/odoo/addons" \
    -d kormi_p0_18 --db-filter='^kormi_p0_18$' --http-port=8180
```

Probe source: `custom_addons/kormi_p0_probe/controllers/probe.py` in each workspace. Delete the
module and the four `kormi_p0_*` databases when `dotbd_kormi_hr` supersedes it.

---

## Phase 1 — Backend Skeleton

**Date run:** 2026-09-09
**Status:** Complete. `dotbd_kormi_hr` built, installed, and its full test suite passed —
unmodified — on 18.0, 19.0 and 19.5.

```
18.0: 22 tests, 0 failed, 0 error
19.0: 22 tests, 0 failed, 0 error
19.5: 22 tests, 0 failed, 0 error
```

One major, previously undocumented finding surfaced along the way.

### FINDING 7 — Odoo 19.5 merges `ir.model.access` and `ir.rule` into `ir.access`

First symptom, installing the module as originally written (a normal `ir.model.access.csv` plus
three `<record model="ir.rule">` blocks):

```
KeyError: 'ir.rule'
odoo.tools.convert.ParseError: while parsing .../kormi_security.xml:31, somewhere inside
<record id="kormi_grant_company_rule" model="ir.rule">
```

`'ir.rule' in env` returned `False`. `env.registry` had no `ir.rule` and no `ir.model.access` at
all. Confirmed by reading `odoo/addons/base/models/ir_access.py`:

```python
class IrAccess(models.Model):
    _name = 'ir.access'
    ...
    @api.depends('group_id')
    def _compute_kind(self):
        for access in self:
            access.kind = 'permission' if access.group_id else 'restriction'
```

One row does both jobs now: `group_id` set → permission (grants `operation`, optionally scoped to
`domain`); `group_id` empty → restriction (narrows visibility for everyone). First-party modules
already ship the renamed file — `addons/hr/security/ir.access.csv`, header
`id,name,model_id,group_id/id,operation,domain` — confirmed by direct inspection, replacing
`ir.model.access.csv` module-wide. No compatibility alias exists for either old model name.

**Fix.** The manifest's `data` list is parsed with `ast.literal_eval`
(`odoo/modules/module.py:359`), so it cannot branch on server version. ACLs and rules are described
once as data (`models/_access_setup.py::ACCESS_RULES`) and materialised at runtime by
`ensure_access_rules(env)`, called from `kormi.config._register_hook()` — which fires on every
registry build. Verified on all three versions that the resulting rows are correct:

```
-- 19.0/18.0 (ir_model_access + ir_rule):
kormi.device: own devices only | perm_read=t, perm_write=f, perm_create=f, perm_unlink=f
                                | (paired ir.rule, group=base.group_portal, domain=[('user_id','=',user.id)])

-- 19.5 (ir_access, single row):
kormi.device: own devices only | operation=r | group=Role / Portal | domain=[('user_id','=',user.id)]
```

Same effective permission, reached by a different row shape. `tests/test_access_control.py`
asserts on the *outcome* (a portal user sees their own device, not another's; cannot write it) so
it passes unmodified regardless of which schema is live.

### FINDING 8 — the manifest `version` key must match the server's major version, or be bare

Second install failure, before the `ir.access` issue was found: the module (with
`'version': '19.0.1.0.0'`) installed fine on 19.0 but **silently failed to be discovered at all**
on 18.0 — no error, just `WARNING: invalid module names, ignored: dotbd_kormi_hr` and the module
never appearing in `ir.module.module`.

Root cause, traced by calling the loader directly:

```
>>> m.load_manifest('dotbd_kormi_hr')
ValueError: Invalid version '19.0.1.0.0'. Modules should have a version in format
`x.y`, `x.y.z`, `18.0.x.y` or `18.0.x.y.z`.
```

`ir.module.module.get_module_info()` catches this at `logging.debug` level and returns `{}`
(`odoo/addons/base/models/ir_module.py:169-174`), so `update_list()` silently skips the module —
three call frames away from the actual error, with no trace of it in a normal server log.

**Fix.** Use a bare `x.y.z` version (`'1.0.0'`), which the format string above confirms is valid on
every version, for any manifest shared across major versions from one file.

### FINDING 9 — `models.Constraint` does not exist on 18.0; `_sql_constraints` is silently ignored on 19+

Both already suspected from source reading (see the original Phase 0/ARCHITECTURE notes on
`_sql_constraints`), now confirmed by an actual install failure:

```
AttributeError: module 'odoo.models' has no attribute 'Constraint'
```

on 18.0, for code that worked fine on 19.0/19.5. This is a genuine version fork with no shared
shim — fixed with a class-body `if`:

```python
if release.version_info[0] < 19:
    _sql_constraints = [('user_employee_uniq', 'UNIQUE (user_id, employee_id)', '...')]
else:
    _user_employee_uniq = models.Constraint('UNIQUE (user_id, employee_id)', '...')
```

### FINDING 10 — `res.users.apikeys.index` is a raw SQL column, not an ORM field

`env['res.users.apikeys'].search([('index', '=', key[:8])])` raises
`ValueError: Invalid field res.users.apikeys.index in condition`. The column is created directly
in `init()` via `CREATE TABLE`/`ALTER TABLE`, never declared with `fields.Char`, so it is invisible
to the ORM's domain evaluator. **Fix:** look it up with `env.cr.execute` on `res_users_apikeys`
directly, exactly as Odoo's own internals do — there is no ORM-visible way to find the row `_generate()` just created.

### Minor findings

- **Search-view `<group>` in Odoo 19 takes no `string` attribute** — `<group expand="0"
  string="Group By">` around group-by filters fails RNG validation (`RELAXNG_ERR_INVALIDATTR`);
  plain `<group>` is correct. (Form-view `<group string="...">` is unaffected — different element
  context, same tag name.)
- **`t-esc` (or any owl directive) is forbidden in view arch** — `<pre><t
  t-esc="context.get(...)"/></pre>` fails view validation with "Forbidden owl directive used in
  arch". Show one-time secrets (like a freshly minted token) through a real, non-stored computed
  field and an ordinary `<field>` widget instead.
- **A computed boolean needs an explicit `search` method to be filterable.** A plain `compute=`
  field without `search=` cannot appear in a `<filter domain="[('is_expired','=',True)]"/>` —
  Odoo 19 normalises the operator to `in` with an `OrderedSet` value, so the search method must
  handle `in`/`not in` explicitly, not just `=`/`!=` (a known trap, already in project memory as
  `odoo19-computed-field-search`).
- **`ORDER BY <datetime> desc` alone is not a safe recency ordering** when several rows can share a
  timestamp truncated to the second (e.g. three devices enrolled in one test). Add the primary key
  as an explicit tiebreaker: `order='enrolled_on desc, id desc'`.

### Reproducing Phase 1

```bash
# from the odoo-XX.Y.Z/odoo-XX.Y.Z.postYYYYMMDD/ directory for each version
../venv/bin/python -m odoo [-c ../odoo.conf | --db_port=5433 --db_host=/tmp --db_user=odoo \
    --addons-path=<isolated-addons>,<odoo-core-addons>] \
  -d kormi_p0_<ver> -u dotbd_kormi_hr --test-enable --test-tags /dotbd_kormi_hr --stop-after-init
```

Module lives at `/home/odoo-dbsl/Downloads/odoo/kormi_hr/addons/dotbd_kormi_hr`, symlinked into
each workspace's `custom_addons/` (18.0, 19.0) or the isolated Phase-0 addons path (19.5).

---

## Phase 2 — Token Auth

**Date run:** 2026-09-10
**Status:** Complete. Full test suite passed — unmodified — on 18.0, 19.0, and 19.5.

```
18.0: 26 tests, 0 failed, 0 error
19.0: 26 tests, 0 failed, 0 error
19.5: 26 tests, 0 failed, 0 error
```

(Up from 22 in Phase 1 — four new tests for `_rotate`, `needs_refresh`, and the lifetime-default
policy below.)

### Policy change: tokens are lifetime by default, not expiring

The original plan (ARCHITECTURE §4.1, as first written) called for a 180-day expiry with silent
refresh at T-14 days. Changed per explicit direction: **"token can be lifetime, it is handled by
Odoo, you don't need to put a specific time."**

Verified this is technically sound before adopting it: `res.users.apikeys._check_expiration_date`
requires an expiry unless `self.env.is_system()`. Minting via `.with_user(user).sudo()` sets
`env.su = True`, and `is_system()` is defined as `self.su or self.user._is_system()`
(`odoo/orm/environments.py:187-189`) — so `su` alone satisfies it, regardless of whether the
*target* user (a portal user, with no special groups at all) would pass `_is_system()` on their
own. A lifetime key for a portal user is not a workaround or an edge case; it's the intended path
for a `sudo()`-minted key.

**Resulting design:** `kormi.config.token_lifetime_days` defaults to `0` (never expires). Access
is withdrawn by revocation — one device, all of a user's devices, the `kormi.access.grant`, or the
`res.users` record itself — any of which locks the app out on its next call. Expiry remains fully
supported as opt-in hardening: setting a non-zero value makes `_enrol`/`_rotate` mint keys with an
expiry, and `POST /auth/refresh` exists precisely to rotate the key in place before it lapses. The
refresh endpoint is not gated on nearing expiry — it can be called at any time, e.g. as a manual
re-key after a suspected leak — so it stays useful even in the default lifetime-token posture.

### Implementation notes

- `kormi.device._mint_key()` factors out the mint-then-verify-owner logic (Finding 5 from Phase 1)
  so `_enrol` (new device) and the new `_rotate` (existing device) can never drift on it.
- `_rotate()` mints the *new* key before revoking the *old* one — a failure partway through can
  never leave a device holding no working key at all. Verified with
  `test_rotate_keeps_same_device_row`: same `device.id` throughout, old key dead, new key live.
- `_rotate()` on an already-revoked device raises `UserError` rather than silently re-enabling it
  (`test_rotate_refuses_on_revoked_device`).
- `needs_refresh(threshold_days=14)` is a plain read of `expires_on`; returns `False` unconditionally
  when there is no expiry, so it is a no-op on the default lifetime-token configuration
  (`test_default_token_is_lifetime`).
- `/auth/session` and `/auth/enroll` responses both carry `token_expires_on` (`null` on a lifetime
  token) and `token_needs_refresh`, so a lifetime-token app has nothing to act on and an
  expiry-configured app has exactly what it needs.

### Environment note — background process interruption during this phase

Both the Postgres cluster (`pg-start.sh`, port 5433) and any `python -m odoo` process were killed
between conversation turns during this phase (observed as `pg_isready` going from "accepting
connections" to "no response", and a `timeout 120 ...` foreground run coming back as exit 137/
SIGKILL with no log output at all). The on-disk Postgres data directory and the module source were
untouched — only in-flight processes were lost. Recovery is just `bash pg-start.sh` again and
re-running the test command; the isolated `--addons-path` symlinks under the scratchpad also don't
survive and need re-creating (`ln -sfn ...`), since they live in `/tmp/claude-*` which is
session-scoped. This is now the expected pattern for any long-running or backgrounded step in this
project — don't assume a server or background job survives a turn boundary; re-verify before
trusting a "still running" assumption from earlier in the conversation.

### Reproducing Phase 2

Same commands as Phase 1 (see above) — the token/refresh tests are part of the same
`--test-tags /dotbd_kormi_hr` run, in `tests/test_token.py`.

---

# Odoo 20 addendum — ORM drift that emptied whole screens

**Date run:** 2026-09-21
**Rigs:** `odoo200ce` on stable `odoo_20.0.20260920` (port 8069, `version_info = (20, 0, 0, FINAL, 0)`)
and `v20_work` on the migration tree (port 8099). Both trees ship an identical `odoo/orm/models.py`.

The app pointed at Odoo 20 showed a spinner that never ended on Attendance, "No Employee Records
Found" on Team and zeros on Approvals. Every call the app made was refused; nothing was a
permission problem. Run against `odoo200ce` as `admin`:

| Call the app used to make | Odoo 20 answer |
|---|---|
| `hr.attendance.read_group(fields=…, groupby=…)` | `read_group() got an unexpected keyword argument 'fields'` |
| `hr.attendance.search_read(['overtime_hours'…])` | `Invalid field 'overtime_hours' on 'hr.attendance'` |
| `hr.employee.search_read(['employee_type'…])` | `Invalid field 'employee_type' on 'hr.employee'` |
| `hr.leave.type.search_read(…)` | 404 — the model is gone |
| `hr.leave.search_read(['holiday_status_id'…])` | `Invalid field 'holiday_status_id' on 'hr.leave'` |

What changed, and what the app does now (all in `OdooSessionManager`):

* **Grouped reads.** 19.5 rewrote `read_group` to `(domain, groupby, aggregates)` returning tuples;
  `formatted_read_group` is what returns the web-client shape. `groupRead()` picks the right one from
  `serverAtLeast(19, 5)` and rewrites the order string (`check_in desc` → `check_in:month desc`),
  because the new API sorts by the groupby spec, not the bare field.
* **Removed fields.** `existingFields(model, wanted)` asks `fields_get` once per model per run and
  drops what the server does not define. A single removed field used to fail the whole read, so the
  app lost a screen where it should have lost a column.
* **Time off renames.** `hr.leave.type` → `hr.work.entry.type`, `holiday_status_id` →
  `work_entry_type_id`, and on `hr.leave.report.calendar` `start_datetime`/`stop_datetime` →
  `request_date_from`/`request_date_to`. `leaveTypeModel()`, `leaveTypeField()` and
  `aliasLeaveType()` read under the new names and hand results back under the old keys, so the
  models and screens stayed as they are. The fields on the type itself (`name`, `max_leaves`,
  `virtual_remaining_leaves`, `allocation_count`, `requires_allocation`, `has_valid_allocation`)
  are unchanged.

Verified afterwards on both rigs: employees, attendance, month and employee groups, leave types,
leaves, allocations and the calendar report all answer without error, and `dotbd_kormi_hr` installs
clean on `odoo200ce` with `/capabilities`, `/workspaces/catalog` and `/notifications/feed` all
returning `success: true`.

Unrelated to the ORM, the manager dashboard swallowed every exception (`catch (e) {}`) and left its
loading flag set, which is why an unreachable server looked like an endless spinner. It now keeps a
`loadError` and the Overview shows it with a Retry button.
