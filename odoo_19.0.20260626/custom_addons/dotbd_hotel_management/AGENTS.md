# AGENTS.md — dotbd_hotel_management

Conventions and hard-won facts for anyone (human or agent) working on this module.
**Read this before writing a single line.** Keep it updated when you learn something new.

---

## 1. Target platform

| Item | Value |
|---|---|
| Odoo version | **19.5** (`odoo_19.5.20260831`, release `19.5.0 alpha1` — the "Odoo 20 preview") |
| Source tree | `/home/odoo-dbsl/Downloads/odoo/odoo_19.5.20260831/odoo-19.5.post20260831` |
| Core addons | `<src>/addons` (638 modules) — auto-added to path as `addons_community_dir` |
| Base addons | `<src>/odoo/addons` (only `base` + `test_*`) |
| Custom addons | `/home/odoo-dbsl/Downloads/odoo/odoo_19.5.20260831/custom_addons` |
| Config | `<instance>/odoo.conf`, db `odoo195ce`, http 8069 |
| Launcher | `/home/odoo-dbsl/Downloads/odoo/run-odoo.sh 9` (CE) / `10` (EE) |

Odoo is run as `python -m odoo` — **there is no `odoo-bin` in use here** (see the launcher).

---

## 2. Odoo 19.5 breaking changes that bite

Every item below was hit while building this module and then confirmed against
the 19.5 source. Several fail **silently**, which is why they are written down.
The 19.0 skill guides in `.claude/skills/odoo-19.0/` are already wrong about
some of this — trust the source tree over the guides.

### 2.1 `ir.rule` and `ir.model.access` are GONE — replaced by `ir.access`

The single biggest change. ACLs and record rules are now **one model**.

* Model: `ir.access` (`odoo/addons/base/models/ir_access.py`)
* Security file: `security/ir.access.csv` — **not** `ir.model.access.csv`
* Columns: `id,name,model_id,group_id/id,operation,domain`
* `model_id` takes the **model name** (`hotel.room`), not a `model_hotel_room` ref.
* `operation` is a subset-string of `crud`: `crud`, `cru`, `r`, `ru`, `rd`, ...
* `domain` empty = plain ACL. `domain` filled = what used to be an `ir.rule`.
* `kind` is computed: **`group_id` set → `permission`** (additive),
  **`group_id` empty → `restriction`** (global, intersecting).

```csv
id,name,model_id,group_id/id,operation,domain
access_hotel_room_fd,hotel.room front desk,hotel.room,dotbd_hotel_management.group_hotel_front_desk,cru,
restrict_hotel_room_company,hotel.room multi-company,hotel.room,,crud,"[('company_id', 'in', company_ids + [False])]"
```

Permissions are **additive across groups**; restrictions **intersect**. Never
write two overlapping global restrictions or you lock everyone out.

### 2.2 `_sql_constraints` is dead — use `models.Constraint`

Odoo 19+ silently ignores `_sql_constraints`. The replacement is a class attribute:

```python
_unique_number = models.Constraint(
    'unique (property_id, name)',
    'That room number already exists in this property.',
)
```

Core example: `addons/point_of_sale/models/pos_order_line.py:73`.

### 2.3 `res.groups.category_id` is gone — use `res.groups.privilege`

Chain is `ir.module.category` → `res.groups.privilege` → `res.groups` → `res.users`.
Also: `res.groups.users` → **`user_ids`**, `res.users.groups_id` → **`group_ids`**.

### 2.4 `t-esc` renders NOTHING in server-side QWeb — silently

There is no `_compile_directive_esc` in 19.5, only `_compile_directive_out`.
Core uses `t-out` 2389 times and `t-esc` **zero** times. A `t-esc` produces an
empty string and only a `WARNING ... Unknown directives or unused attributes:
{'t-esc'}` in the log, so a report or web page looks structurally right with
every number missing. Use **`t-out`** everywhere, in OWL templates too.

### 2.5 Server-side QWeb expressions are Python, not JavaScript

`t-att-*` and `t-if` are compiled with `ast.parse`. A JS ternary is a
`SyntaxError` that surfaces as a 500 on the page:

