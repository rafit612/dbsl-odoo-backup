# TODO.md — dotbd_hotel_management

Status legend: `[ ]` not started · `[~]` in progress · `[x]` done & verified · `[!]` blocked

Last updated: 2026-09-03

**Current state: installs clean on Odoo 19.5. Automated tests green, including
real-browser tours of the website funnel and the POS room screen.**
Module version `19.5.1.1.0`.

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

---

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
