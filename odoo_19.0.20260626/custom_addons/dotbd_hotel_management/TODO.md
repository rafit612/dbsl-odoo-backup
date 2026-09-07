# TODO.md — dotbd_hotel_management

Status legend: `[ ]` not started · `[~]` in progress · `[x]` done & verified · `[!]` blocked

Last updated: 2026-09-06

**Current state: installs clean on Odoo 19.5. Automated tests green, including
real-browser tours of the website funnel, the POS room screen and the front-desk
availability board.**
Module version `19.5.1.2.0`.

---

## Phase 0 — Groundwork
- [x] Read both client reference modules end to end
- [x] Confirm Odoo 19.5 target, addons layout, launcher
- [x] Verify 19.5 breaking changes against source — 20 of them, in AGENTS.md §2
- [x] Learn POS 19.5 extension contract (`pos.load.mixin`, `pos_pages`, `_assets_pos`)
- [x] Confirm the deposit payment path (invoice portal + `payment.transaction._post_process`)
- [x] AGENTS.md / PLAN.md / TASKS.md / TODO.md
- [x] Scratch PostgreSQL cluster on :5433 (system cluster owns :5432)

## Phase 1 — Foundation
- [x] `__manifest__.py`, `__init__.py`
- [x] `security/hotel_groups.xml` — privilege + 10 additive groups
- [x] `security/ir.access.csv` — 241 permissions + 24 multi-company restrictions
- [x] `hotel.property` (check-in/out times, deposit %, late-checkout policy)
- [x] `hotel.floor`
- [x] `hotel.bed.type`, `hotel.room.type.bed`
- [x] `hotel.amenity` (free and chargeable)
- [x] `hotel.kit`, `hotel.kit.item` (doubles as the housekeeping checklist)
- [x] `hotel.room.type` (+ product, gallery, video, capacity, extras)
- [x] `hotel.room` (+ status lifecycle, balcony, washroom, floor)
- [x] `hotel.venue`
- [x] sequences + 3 scheduled jobs
- [x] views + menus for all of the above

## Phase 2 — Pricing
- [x] `hotel.season`, `hotel.season.line` (date ranges × weekday mask)
- [x] `hotel.public.holiday` (a Tuesday holiday prices as a weekend)
- [x] `hotel.rate.plan` + per-night `resolve_nightly_prices()`
- [x] `hotel.child.policy` (non-overlapping age bands)
- [x] `hotel.package`, `hotel.package.line` (`qty_basis`, `day_rule`, `free_hours`)
- [x] views + menus
- [x] tests: weekday mask, holiday override, priority, min-stay, rack fallback,
      boundary-crossing stay, band overlap, per-band charge

## Phase 3 — Booking
- [x] `hotel.booking` + 9-state machine
- [x] `hotel.booking.line` (one per room per date range)
- [x] `hotel.booking.line.night` (the auditable per-night arithmetic)
- [x] `hotel.booking.guest`, `hotel.booking.child`
- [x] `hotel.room.block` + release windows
- [x] `hotel.room._get_available()` — half-open overlap, block- and status-aware
- [x] `hotel.entitlement` + `generate_for_bookings()`
- [x] check-in / check-out / no-show / cancel-request actions
- [x] room status transitions (incl. early check-in)
- [x] `hotel.room.move` wizard for a mid-stay room change
- [x] views, calendar, search by room number / mobile
- [x] tests: availability, double-booking, same-day turnaround, blocks,
      release windows, capacity, room move, state machine

## Phase 4 — Folio & money
- [x] `hotel.folio`, `hotel.folio.line` (generic `source_model`/`source_id`)
- [x] deposit invoice (untaxed — see PLAN §2.5) + payment-driven confirmation
- [x] `action_create_invoice()` final sweep
- [x] late checkout: hourly / half-day / full-night
- [x] `res.users.hotel_max_discount_percent` + `hotel.discount.mixin`
- [x] cancellation wizard + refund credit note
- [x] folio split wizard
- [x] tests: charge posting idempotence, pay-now vs charge-to-room, late
      checkout (incl. grace and once-only), final invoice, reprice lock,
      lookup by room/mobile, split, discount ceiling, refund