```xml
<!-- WRONG: renders a 500 -->
<option t-att-selected="n == adults ? 'selected' : undefined"/>
<!-- RIGHT -->
<option t-att-selected="'selected' if n == adults else None"/>
```

OWL templates under `static/src` are a different engine and *do* use the JS form.

### 2.6 `<group>` inside a `<search>` view takes no attributes

`<group string="Group By">` fails RelaxNG validation:
`Invalid attribute string for element group`. Use a bare `<group>`; the label is
implicit. In **form** views `<group string="...">` is still correct.

Also `<list>` not `<tree>` (0 vs 387 uses in core), and `<chatter/>` as a
self-closing element after `</sheet>`.

### 2.7 `res.partner.mobile` no longer exists

`res.partner` has only `phone` in 19.5. A `related='partner_id.mobile'` raises
`KeyError: Field mobile referenced in related field definition ... does not exist`
at registry load. Our own models keep their own `mobile` columns — only
`res.partner` lost it.

### 2.8 `ir.actions.report.report_file` was removed

`ValueError: Invalid field 'report_file' in 'ir.actions.report'`.
Keep `report_name`; drop `report_file`. `groups_id` on the action is now `group_ids`.

### 2.9 Demo data is OFF by default

`--without-demo` is the default; the flag to *get* demo data is **`--with-demo`**.
`--without-demo=all` is no longer valid and warns
"invalid boolean value: 'all', assume True". A module whose demo file has a bug
will install perfectly cleanly until someone passes `--with-demo`.

### 2.10 `publicWidget` is gone — frontend uses `public.interactions`

`@web/legacy/js/public/public_widget` does not exist. Extend
`Interaction` from `@web/public/interaction`, declare a static `selector` and a
`dynamicContent` map, and register into `registry.category("public.interactions")`.

### 2.11 POS receipts are server-side QWeb, not OWL

There is no `point_of_sale.OrderReceipt` OWL template any more. Receipts render
from `receipt/pos_order_receipt.xml` through the `pos.order.receipt` abstract
model. To add a field you must do **both** sides:

* Python: override `pos.order.receipt._get_common_extra_data()`
* JavaScript: patch `GeneratePrinterData.commonExtraData` (the till's own copy)
* QWeb: inherit `point_of_sale.pos_order_receipt_header` and read `extra_data`

### 2.12 `type='json'` routes are deprecated — use `type='jsonrpc'`

`@route(type='json')` still works but warns. 19.5 spelling is `type='jsonrpc'`.

### 2.13 `@api.constrains` runs in SUPERUSER mode — it cannot police users

`_validate_fields` does `records = self.sudo()` before invoking every constraint
(`odoo/orm/models.py:1293`, comment: *"run constrains just as sudoed
computed-stored fields"*). So inside a constraint `self.env.su` is **always
True** and `self.env.user` is always effectively root.

Any rule of the form "is *this user* allowed to do this?" is unanswerable in a
constraint and will silently pass for everybody. Put authority checks in
`create`/`write`, which run in the caller's environment. Data-integrity checks
(ranges, consistency) belong in constraints as usual.

This module learned it the hard way: the per-user discount ceiling was written
as a constraint and enforced nothing at all. See `models/hotel_discount_mixin.py`.

### 2.14 `env.user` is sudo-wrapped

`self.env.user` returns the record in superuser mode. A method called on it that
tests `self.env.su` therefore always sees `True`. Write such helpers as
`@api.model` on `res.users` and call them as
`self.env['res.users']._check_something(...)`, so `self.env` is the caller's.

### 2.15 `required=True` on a stored computed field breaks INSERT

A required stored compute becomes a NOT NULL column, and PostgreSQL rejects the
INSERT before the compute has run:
`null value in column "product_id" ... violates not-null constraint`.
Drop `required=True` and enforce it with `@api.constrains` instead.

### 2.16 An abstract mixin must be imported before the models that inherit it

`_inherit` is resolved as each class is registered, not after all imports:
`TypeError: Model 'hotel.booking' inherits from non-existing model
'hotel.discount.mixin'`. Put mixin imports at the top of `models/__init__.py`.

### 2.17 A product's `taxes_id` can span companies

`product.taxes_id` may hold taxes from several companies. Copying them onto an
invoice line trips `_check_company`:
*"You've got some company inconsistencies here ... belongs to another company"*.
Always filter: `taxes.filtered(lambda t: not t.company_id or t.company_id == company)`.

### 2.18 OWL moved to signals: `useState` and `useRef` are gone

The biggest client-side change, and it fails only at runtime, with a bare
`TypeError: useState is not a function`. Nothing at build time warns.

Counts across all of 19.5 core (`addons/*/static/src/**/*.js`):

| API | uses | verdict |
|---|---|---|
| `useProps` | 1821 | how props are declared now |
| `signal` | 1455 | reactive value |
| `proxy` | 1307 | reactive object — **the `useState` replacement** |
| `computed` | 465 | derived value |
| `useState` | 1 | effectively gone |
| `useRef` | **0** | gone |

```js
// 19.5
import { Component, proxy, signal } from "@odoo/owl";

class Screen extends Component {
    rootRef = signal.ref();              // was useRef("root")
    setup() {
        this.state = proxy({ page: 1 }); // was useState({ page: 1 })
    }
    onClick() {
        const el = this.rootRef();       // a ref is CALLED, not `.el`
    }
}
```

Template side: `t-ref="this.rootRef"` — the expression, not a bare string name.

Still present and safe: `onWillStart`, `onMounted`, `useEffect`,
`useLayoutEffect`, `t-model`, `static props = {...}`, `useService`.

**Do not trust `Order.hasLine({discount: ...})`.** In this snapshot the helper
builds a `.info-list .discount.em` selector, but the actual
`orderline.xml` renders the discount inside `.info-list .price-per-unit`
with no `discount` class anywhere — the helper is stale relative to the
template. Write the trigger directly against the markup you actually read,
rather than trusting a core test helper you have not verified against the
current template.

**`t-model` needs a signal**, not a property on a reactive object: it wants
something carrying a `.set`. Declare it as a class field and bind the signal
itself.

```js
searchTerm = signal("");            // class field, not inside proxy({})
```
```xml
<input t-model="this.searchTerm"/>  <!-- the signal, not this.state.searchTerm -->
```
```js
this.searchTerm()          // read
this.searchTerm.set("")    // write
```

Binding a plain property raises
`OwlError: Invalid t-model expression: expression should evaluate to a function
with a 'set' method`.

**Templates address component members through `this.`** — core writes
`this.state.…` 2198 times against 29 bare references. A bare `state.query`
resolves to `undefined` and the component dies on first render with
`Cannot read properties of undefined (reading 'query')`. Loop variables from
`t-foreach`/`t-as` are the exception: those stay bare.

### 2.19 Portal: `_prepare_home_portal_values` is gone

The `/my` card counters are served entirely by
`_prepare_portal_counter_values(counter)`, which returns
`(model_name, domain, access)` and is called by the `/my/counters` jsonrpc
route. Overriding the old hook is silently dead code. The card itself is a
`portal.entry` data record whose `placeholder_count` names the counter.

### 2.20 `ir.config_parameter.get_param` / `set_param` are gone

Replaced by typed accessors: `get_str`, `get_int`, `get_bool`, `get_float` and
their `set_*` counterparts (`odoo/addons/base/models/ir_config_parameter.py`).
Calling the old API raises
`AttributeError: 'ir.config_parameter' object has no attribute 'get_param'`.

For a base URL, prefer `self.get_base_url()` on any recordset — it is on
`BaseModel` and also honours a website-specific domain when one is configured.

### 2.21 OWL `t-inherit` xpaths are applied CLIENT side

For OWL templates in an asset bundle, `t-inherit-mode="extension"` is emitted as
`registerTemplateExtension(...)` and resolved **in the browser**
(`odoo/addons/base/models/assetsbundle.py`). A missing parent template produces
only a `console.error`; a non-matching xpath fails at runtime. Nothing on the
server notices. The bundle still builds, the module still installs, and every
Python test still passes with a button that is simply not on screen.

The only honest test is a browser tour. That is why `tests/test_tours.py` exists.

### 2.22 Browser tours need `websocket-client`, and they skip silently without it

Missing the package makes `HttpCase.start_tour` log
`skipped ... : websocket-client module is not installed` and the run reports
**"0 failed of N tests"** — which reads exactly like a pass. Install it into the
instance venv (it is a test-only dependency; do not put it in the module's
`requirements.txt`).

Always confirm a tour ran by grepping for `TOUR ... SUCCEEDED`, never by the
exit code alone.

### 2.23 Tour gotchas

* A step that navigates needs `expectUnloadPage: true`, or the tour is reported
  FAILED even after logging `SUCCEEDED` — the page unloads while it is still
  waiting.
* Valid `run` actions are `click`, `edit`, `fill`, `check`, `uncheck`, `clear`,
  `hover`, `press`, `select`, `drag_and_drop`, `scroll`, `range`, `editor`.
  There is **no** `edit_date`: `edit` routes through hoot's date handling and
  throws `Cannot read properties of null (reading 'toISOString')` on a plain
  `<input type="date">`. Set those with a function `run(helpers)` that assigns
  `helpers.anchor.value` and dispatches `change`.
* POS step helpers such as `Chrome.startPoS()` return an **array** of steps, so
  the steps list must end `].flat()` — core does. Without it the schema
  validator reports the confusing
  `steps > N > trigger: value is not a string` (it is an array).
* A POS tour needs core's `TestPointOfSaleHttpCommon`, not a bare `pos.config`.
  A shop created from nothing has no payment method and no sellable product, so
  the interface never boots and the tour times out on `isTourReady`.
* The URL is `/pos/ui/<config_id>` (path segment), not `?config_id=`.
* Run tests on their own `http_port`. A dev server already holding the port
  makes the run collect **0 tests** with only an `Address already in use`
  buried in the log.
* **A back-office tour needs `website_sale` installed in this snapshot, or it
  cannot boot.** Core loads `web.assets_tests` two different ways
  (`web/views/webclient_templates.xml`): the website layout calls
  `web.conditional_assets_tests` with `ignore_missing_deps="True"`, the web
  client calls it without. `website_address_autocomplete` is `auto_install` on
  `website` — so it is always present here — and puts `static/tests/**/*.js`
  into that bundle importing `@website_sale/js/tours/tour_utils` while not
  depending on `website_sale`. The result is that the *frontend* tours in this
  module pass in exactly the database where a *backend* tour dies on
  `The following modules are needed by other modules but have not been
  defined`. It is a core packaging defect and not ours to fix by depending on
  eCommerce, so `TestHotelAvailabilityTour` detects the condition and skips
  with that explanation. To actually exercise the board:
  `-i dotbd_hotel_management,website_sale`.

### 2.24 `odoo.models` / `odoo.fields` are packages now

`odoo/orm/` holds the real implementation (`models.py`, `fields_*.py`,
`domains.py`). `odoo/models.py` no longer exists as a file. Import sites are
unchanged (`from odoo import api, fields, models`) — only spelunking paths differ.

### 2.25 Domains

Use `odoo.fields.Domain` for programmatic domain building, never list
concatenation:

```python
from odoo.fields import Domain
domain = Domain('state', '=', 'confirmed') & Domain('room_id', 'in', rooms.ids)
```

Beware: computed-field `search` methods receive normalised operators — a domain
written `('x','=',v)` may arrive as `in` with an `OrderedSet`. Never
`isinstance(value, list)`.

### 2.26 `@api.private`

19+ has `@api.private` to keep a method off the RPC surface without the `_`
prefix. Anything public **is** callable by any authenticated user — assume
hostile input.

### 2.27 A `t-set` nested inside `t-call` no longer reaches the callee

Older Odoo let you parameterize a `t-call` like this and have the variable
visible inside the called template:

```xml
<t t-call="my.template">
    <t t-set="compact" t-value="True"/>  <!-- looks like it should work -->
</t>
```

It doesn't, in 19.5. Per `_compile_directive_call` in
`odoo/addons/base/models/ir_qweb.py`, a `t-call`'s starting values are just
`{0: <rendered inner content>}` — a nested `t-set` only feeds what `t-out="0"`
would render inside the callee (the classic "wrap some markup and pass it
through" use case), it is **not** merged into the callee's own values dict.
Referencing `compact` in the callee silently evaluates to `None` (see §2.16 —
QWeb treats an unknown name as `values.get(name)`, so this fails silently,
not with an error).

The fix is to pass it as a plain XML attribute on the `<t t-call>` element
itself — any non-`t-` attribute there is evaluated as a Python expression and
merged into the callee's values:

```xml
<t t-call="my.template" compact="True" calendar_room_type_id="room_type.id"/>
```

Found via `dotbd_hotel_management.website_hotel_search_form`: the room-detail
page's narrow sidebar card needed a `compact` layout variant of the shared
search form, and the nested-`t-set` version silently kept rendering the wide
5-column grid, which is what caused the room-detail search form's "Search"
button to collapse into vertical single-letter lines (Bootstrap's
`col-md-*` breakpoints key off viewport width, not container width, so five
fields packed into a ~300px sidebar card had nowhere to go).

---

## 3. Point of Sale integration contract (19.5)

Verified against `addons/point_of_sale` and `addons/pos_restaurant`.

* A model reaches the POS client by inheriting **`pos.load.mixin`** and implementing
  `_load_pos_data_domain(self, data)` and `_load_pos_data_fields(self, config)`.
* It must also be added to the list returned by `pos.session._load_pos_data_models(config)`
  (override and `super() + [...]`).
* **An empty `_load_pos_data_fields` means "send every field"; a non-empty one
  means "send only these".** `pos.load.mixin._load_data_relations` branches on
  `len(fields)`. Core's `pos.order` and `pos.order.line` return `[]`, so
  appending your field names *narrows* their payload to just yours — `lines`
  disappears, and the client dies with
  `Cannot read properties of undefined (reading 'map')` pointing deep inside
  price computation, nowhere near the cause. Never append to an empty list on a
  model you do not own: your fields are ordinary fields and the default already
  carries them. Only return a list for models you own and genuinely want to
  restrict.
* **Every relational field you ship must point at a model the POS also loads.**
  The client builds a data graph from the payload; a many2one whose comodel is
  absent kills the whole interface with
  `Cannot read properties of undefined (reading 'map')`. Nothing on the server
  notices. `tests/test_tours.py::test_shipped_relational_fields_point_at_loaded_models`
  asserts this; keep it.
* **Both halves are mandatory.** Listing a model without the mixin makes the
  session load raise
  `AttributeError: '<model>' object has no attribute '_load_pos_metadata'`, and
  the register then **refuses to open at all** — not a degraded screen, no point
  of sale. Nothing warns you: the module installs, the bundle builds, the Python
  tests pass, and the failure only appears when somebody tries to open the till.
  `tests/test_tours.py::test_every_shipped_model_can_actually_be_loaded` asserts
  the two lists agree; keep it.
* Screens register into the **`pos_pages`** registry:

```js
registry.category("pos_pages").add("HotelRoomScreen", {
    name: "HotelRoomScreen",
    component: HotelRoomScreen,
    route: `/pos/ui/${odoo.pos_config_id}/hotel-rooms`,
    params: {},
});
```

* Navigation is `this.pos.navigate("HotelRoomScreen")`.
* Extend existing components with `patch(Navbar.prototype, {...})` from `@web/core/utils/patch`.
* **Never reference `pos` (or any service) directly in a patched template.**
  A template can be rendered by more than one component — `ControlButtons` has a
  popup variant where `this.pos` is unset — and a bare `pos.getOrder()` there
  throws `Cannot read properties of undefined (reading 'getOrder')` and takes
  **the entire point of sale** down, core screens included. Put the condition in
  a getter on the patched prototype and guard it (`this.pos?.…`).
* After touching anything in the POS bundle, run a **core** POS tour with your
  module installed:
  `--test-tags '/point_of_sale:TestUi.test_product_screen_tour'`. If your module
  breaks the till, that is how you find out — your own tour failing looks
  identical to your own tour being wrong.
* Assets go in the **`point_of_sale._assets_pos`** bundle, not `web.assets_backend`.

**A POS cashier holds none of your groups, and the failure is silent.**
`pos.load.mixin._load_pos_data_read` reads through
`records._filtered_access("read")`, which *drops* records the user cannot see
rather than raising. A missing grant therefore produces an empty screen with no
error in any log. Grant `point_of_sale.group_pos_user` explicit read on every
model the till needs (and write only where it genuinely writes — consuming an
entitlement), the way core does in its own `ir.access.csv`.

Test it from the cashier's seat, not as an administrator. A tour run as admin
passes while the real thing is blank.

**Design decision:** we do *not* clone `pos_restaurant`'s floor-plan canvas editor
(~60 files of drag/resize/snap geometry). The hotel Room Screen is a card grid grouped by
floor showing occupancy state. Same job, a fraction of the surface. Revisit only if the
client explicitly asks for a drag-and-drop room map.

---

## 4. Website / payment contract

* Deposit collection uses the **generic** `payment` route, no `sale.order` needed:
  `GET /payment/pay?reference=&amount=&currency_id=&partner_id=&access_token=`
  (`addons/payment/controllers/portal.py:37`). We generate the access token with
  `payment_utils.generate_access_token`.
* Public controllers are `auth="public", website=True`. Every public route that touches a
  booking must verify an `access_token` **or** a guest-supplied mobile/email match. Never
  trust a bare integer id from the query string.

---

## 5. Module conventions

* Prefix every model with `hotel.` and every xmlid group with `group_hotel_`.
* Every chargeable thing is a **`product.product`** (`type='service'` for rooms and
  services, `consu` for minibar/kit goods) so inventory, costing and accounting work.
  Rooms link to a service product; the room *type* owns the product.
* Money always goes through `account.move`. Nothing is "paid" outside an invoice/payment.
* Never write a loop of `button_*` calls — batch. `button_*` methods take no `ensure_one()`
  unless they genuinely need a single record; chunk large sets.
* Bump `version` in `__manifest__.py` on **every** change that adds a stored field.
  A new stored column with an unchanged manifest version = `UndefinedColumn` crash on
  Odoo.sh and a silently stale schema locally.
* Keep `PLAN.md`, `TODO.md` and `TASKS.md` current after every change.

---

## 6. Running it locally

PostgreSQL: the **system cluster 18/main owns port 5432**, so the project's own
`pgdata` cannot start there without `sudo pg_ctlcluster 18 main stop`. For a
throwaway test cluster on 5433 (note the short socket path — a socket path over
107 bytes is rejected):

```bash
initdb -D /tmp/pg-hotel -U odoo --auth=trust
pg_ctl -D /tmp/pg-hotel -o "-p 5433 -k /tmp" -l /tmp/pg-hotel/server.log start
```

Install, with and without demo data:

```bash
cd /home/odoo-dbsl/Downloads/odoo/odoo_19.5.20260831
PYTHONPATH=odoo-19.5.post20260831 ./venv/bin/python -m odoo \
  -c <conf> -d hoteldemo -i dotbd_hotel_management --with-demo \
  --stop-after-init --log-level=warn
```

Run the test suite (64 tests, all green as of this writing):

```bash
PYTHONPATH=odoo-19.5.post20260831 ./venv/bin/python -m odoo \
  -c <conf> -d hoteltests -i dotbd_hotel_management \
  --test-enable --test-tags /dotbd_hotel_management \
  --stop-after-init --log-level=test
```

Useful checks that catch what the installer will not:

* **Asset bundles compile** — a SCSS error only shows when the bundle is built.
  Log in, fetch the page, and follow the `/web/assets/...` URLs it references.
  The POS bundle is reachable from `/pos/ui?config_id=<id>`.
* **JS syntax** — `node --check` over `static/src/**/*.js`. The server never
  parses this code, so a syntax error otherwise appears only in a browser.
* **`t-esc`** — grep for it. It renders nothing and only warns (see §2.4).

## 7. Local dev gotchas

* Always stop a running Odoo before a one-off `-u` update; two servers on one DB
  corrupt the registry state. Kill by listening port, not by `pkill -f "python -m
  odoo"` — that pattern matches the shell running the command too.
* `run-odoo.sh` installs each module's `requirements.txt` into that instance's venv.
  This module has no external Python dependency — keep it that way if possible.