## Phase 5 — Services
- [x] `hotel.laundry.service` / `.order` / `.line` (per piece / kg / lot)
- [x] `hotel.transport.request` + driver slip
- [x] `hotel.facility.usage` (free-hours allowance, frozen at confirmation)
- [x] `hotel.venue.booking`
- [x] `hotel.lost.item.charge`
- [x] `hotel.housekeeping.task` + checklist gating room-ready
- [x] shared `hotel.charge.mixin` (*Pay Now* / *Charge to Room*)
- [x] tests: laundry both settlement paths, pool free-hours, checklist gate,
      fault blocks the room

## Phase 6 — POS bridge
- [x] `pos.config` / `pos.order` / `pos.order.line` fields
- [x] `pos.session._load_pos_data_models` override (only when linked to a property)
- [x] `pos.load.mixin` on room, booking, guest, entitlement
- [x] Room Screen (OWL) grouped by floor, colour-coded by status
- [x] navbar button + *Charge to room* control button
- [x] guest lookup by room number, name or mobile (`hotel_search_guest`)
- [x] entitlement → discount, claimed once per order line
- [x] charge-to-room on save → folio lines (elevated, documented)
- [x] room number on receipt and kitchen ticket (Python + JS + QWeb)
- [x] bundle verified: `point_of_sale.assets_prod` contains all hotel code

## Phase 7 — Website
- [x] `hotel.website.field` config (which fields show, which are required)
- [x] `/hotel`, `/hotel/availability`, `/hotel/room/<id>`
- [x] `/hotel/book` + `/hotel/book/submit` with re-validation on POST
- [x] `/hotel/booking/<id>/pay` → `/hotel/booking/<id>/deposit` → invoice portal
- [x] payment-driven confirmation via `payment.transaction._post_process`
- [x] `/hotel/cancel` (reference **plus** contact detail)
- [x] `/hotel/availability/calendar` JSON endpoint
- [x] templates + SCSS + `public.interactions` widget
- [x] verified end to end: a real booking created from a POST, priced
      6,000 + 5,000 = 11,000, deposit invoice raised

## Phase 8 — Dashboard & reports
- [x] OWL dashboard (in-house, arrivals, departures, occupancy, ADR, RevPAR,
      receivable, deposits held, open work queues) — one server round trip
- [x] Reservation Form report (mirrors the WhatsApp confirmation layout)
- [x] Folio / Final Bill report (paid list, unpaid list, total)
- [x] Driver Slip
- [x] Housekeeping Sheet (printable tick boxes)
- [x] Arrival / Departure list
- [x] Today's Entitlement (breakfast door) list
- [x] demo data for a Cox's Bazar–style resort
- [x] 64 tests across 5 files

---

## Bugs found and fixed during verification

Kept as a record because several were silent and would have reached production.

| # | Symptom | Cause | Fix |
|---|---|---|---|
| 1 | Registry would not load | `Monetary` on an abstract mixin with no currency field | Declared `currency_id` on `hotel.charge.mixin` |
| 2 | Registry would not load | `related='driver_id.mobile'` — `res.partner.mobile` is gone in 19.5 | Use `phone` |
| 3 | Install aborted | `<group string="Group By">` invalid in search views | Bare `<group>` |
| 4 | Install aborted | `ir.actions.report.report_file` removed | Field dropped |
| 5 | Every number blank on web pages and reports | `t-esc` is silently ignored in 19.5 | Converted 125 occurrences to `t-out` |
| 6 | 500 on `/hotel` and `/hotel/availability` | JS ternaries in server-side QWeb | Python conditional expressions |
| 7 | Final invoice refused | product `taxes_id` spanning companies | Filter taxes by company at every copy site |
| 8 | Deposit invoice 15% too high | tax added on top of an already tax-inclusive deposit | Deposit line carries no tax |
| 9 | Room read "ready" while occupied | status sync only fired when a line covered today | Fall back to the first line on an early check-in |
| 10 | Facility usage re-priced itself upward after confirmation | stored `billable_quantity` depended on the entitlement's remaining hours, which the confirmation itself consumed | Freeze against `free_hours_applied` once confirmed |
| 11 | A standing room block hid the room on **every** date | `action_activate` set `status='blocked'` and availability excluded that status outright | Status is date-aware; availability trusts the block records |
| 12 | Season resolver ignored public holidays unless a caller passed them | default `frozenset()` | Looks them up when not supplied |
| 13 | **Discount ceiling enforced nothing for anybody** | written as `@api.constrains`, which Odoo runs `sudo()`, so the `env.su` guard always short-circuited | Moved to `create`/`write` via `hotel.discount.mixin`; helper is `@api.model` |
| 14 | `hotel.facility.usage` INSERT failed | `required=True` on a stored computed field | Constraint instead of NOT NULL |
| 15 | Registry would not load | mixin imported after the models inheriting it | Mixins first in `models/__init__.py` |

---

## Phase 9 — Second pass (everything that was left open)

- [x] **Browser tours** — website funnel and POS room screen, driven in real
      Chrome. Not optional: OWL applies `t-inherit` xpaths *client side*, so the
      navbar button, the charge-to-room control and the receipt line could not
      be verified server-side at all (AGENTS.md §2.18)
- [x] **Guest portal** — `/my/bookings` for a signed-in customer, tokened link
      for a guest without an account; shows the stay, the inclusions and the bill
- [x] **Floor map** — `map_x`/`map_y` in the floor's coordinate space, optional
      plan image, drag-to-arrange behind an explicit toggle, unplaced rooms in a
      tray; the POS room screen reads the same coordinates
- [x] **Availability calendars (iCal)** — export our booked nights, import
      theirs as room blocks keyed by remote UID so a moved reservation updates
      rather than duplicates and a cancelled one releases the room
- [x] **Key cards** — issuance register with a pluggable encoder driver; a lost
      card raises its replacement charge on the folio (requirement 21)
- [x] **Per-property currency** — a resort may quote in a currency its company
      does not keep books in; carried onto every invoice, Odoo converts
- [x] **Housekeeping on a phone** — scoped *My Rooms* action, targets sized for
      one-handed use off a trolley
- [x] tests for all of the above

### Bugs found in the second pass

| # | Symptom | Cause | Fix |
|---|---|---|---|
| 16 | **Creating any POS shop failed** once this module was installed | `pos.config` constraint demanded a hotel property, and the feature flags defaulted on | Constraint removed; `hotel_property_id` is the master switch and the flags are inert without it |
| 17 | Tours reported "0 failed of 2 tests" while both silently **skipped** | `websocket-client` not installed — `HttpCase` skips rather than fails | Installed; always confirm `TOUR ... SUCCEEDED` rather than trusting the exit code |
| 18 | Tour reported FAILED immediately after logging SUCCEEDED | a navigating step needs `expectUnloadPage: true` | Added to every submitting step |
| 19 | `edit` threw `toISOString` of null on a date input | hoot's `edit` expects a Date, not a string | Set date inputs with a function `run(helpers)` |
| 20 | POS tour timed out on `isTourReady` | a bare `pos.config` has no payment method or sellable product, so the UI never boots | Built the test on core's `TestPointOfSaleHttpCommon` |
| 21 | A test run collected **0 tests** | dev server already held the HTTP port; only an `Address already in use` buried in the log | Tests run on their own port |
| 22 | `AttributeError: 'ir.config_parameter' object has no attribute 'get_param'` | 19.5 replaced `get_param`/`set_param` with typed accessors | Use `self.get_base_url()` |
| 32 | Complimentary items never showed a discount at the till | `applyHotelEntitlements()` only ran when the room was attached to the order, and the guest is normally picked *before* anything has been ordered — so it had nothing to discount yet, and nothing re-ran it once a line was actually added | Patched `PosStore.processOrderlineConfiguration` (core's own "a line was just added" hook) to re-check entitlements on every new line |
| 31 | Tour timed out waiting for a discount trigger that could never match | `Order.hasLine({discount})` core test helper targets a `.discount.em` class that does not exist in the current `orderline.xml` (discount actually renders inside `.info-list .price-per-unit`) — the helper is stale relative to the template snapshot | Wrote the trigger directly against markup verified by reading the template, instead of trusting the helper |
| 30 | `OwlError: Invalid t-model expression … 'set' method` | 19.5 `t-model` binds to a **signal**, not to a property on a reactive object | The two bound inputs became `signal()` class fields, read by calling and written with `.set()` |
| 29 | Components rendered then died on `reading 'query'` | 19.5 OWL templates address component members through `this.`; a bare `state.query` is undefined. Core: 2198 `this.state.` vs 29 bare | Prefixed every member reference in the three OWL templates (loop variables stay bare) |
| 28 | **Every OWL component crashed** with `TypeError: useState is not a function` | 19.5 replaced OWL's `useState`/`useRef` with a signals API. Core uses `proxy` 1307 times and `useState` once; `useRef` has **zero** uses. Nothing warns at build time | `useState({...})` → `proxy({...})`, `useRef("x")` → `x = signal.ref()` read by calling it; documented in AGENTS.md §2.18 |
| 27 | **My module broke the point of sale entirely** — core's own tours failed with it installed | a bare `pos.getOrder()` in a patched template; `ControlButtons`' template is also rendered in a popup where `this.pos` is unset, so it threw and took the whole till down | Condition moved to a guarded getter on the patched prototype; a core POS tour is now run alongside ours so a module-wide break cannot hide behind our own tour failing |
| 26 | **The POS client died on load** with `reading 'map'` inside price computation | `pos.load.mixin._load_data_relations` treats an **empty** field list as "send every field" and a non-empty one as "send only these". Core's `pos.order` returns `[]`; appending our five field names narrowed the payload to those five and `lines` vanished | Overrides removed — our fields ride along on the "send everything" default — plus a test asserting those two models keep an empty list |
| 25 | **The POS client died on load** with `Cannot read properties of undefined (reading 'map')` | `hotel.booking.folio_id` was shipped to the till, but `hotel.folio` is not loaded there, so the client could not resolve the relation while building its data graph | Field dropped from the payload (the till never needed it — charging to the room is resolved server side), plus a test asserting every shipped relation points at a loaded model |
| 24 | **Opening a POS linked to a hotel property crashed outright** | three models were listed in `_load_pos_data_models` without inheriting `pos.load.mixin`, so the session load raised `AttributeError: ... _load_pos_metadata`. The register would not open at all. Nothing warned: module installs, bundle builds, unit tests pass — it only appears when someone opens the till | Mixin plus loader methods on `hotel.property`, `hotel.floor`, `hotel.room.type`, and a test asserting the two lists agree |
| 23 | **The POS room screen would have been blank for every real cashier** | `pos.load.mixin` reads through `_filtered_access("read")`, which *silently drops* what the user cannot see. A cashier holds no hotel group, so the payload arrived empty — no error in any log. My first POS test ran as an administrator and passed | Explicit `point_of_sale.group_pos_user` grants on the seven models the till reads (write only on entitlement, which it genuinely consumes); POS tests now run as the cashier and assert the payload |
| 33 | Room-detail sidebar's search form squeezed the Search button into vertical single-letter lines | Shared search-form template's `col-md-*` grid assumes a full-width container; a nested `<t t-set>` meant to switch it to a stacked layout in the narrow sidebar silently never reached the callee — 19.5 QWeb only merges a `t-call`'s own XML attributes into the callee's values, not a child `t-set` (AGENTS.md §2.27) | Passed the flag as an attribute on the `t-call` tag itself |
| 34 | Calendar popup collapsed into one tiny icon-sized box | Built with self-closing `<i .../>` tags inside a JS `innerHTML` string — valid QWeb/XML, but the HTML parser does not self-close non-void elements, so everything after the first `<i>` nested inside it | Explicit `</i>` closing tags; added a tour step asserting the weekday header and a day cell actually render, not just that the page loads |
| 35 | Calendar days were mouse/touch-only; a keyboard user had no way to pick a date at all | The date field was made `readonly` (removing the native keyboard path) and the day cells were plain `<div>`s with no `tabindex`/`role`/keyboard handler — found via a UX critique (`ux-critique` skill), not a functional test, since a 0-failures test run does not notice a missing input mode | `tabindex`/`role="button"`/`aria-label` + Enter/Space handling on both the field and every day cell, plus focus moving into the grid on keyboard-open; a tour step drives the whole selection via keyboard events only |
| 36 | Room and Housekeeping kanbans crashed with `Cannot read properties of undefined (reading 'raw_value')` — the Floor Map and Room Board were unusable | The card templates test `record.floor_id.raw_value` (and `current_guest_name`, `expected_departure`, `has_balcony`, `assigned_to`, `issue_found`) in `t-if`, but those fields were only present as nested `<field>` render tags inside the template. In 19.5 that is not enough to put them on the record, so `record.X` is `undefined` | Declared every field read via `record.X` at the kanban's top level; swept all other kanbans in the module for the same shape |
| 37 | Every icon in the module was invisible — including the calendar's month arrows, whose buttons then had almost no hit area | Odoo 19.5 removed FontAwesome outright: **0** `class="fa "` uses remain anywhere in core against 965 files using `oi`, and `fontawesome-webfont.ttf` is referenced by no manifest. `fa-*` classes therefore style nothing, silently | Converted ~50 occurrences module-wide to `<i class="oi" data-icon="name">` (and the bare-name `icon="..."` convention for stat buttons), including the amenity icon names stored in demo data; see AGENTS.md and the `odoo195-fontawesome-removed` memory |
| 38 | "Due on arrival" on the pre-payment page repeated the full total instead of the balance | It read `booking.balance_due`, which is `amount_total - amount_paid`; nothing is paid yet at that point in the funnel, so it equalled the Total row directly above it | Show `amount_total - deposit_amount` — what is left once the advance clears — with a tour step asserting the figure, not just the label |
| 39 | Staff could never mark a booking as a group/multi-room booking, and checking "Primary Guest" on someone in the roster silently changed nothing about who got billed | The "Corporate / Group" form group — which held the only checkbox for `is_group_booking` — was itself `invisible="not is_group_booking and not corporate_partner_id"`, hiding the one control that could ever turn it on. Separately, `hotel.booking.guest.is_primary` was purely cosmetic: `_get_invoice_partner()` reads `booking.guest_name`/`partner_id` directly, and nothing wrote the roster's primary guest back onto those | Un-gated the Corporate/Group group so it is always visible (only `group_size` stays conditional, on the now-reachable checkbox); `hotel.booking.guest.create`/`write` now sync a primary guest's name/mobile/email/partner onto the booking whenever `is_primary` is set |
| 40 | Every Room Kit item's Product column read "Key Card Replacement" — towels, water, toiletries and tea all pointed at the same wrong product | Demo data reused `product_hotel_key_card` as a placeholder `product_id` on four unrelated kit item records and never got real products swapped in. Separately, `hotel.kit.item._compute_name`'s condition (`not item.name or item.product_id`) was true whenever a product was set at all — so re-pointing an existing line at a different product would have silently discarded any custom label the user had typed | Added real distinct products for the full room-kit set (water, mini shampoo/face-wash/shower-gel, comb, tissue, disposable slippers/spoon/hair-cover, tea/sugar/brown-sugar/sugar-free sachets, plus reusable bath/hair/body towels, kettle, hair dryer) and rewired demo data to them; fixed the compute to only default the name when it is actually blank; added `item_type` (consumable/reusable) so a durable item like a kettle can never be marked "charge beyond allowance" — enforced by a model constraint, not just hidden in the view |
| 41 | The restaurant/bar POS integration (room screen, charge-to-room, guest lookup, entitlement discounts) was fully built and tested, but invisible in the demo — nothing showed a Rooms button or let a till post to a folio | Every one of those features gates on `pos.config.hotel_property_id` being set (`navbar.js`'s `showHotelRoomButton`, `control_buttons.js`'s `showHotelRoomCharge`, the backend `_post_to_hotel_folio`). No `pos.config` anywhere in this module's demo or data files ever set it — `point_of_sale`'s own demo shops (Clothes/Bakery/Furniture Shop) belong to unrelated demo companies, so the code ran, correctly gated, and simply never turned on | Added a `demo_pos_restaurant` config ("Restaurant & Bar") linked to the demo property with room screen, room charging and entitlement discounts on, plus four a-la-carte F&B products (`available_in_pos`) so charging a real priced item to a room is actually testable, not just the zero-priced breakfast/dinner entitlement products |
| 42 | "Charge to room" could double-bill a guest: a cashier could tick the toggle AND still press Cash/Card on the payment screen, taking real money at the till while the same amount also posted to the folio for settlement at checkout — nothing stopped both happening on one order. Laundry also had no till of its own, and its four demo services all pointed at one shared zero-price product, so a laundry POS screen would have shown one identical, free line for everything | The toggle only set a flag; it never touched which payment method actually satisfied the till's own paid-in-full check, so a real Cash/Card payment and a folio charge were independent and could both land on the same order. Laundry's `product_id` reused `product_hotel_laundry_generic` across all four rate-catalogue entries — the same "shared placeholder product" shape as bug #40's room kit | Added a real "Charge to Room" payment method (Odoo's own Customer Account / `pay_later` type, which satisfies the till without taking money) that the control button now adds a payment line with and jumps straight to the payment screen; the server refuses to post to the folio if a real (non-pay_later) payment also exists on the order, and skips core's own automatic per-order invoice for a room-charge order so the folio's invoice is the only one. Gave each laundry service its own priced, POS-visible product, and added a `demo_pos_laundry` shop alongside the restaurant one, both carrying the new payment method |

---

| 43 | The checkout desk had no single document showing charges by department, what was paid before vs. at checkout, which payment method was used, or a place for a signature — only the generic Folio bill (one flat charge list, one "Paid" total, no payment method, no signature) | Never built. Folio charges already carry `charge_type` and `source_model`/`source_id` (bug list above; a folio line's own "open source" button already existed), but nothing summarised them by department or reached into `account.payment` for how a guest actually paid | New "Check-Out Settlement" report (`hotel.booking._charge_type_groups()`, `_checkout_settlement_payments()`) — charges grouped by department with subtotals, deposit payments vs. final-invoice payments kept apart (by which invoice they reconciled against, not by timestamp), payment method per line, and guest/front-desk signature blocks. New "Room Amenities Slip" report for check-in — the room's kit list, hotel contact details and house rules, with consumable quantities scaled by guest count when a new `kit_scale_with_guests` property setting is on. The same setting also scales what an attendant's checklist defaults to when they tick a consumable item done |

| 44 | Backend screens used stock Odoo's square-cornered, unstyled defaults, and there was no realistic volume of demo data to look at them with — three or four bookings does not show what a dashboard or an availability board looks like on a property actually running | Never styled past functional; demo data was hand-written a few records at a time as each feature was built | Redesigned the dashboard with colour-coded icon badges and a soft-shadow rounded-card language (`hotel_dashboard.scss`); added an opt-in `.o_hotel_view` wrapper class + matching styles (`hotel_backend.scss`) applied to the module's highest-traffic form/list screens — booking, folio, room, room type, property, housekeeping, laundry, transport — so smart buttons, status bars and list rows share the same look without touching any other app's screens. Added `tools/generate_demo_guests.py`, a standalone script (not loaded by Odoo) that generates fifty guests with real variety — every room type, every booking source, every state from pending deposit through checked-out and cancelled, a deliberately-chosen handful of stays spanning today — as `demo/hotel_demo_guests.xml`; verified it installs cleanly with `--with-demo` on its own and alongside the rest of the demo data |
| 45 | Dashboard and both availability boards (room, vehicle) looked "stuck" — content past the first screenful was simply invisible, no scrollbar, mouse wheel did nothing | Their root `<div>` carried Odoo's own `o_action` CSS class, which core pins to `height:100%; overflow:hidden`. Every other Odoo screen using that class wraps its real content in an inner `overflow-auto` div to get actual scrolling (confirmed against `stock_forecasted.xml` in core); these three never had that wrapper | Added a `flex-grow-1 overflow-auto` inner wrapper to all three templates (Room Map already had it correctly) |
| 46 | A cashier could pick "Charge to Room" as a payment method on a plain dine-in table order or walk-in sale with no room ever attached, then get stuck: Validate silently refused | "Charge to Room" is a real `pos.payment.method` (type `pay_later`), so it appeared in the generic payment-method list on *every* order — not just ones routed through the guarded "Charge to Room" control button (which requires a room and auto-attaches the guest). Core POS refuses to validate a `pay_later` payment with no customer on the order, and even if it had a customer, `_post_to_hotel_folio`/`_generate_order_invoice` both gate on `hotel_charge_to_room`, which the raw payment-method click never sets — so a stray validated order would have silently skipped the folio and possibly raised a stray generic invoice instead | New `pos.payment.method.is_hotel_room_charge` flag; the payment screen now hides any payment method carrying it unless the order already has a room/booking attached |
| 47 | Guests who checked in without ever needing a deposit invoice (cash, corporate booking skipped) had **no contact record at all** — the first till to try charging their room hit the same "no customer" wall as bug #46, with no way to fix it from the POS side | `hotel.booking.partner_id` was only ever created lazily, inside `_get_invoice_partner()`, the first time a deposit or final invoice was generated. A booking that skipped both stages simply had it blank forever | `action_check_in` now calls `_get_invoice_partner()` on every booking, guaranteeing a real contact exists the moment a guest gets a room key, before they can ever reach a till |
| 48 | "Folio" (hospitality back-office jargon) was used as the user-facing name for the guest's running bill everywhere — menu item, smart buttons, report title and filename, wizard titles, error messages, even the printed bill number prefix (`FOL/2026/00001`) — confusing for staff without a hotel-industry background | Model built with the industry term throughout, never revisited for a general audience | Renamed every user-facing string to "Bill" / "Guest Bill" (menu, views, reports, wizards, error messages, help text, module summary) while leaving the technical model name `hotel.folio` untouched — renaming that would ripple through XML IDs, security rules and tests for no user-facing benefit. Bill number prefix changed from `FOL/` to `BILL/` |
| 49 | Ten fully-built areas of the module had **zero** demo data — rate plans, public holidays, the vehicle fleet, transport requests, facility usage, venue bookings, lost/damaged item charges, key cards, and laundry orders all opened to an empty list, and neither hotel POS shop (Restaurant & Bar, Laundry) had ever rung up a single order — so there was nothing to look at to confirm any of it actually worked end to end, and specifically no way to see whether the Laundry till was really connected the way Restaurant & Bar was | Each area was demo-verified in isolation as it was built (unit/tour tests), but nobody had generated a coherent, cross-linked batch of *operational* records the way `generate_demo_guests.py` did for bookings | New `tools/generate_demo_operations.py` → `demo/hotel_demo_operations.xml`: 4 rate plans, 3 public holidays, 4 fleet vehicles (+ a maintenance block), 6 transport requests, 6 facility usages, 3 venue bookings, 3 lost-item charges, 11 key cards, and 8 laundry orders across every workflow state — all tied to real guests from the 100-booking set, with about half of the settleable ones actually run through `action_settle()` (some `room`, some `now`) so their charges land on real folio lines and invoices, not just sit as draft records. Two POS sessions with 5 real orders (3 Restaurant & Bar, 2 Laundry — a mix of "Charge to Room" and Card) run through the same `_post_to_hotel_folio()` the till itself calls, and one is left as an untouched draft transport/facility record each so the dashboard's "open work" queues have something to show too |
| 50 | Every POS-charged item posted to a guest's bill under `charge_type = 'restaurant'` unconditionally — a Laundry-till charge-to-room would have shown up mislabeled as "Restaurant & bar" on the check-out settlement report, found while building bug #49's POS demo data | `_post_to_hotel_folio()` hardcoded the charge type instead of asking which department the shop belonged to; nothing distinguished a laundry POS from a restaurant one at the charge-line level | New `pos.config.hotel_charge_department` selection field (restaurant/laundry/misc, default restaurant); `_post_to_hotel_folio()` now reads it instead of hardcoding. Set explicitly to `laundry` on the demo Laundry shop |
| 51 | The module had no Spa and no Amusement/Activities offering at all — two whole guest-facing verticals the user explicitly asked for, including selling them at their own POS tills, through packages, and online (both to guests adding to an existing stay and to day visitors with no room booking at all) | Never built | New `hotel.spa.service`/`hotel.spa.booking` (appointment-based, mirrors `hotel.venue.booking` — therapist double-booking check, works with or without a linked stay) and `hotel.activity.ticket.type`/`hotel.activity.ticket` (quantity-based, ticket code cut on confirm, redeemable at the gate). Both reuse `hotel.charge.mixin` so package entitlements cover them for free automatically — no changes needed to `hotel.package`/`hotel.entitlement`, since entitlement matching was already generic on `product_id`. New `group_hotel_spa_activities` role. Two new demo POS shops ("Spa & Wellness", "Activities & Tickets"). New `/spa` and `/activities` website sections (catalogue, detail page, standalone purchase with online payment via the same "raise an invoice, hand off to Odoo's own payment page" pattern the room deposit already used) plus an "Add to Your Stay" section on the guest portal's booking page for charge-to-room. Two new `hotel.property` toggles (`website_sell_spa`, `website_sell_activities`) so admin can turn either off; each catalogue item also has its own `website_published` toggle |
| 52 | `hotel.charge.mixin`'s `action_charge_to_room`/`action_pay_now` created real `hotel.folio.line` rows correctly, but a same-transaction read of `record.folio_line_ids` right after settling came back empty — caught by a new test asserting on it immediately after `action_done()`, not by anything that had shipped before. Affects every model using the mixin (venue, facility, transport, lost items, laundry orders, spa, activities), not just the new ones | `folio_line_ids` is a One2many keyed on `hotel.folio.line.source_id`, a plain Integer rather than a Many2one — the seven source models are too heterogeneous to share one relational field. Odoo's ORM has no way to know a newly-created line belongs to the charging record when the inverse isn't a real relation, so it never invalidated the cached (empty) value from before the line existed. Never surfaced in production because the next HTTP request always reads fresh | `self.invalidate_recordset(['folio_line_ids'])` added at the end of both settlement methods |
| 53 | Fetching real photos isn't possible in this environment, so rooms/spa/activities/vehicles initially shipped with generated placeholder cards (a solid colour, a name, an icon) rather than real photography, which is a real gap for a shareholder-facing demo | Never had real source images to work from | User supplied 61 real photos. 30 were usable; the other 31 were excluded because they carry a real, different, identifiable business's name, logo, phone number or website — marketing material from Sea Pearl Beach Resort, Royal Tulip, Dera Resort, Air Force Basecamp and a few rental/food businesses, plus one Booking.com listing screenshot — using those as "our" resort's own photos would misrepresent a real competitor's material as belonging to this property. The 30 clean ones replaced placeholders for all 5 room types, the property photo, one spa treatment, and four activities, and two of them (a jet ski shot, a golf-cart fleet shot) were good enough to justify adding genuinely new demo content: a "Jet Ski Ride" activity type and a resort golf cart in the fleet, both with their own new brand/product records, not just an image swap |

## Not done, and why

Listed so nothing looks forgotten. See PLAN.md §5 for the reasoning.

- [ ] **Channel-manager booking APIs** (Booking.com, Agoda, Expedia) — needs a
      signed contract, property ID and production credentials from each.
      Availability is already covered by iCal; `hotel.ical.channel` is shaped so
      a real API becomes another `direction` rather than a rewrite
- [ ] **Door-lock encoding** — driver hook implemented, no vendor SDK. Every
      vendor is a Windows-only SDK or a proprietary serial encoder; needs the
      actual hardware on the actual network
- [ ] **Rate and restriction push to channels** — iCal cannot express a rate, a
      minimum stay or a closed-to-arrival flag; belongs with the API item above
- [ ] **Payment-provider modules** (bKash, Nagad) — the deposit flow runs on
      Odoo's generic `payment` framework, so any provider module the client
      installs works unchanged here. A bKash `payment.provider` is its own
      module and its own credentials
- [ ] **Revenue management / dynamic pricing** — the engine resolves a price
      from configured plans; deciding what that price *should* be from demand
      signals is a different product
