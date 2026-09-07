# PLAN.md — dotbd_hotel_management

Hotel / resort management for Odoo 19.5. Greenfield module. The two modules supplied by the
client (`leapai_hotel_management`, `hotel_management_odoo`) are **reference only** — nothing
is inherited or imported from them.

---

## 0. Why a new module

Both reference modules were read in full. Neither is a viable base:

| Capability the client asked for | `leapai_hotel_management` | `hotel_management_odoo` (Cybrosys) |
|---|---|---|
| Website availability search + booking | no | no (portal food order only) |
| Season / off-season rate engine | single field, no calendar | no |
| Per-night rate breakdown | no | no |
| Packages + complimentary entitlements | no | no |
| Entitlement day-rules (breakfast from 2nd day) | no | no |
| Child age policy | no | no |
| POS room map / charge-to-room | no | no |
| Housekeeping kit checklist → room ready | no | cleaning request, no checklist |
| Room blocking with unblock windows | no | no |
| Corporate / group bookings | no | no |
| Guest moves room mid-stay | no | no |
| Deposit % + balance on arrival | fixed policy selection | fixed policy selection |
| Website cancellation request | no | no |
| Per-user discount ceiling | no | no |
| Odoo 19.5 `ir.access` security | no (`ir.model.access.csv`) | no (`ir.model.access.csv`) |

Both would need to be gutted. A clean module is faster and leaves no dead code.

---

## 1. Architecture at a glance

```
                   ┌───────────────────────────────────────────┐
                   │            CONFIGURATION                   │
                   │ property · floor · room.type · room        │
                   │ bed.type · amenity · kit.item · venue      │
                   └───────────────────┬───────────────────────┘
                                       │
            ┌──────────────────────────┼──────────────────────────┐
            │                          │                          │
   ┌────────▼────────┐      ┌──────────▼──────────┐    ┌─────────▼─────────┐
   │  PRICING        │      │     BOOKING          │    │  HOUSEKEEPING     │
   │ season          │      │ booking              │    │ task + checklist  │
   │ season.line     │─────▶│ booking.line         │    │ → room.status     │
   │ rate.plan       │      │ booking.line.night   │    └───────────────────┘
   │ child.policy    │      │ booking.guest        │
   │ package         │─────▶│ room.block           │
   │ package.line    │      └──────────┬──────────┘
   └─────────────────┘                 │
                          ┌────────────┼─────────────┐
                          │            │             │
                 ┌────────▼───────┐   │    ┌────────▼─────────┐
                 │  ENTITLEMENT   │   │    │    SERVICES      │
                 │ per guest/day  │   │    │ laundry          │
                 │ 100% discount  │   │    │ transport        │
                 └────────┬───────┘   │    │ facility (pool)  │
                          │           │    │ venue booking    │
                          │           │    │ lost.item        │
                          │           │    └────────┬─────────┘
                          │           │             │
                          │  ┌────────▼─────────────▼────────┐
                          └─▶│           FOLIO                │
                             │  folio.line (every charge)     │
                             │  source_model/source_id link   │
                             └────────────┬───────────────────┘
                                          │
            ┌─────────────────────────────┼─────────────────────────────┐
            │                             │                             │
   ┌────────▼────────┐          ┌─────────▼────────┐         ┌─────────▼────────┐
   │  POS BRIDGE     │          │   ACCOUNTING     │         │    WEBSITE       │
   │ room screen     │          │  account.move    │         │ availability     │
   │ charge to room  │          │  deposit + final │         │ book + deposit   │
   │ entitlement disc│          │  refund / credit │         │ cancel request   │
   └─────────────────┘          └──────────────────┘         └──────────────────┘
```

Backbone rule: **every chargeable thing is a `product.product`, and every settled amount is
an `account.move`.** Services never invent their own money fields.

---

## 2. Data model

### 2.1 Configuration

**`hotel.property`** — one hotel/resort. The client's own supplier runs *DERA Cox's Bazar*
and *DERA Manikganj* off one brand, so multi-property is required from day one, not bolted on.
Fields: `company_id`, `name`, `code`, `address`, `checkin_time` (float, 14.0 = 2 PM),
`checkout_time` (float, 12.0), `deposit_percent`, `late_checkout_grace_hours`,
`late_checkout_mode` (hourly / half_day / full_day), `late_checkout_rate`,
`currency_id`, `pos_config_ids`, `default_*` products.

**`hotel.floor`** — `property_id`, `name`, `number`, `sequence`.

**`hotel.room.type`** — Deluxe Hill View, Deluxe Sea View (w/ and w/o balcony), Superior
Suite, Family Villa. Fields: `product_id` (service product — the invoiceable thing),
`base_adults` (couple = 2), `max_adults`, `max_children`, `max_occupancy`,
`extra_adult_price`, `extra_bed_price`, `bed_line_ids`, `amenity_ids`, `kit_id`,
`rack_rate`, `image_ids`, `video_url`, `description`, `website_published`.

**`hotel.room`** — `property_id`, `floor_id`, `room_type_id`, `name` (number),
`has_balcony`, `has_washroom`, `view_type`, `area_sqft`, `is_smoking`,
`status` (see 2.6), `housekeeping_state`, `amenity_ids` (override), `sequence`.
Constraint: unique `(property_id, name)`.

**`hotel.bed.type`** / **`hotel.room.type.bed`** — bed mix per room type (2 twin, 1 double + 1 draw).

**`hotel.amenity`** — pool, gym, AC, TV, balcony, sea view… `is_chargeable`, `product_id`.

**`hotel.kit`** / **`hotel.kit.item`** — in-room consumables (tissue, mini shampoo,
toothbrush, tea bag, coffee). Doubles as the housekeeping checklist template.
`product_id`, `qty`, `is_chargeable_if_consumed`.

**`hotel.venue`** — seminar room, hallway, banquet hall. `capacity`, `product_id`,
`hourly_rate`, `daily_rate`.

### 2.2 Pricing engine

**`hotel.season`** — `property_id`, `name`, `season_type` (peak / on / off / shoulder),
`priority`, `line_ids`, `weekday_mask` (7 booleans), `include_public_holidays`.

**`hotel.season.line`** — `date_from`, `date_to`. A season is a *set* of date ranges plus a
weekday mask, so "Sunday–Wednesday" (Bangladesh weekday discount) and "Thursday–Saturday"
(weekend) are the same mechanism as "Summer Escape until 30 July".

**`hotel.public.holiday`** — `property_id`, `name`, `date`, `is_weekly_off`. Feeds the
season resolver so government holidays price as weekend.

**`hotel.rate.plan`** — `property_id`, `room_type_id`, `season_id`, `name`,
`price` **or** `discount_percent` off the rack rate, `weekday_mask`, `date_from`,
`date_to`, `min_nights`, `priority`, `active`.

**Resolution algorithm** (`hotel.rate.plan._resolve(room_type, date, nights)`):
1. Collect plans matching room type, active, date inside `date_from/to`, weekday allowed,
   `nights >= min_nights`, and season matching the date (season line + weekday + holiday).
2. Order by `priority desc, id desc`; take the first.
3. Price = `plan.price` if set, else `rack_rate * (1 - discount_percent/100)`.
4. No plan → `room_type.rack_rate`.

Resolution runs **per night**, which is what makes the client's real quote reproducible:
`3rd July 6000 + 4th July 5000 = 11000`.

**`hotel.child.policy`** — `property_id`, `age_from`, `age_to`, `charge_mode`
(free / fixed / percent_of_adult / as_adult), `amount`, `includes_breakfast`,
`includes_pool`. Models "0–5 free, 6–10 = 1000, over 10 = adult".

### 2.3 Packages and entitlements

**`hotel.package`** — `property_id`, `name`, `room_type_ids`, `price_mode`
(included / supplement / fixed_total), `price`, `min_nights`, `date_from`, `date_to`,
`line_ids`, `website_published`.

**`hotel.package.line`** — the interesting part:

| Field | Purpose |
|---|---|
| `product_id` | breakfast, dinner, pool access, airport transfer, room-around transport |
| `qty_basis` | `per_stay` / `per_night` / `per_person` / `per_adult` / `per_child` |
| `qty` | multiplier |
| `day_rule` | `all_nights` / `from_second_day` / `checkout_day` / `first_day` / `every_day_incl_checkout` |
| `discount_percent` | 100 = complimentary |
| `free_hours` | e.g. 1 hour free pool, excess is chargeable |

`day_rule` is the direct answer to the client's own bad experience: breakfast is served
from the **second** day and on the **checkout** day, so a guest who checks in at 2 PM and
leaves next noon gets exactly one breakfast — and the list at the restaurant door proves it.

**`hotel.entitlement`** — materialised, one row per (booking, guest, product, service_date).
Generated on confirm/check-in by `hotel.booking._generate_entitlements()`.
Fields: `booking_id`, `booking_line_id`, `room_id`, `guest_id`, `product_id`,
`service_date`, `qty_allowed`, `qty_consumed`, `discount_percent`, `free_hours`,
`state` (available / partially_used / used / expired), `source_package_line_id`.

This single table is what the POS queries, what the restaurant host prints as today's
breakfast list, and what the pool attendant checks. Nothing recomputes policy at the till.

### 2.4 Booking

**`hotel.booking`** (`mail.thread`, `mail.activity.mixin`)

`property_id`, `name` (sequence `HB/2026/00001`), `partner_id` (billing),
`guest_name`, `guest_mobile`, `guest_email`, `booking_source`
(website / phone / walk_in / corporate / agent / ota), `corporate_partner_id`,
`is_group_booking`, `group_size`, `arrival`, `departure`, `nights`, `adults`, `children`,
`child_age_ids`, `line_ids`, `guest_ids`, `folio_id`, `deposit_percent`, `deposit_amount`,
`amount_untaxed`, `amount_tax`, `amount_total`, `amount_paid`, `balance_due`,
`access_token`, `cancel_reason`, `refund_percent`.

State machine:

```
draft ──▶ pending_payment ──▶ confirmed ──▶ checked_in ──▶ checked_out ──▶ done
  │             │                  │             │
  │             └──────────────────┴─────────────┴──▶ cancel_requested ──▶ cancelled
  └───────────────────────────────────────────────────▶ no_show
```

`pending_payment` is the state a website booking sits in until the deposit clears —
matching the real flow: guest chooses, pays 50% by bKash/bank, the desk confirms.

**`hotel.booking.line`** — **one line per room per date range**. This is what lets a guest
sleep in room 301 on night one and room 405 on night two (the client hit this exact case),
and it lets a 50-person corporate group hold 25 rooms on one booking.
Fields: `room_type_id`, `room_id`, `date_from`, `date_to`, `nights`, `adults`, `children`,
`extra_adults`, `extra_beds`, `rate_plan_id`, `package_id`, `night_ids`,
`price_unit` (avg), `extra_adult_amount`, `child_amount`, `discount`, `tax_ids`,
`price_subtotal`, `price_total`.

**`hotel.booking.line.night`** — `date`, `rate_plan_id`, `season_id`, `price_unit`,
`discount`. The audit trail of the per-night price. Regenerated by
`_compute_nights()` whenever dates/type/package change.

**`hotel.booking.guest`** — occupants: `name`, `mobile`, `age`, `is_child`, `id_type`,
`id_number`, `room_id`, `is_primary`. Entitlements attach to a guest, not a booking, because
"2 adults + 1 child" get different meal rights.

**`hotel.room.block`** — `room_id`, `date_from`, `date_to`, `reason`
(maintenance / permanent_reserved / owner_use / vip_hold / out_of_order), `note`,
`exception_ids` (o2m of unblock windows). Answers "some rooms are reserved all the time and
only released for special occasions".

**Availability engine** — `hotel.room._get_available(property, date_from, date_to,
room_type=None, adults=0, children=0)`:
excludes rooms with an overlapping `hotel.booking.line` in
`(confirmed, checked_in)` and rooms with an overlapping `hotel.room.block` not covered by an
exception window. Overlap test is half-open `[arrival, departure)` so a same-day
checkout/check-in pair is legal. Implemented as one SQL-backed `search` per call, not a
per-room Python loop — the website availability calendar calls it for 60+ days at a time.

### 2.5 Folio and money

**`hotel.folio`** — `booking_id`, `partner_id`, `line_ids`, `amount_*`,
`amount_paid`, `balance_due`, `state`. One folio per booking; `hotel.folio.split` wizard
carves per-guest folios when a group settles separately.

**`hotel.folio.line`** — the universal charge row:
`folio_id`, `booking_id`, `room_id`, `guest_id`, `product_id`, `name`, `charge_date`,
`quantity`, `price_unit`, `discount`, `tax_ids`, `price_subtotal`, `price_total`,
`charge_type` (room / restaurant / laundry / transport / facility / venue / minibar /
late_checkout / lost_item / misc), `source_model`, `source_id` (generic back-link),
`entitlement_id`, `payment_state` (to_invoice / invoiced / paid), `invoice_line_id`,
`invoice_id`.

Two settlement paths, both producing invoices:
* **Pay now** — service posts its own `account.move`, and the folio line records
  `invoice_id` so the final bill shows it as already paid.
* **Charge to room** — line stays `to_invoice`; `action_create_final_invoice()` sweeps all
  `to_invoice` lines into one `account.move` at checkout.

The final invoice therefore shows the paid list, the unpaid list and the total —
requirement 31 — because both paths land in the same table.

**Late checkout** — `hotel.booking._apply_late_checkout()` compares actual checkout time
against `property.checkout_time + grace`, then bills hourly / half-day / full-day per config
as a `late_checkout` folio line. The client was told "wait", then handed one bill with
laundry on it — that is exactly this sweep plus the laundry lines.

**Discount ceiling** — `res.users.hotel_max_discount_percent`. Validated on
`hotel.folio.line` and `hotel.booking.line` writes, and on the POS side. Managers set the
ceiling; a front-desk user exceeding it gets a `ValidationError`.

### 2.6 Room status lifecycle

```
available ──(confirm)──▶ reserved ──(check-in)──▶ occupied ──(check-out)──▶ dirty
    ▲                                                                        │
    │                                                                        ▼
    └──── ready ◀──(task done / manual override)──── cleaning ◀──(assign)────┘
```

Plus `blocked` and `out_of_order` set by `hotel.room.block`.

**`hotel.housekeeping.task`** — `room_id`, `task_type` (checkout_clean / daily / deep /
inspection), `assigned_to`, `checklist_ids` (from `hotel.kit`), `state`, `started_at`,
`done_at`. Every checklist item ticked → task done → room `ready`. Front desk can force
`ready` manually (`action_force_ready`, logged on the chatter). A room that is `reserved`,
`occupied`, `blocked` or not `ready`/`available` is invisible to the website.

### 2.7 Services

Each is a small document with the same two buttons — *Pay Now* and *Add to Room Bill*.

* **`hotel.laundry.order`** / `hotel.laundry.line` / **`hotel.laundry.service`**
  (catalog with `rate_mode`: per_piece / per_kg / per_lot). Workflow
  draft → collected → processing → ready → delivered.
* **`hotel.transport.request`** — `direction` (pickup / dropoff / local_tour),
  `vehicle_id` (`fleet.vehicle`), `driver_id`, `pickup_at`, `from`/`to`, `price` (per way),
  printable driver slip.
* **`hotel.facility.usage`** — pool / gym / indoor games. Consumes an entitlement's
  `free_hours` first, bills the excess.
* **`hotel.venue.booking`** — seminar/hall hire, hourly or daily.
* **`hotel.lost.item.charge`** — key card, remote, towel. Instant or to folio.

### 2.8 POS bridge

* `pos.config` += `hotel_property_id`, `hotel_allow_room_charge`,
  `hotel_show_room_screen`, `hotel_require_room_on_order`.
  Requirement 27: the resort has three restaurants; the flag decides which POS shops can
  charge to a room. A bar that must be settled on the spot leaves it off.
* `pos.order` += `hotel_booking_id`, `hotel_room_id`, `hotel_folio_id`,
  `hotel_charge_to_room`, `hotel_guest_id`.
* `pos.order.line` += `hotel_entitlement_id`.
* **Room Screen** (OWL, `pos_pages` registry) — cards grouped by floor: room number, guest
  name, occupancy state, balance, and today's entitlements. Clicking a room attaches the
  current order to that booking. Guest lookup by mobile number for the "which room are you
  in?" case.
* Entitlement lines get a 100% discount and decrement `qty_consumed` on order validation.
* Receipt and kitchen/prep ticket print the room number.
* Closing a `charge_to_room` order writes `hotel.folio.line`s instead of taking cash.

### 2.9 Website

Controllers (`auth="public"`, `website=True`):

| Route | Purpose |
|---|---|
| `/hotel` | landing, property picker |
| `/hotel/availability` | date range + occupancy → available room types with per-night pricing |
| `/hotel/room/<model("hotel.room.type"):rt>` | detail: photos, video, amenities, bed mix, rules |
| `/hotel/book` | guest form (fields driven by `hotel.website.field`) → `hotel.booking` in `pending_payment` |
| `/hotel/booking/<int:bid>/pay` | redirect to `/payment/pay` with deposit amount + access token |
| `/hotel/booking/confirm` | payment return → mark deposit paid |
| `/hotel/cancel` | ref + mobile/email → `cancel_requested` |
| `/hotel/availability/calendar` | JSON month grid for the price calendar |

**`hotel.website.field`** — requirement 29. Rows for each guest-form field
(`name`, `email`, `mobile`, `address`, `city`, `zip`, `country`, `dob`, `nid`,
`arrival_flight`, `arrival_time`, `remarks`) with `visible` and `required` booleans.
The Sea Pearl form asks for eleven fields; Meghpunji asks for three. Same template, config-driven.

Availability shown on the website is `confirmed`+`checked_in`+`blocked`-aware, so a room
being held by a phone booking cannot be double-sold — requirement 16.

### 2.10 Dashboard and reports

OWL dashboard: in-house guests, arrivals today, departures today, occupancy %, ADR, RevPAR,
revenue today/MTD, deposits held, receivable, payable, rooms dirty/ready, pending cancellations.

QWeb reports: **Reservation Form** (deliberately mirroring the WhatsApp layout the client
was sent — guest, dates, room type, guests, rate, total), **Folio / Final Invoice**
(paid + unpaid split), **Driver Slip**, **Housekeeping Sheet**, **Arrival/Departure List**,
**Today's Entitlement List** (the breakfast door list).

### 2.11 Security

Privilege `Hotel`; groups, each additive:

| Group | Can |
|---|---|
| `group_hotel_readonly` | read rooms, bookings |
| `group_hotel_front_desk` | bookings, check-in/out, folio, guest data, discounts up to ceiling |
| `group_hotel_housekeeping` | housekeeping tasks, room status |
| `group_hotel_laundry` | laundry orders only |
| `group_hotel_restaurant` | POS + charge to room + entitlements |
| `group_hotel_facility` | pool / gym / indoor games usage |
| `group_hotel_transport` | transport requests, driver slips |
| `group_hotel_accountant` | invoices, refunds |
| `group_hotel_manager` | all operations, rate plans, packages, discount ceilings |
| `group_hotel_admin` | configuration, properties, security ceilings |

ACLs are **additive per feature** (never one god-group), written as `ir.access` rows.
Multi-company is one global restriction per model on `company_id`.
Shared configuration (room types, seasons, products) is readable by every hotel group so a
laundry user can still resolve a product name without `sudo`.

---

## 3. Build phases

Each phase must leave the module **installable and coherent**.

| # | Phase | Contents |
|---|---|---|
| 1 | Foundation | manifest, security groups + `ir.access`, property, floor, bed, amenity, kit, room type, room, venue, sequences, menus, views |
| 2 | Pricing | season, season line, holiday, rate plan, child policy, package, package line, resolver + tests |
| 3 | Booking | booking, line, night, guest, room block, availability engine, state machine, entitlement generation |
| 4 | Folio & money | folio, folio line, deposit invoice, final invoice, late checkout, discount ceiling, refunds |
| 5 | Services | laundry, transport, facility, venue booking, lost item, housekeeping tasks + checklist |
| 6 | POS bridge | pos.config/order fields, data loading, Room Screen, entitlement discount, charge-to-room, receipt |
| 7 | Website | availability search, room detail, booking form + field config, deposit payment, cancellation |
| 8 | Dashboard & reports | OWL dashboard, QWeb reports, demo data, tests |

## 4. Requirement traceability

Every numbered point from the client brief is mapped in **TASKS.md**. Progress is tracked in
**TODO.md**.

## 4a. Decisions that verification forced

Recorded because each is a place where the obvious implementation was wrong and
someone will otherwise reintroduce it.

**Authority checks cannot live in constraints.** Odoo runs every
`@api.constrains` through `self.sudo()`, so a constraint can never ask who is
acting. The per-user discount ceiling was written that way first and enforced
nothing at all. It now lives in `create`/`write` via `hotel.discount.mixin`;
range validation stays in the constraints, where it belongs.

**A stored figure that depends on a consumable must be frozen.**
`hotel.facility.usage.billable_quantity` derived from the entitlement's
remaining free hours. Confirming the usage consumed those hours, so the same
record silently re-priced itself from 1.5 billable hours to 2.5. Once confirmed
it now reads `free_hours_applied`, the allowance actually granted.

**Room status is about now; blocks carry the dates.** Activating a block used to
set `room.status = 'blocked'`, and availability excluded that status outright —
which made a standing hold with release windows unsellable even inside a window.
Availability now excludes only `out_of_order` by status (an unresolved physical
fault is open-ended by nature and housekeeping sets it with no block record) and
trusts `hotel.room.block` for everything date-bound.

**The deposit carries no tax.** `deposit_amount` is a percentage of
`amount_total`, which is already tax-inclusive. Taxing the deposit line again
overcharged the guest by the tax rate. The tax is accounted for in full on the
final invoice.

**Taxes must be filtered by company at every copy site.** A product's `taxes_id`
may hold taxes from several companies, and copying them onto an invoice line
trips `_check_company` and rejects the whole invoice.

**The website resolves records explicitly rather than via `<model(...)>`.** That
URL converter access-checks as the visitor, which would mean granting the public
read rights over the room catalogue. Every public read is elevated and gated on
`website_published` instead, so there are no public ACLs to get wrong.

## 4b. Second pass: what was added

The first pass left seven items open. Six are now built; the seventh was
reduced to the part that can honestly be built without a vendor account.

**Browser tours** (`tests/test_tours.py`). The website funnel and the POS room
screen are now driven in real Chrome. This is not belt-and-braces: OWL applies
`t-inherit` xpaths in the browser, so the navbar button, the charge-to-room
control and the receipt line were *unverifiable* server-side — bundle builds,
module installs, Python tests pass, button absent. See AGENTS.md §2.18.

**Guest portal** (`controllers/portal_hotel.py`). A guest can see their stay,
what their package includes, and their bill. Two ways in, because guests arrive
by both: a signed-in customer at `/my/bookings`, and someone following an
emailed link with a token and no account. `portal.mixin` plus
`_document_check_access` handles both, so neither path carries its own security
reasoning.

**Floor map** (`static/src/js/room_map/`). Rooms carry `map_x`/`map_y` in the
*floor's* coordinate space rather than in pixels, so one layout reads correctly
on a phone at the desk and on a wall display. Drag-to-position sits behind an
explicit Arrange toggle — a duty manager checking occupancy should not
rearrange the building by brushing the screen. Unplaced rooms wait in a tray
instead of stacking at the origin, which is what makes the editor usable on a
property that already has rooms.

**Availability calendars** (`models/hotel_ical.py`). The honest half of OTA
integration. Channel managers all speak iCal and it needs no credentials, no
contract and no approval — you hand them a URL. Export turns booked nights into
VEVENTs; import turns their reservations into `hotel.room.block` records, keyed
by remote UID so a moved reservation updates its block rather than stacking a
second one, and a cancelled one releases the room. Rates and restrictions are
deliberately *not* attempted: iCal cannot carry them and a feed that pretended
otherwise would be worse than none.

**Key cards** (`models/hotel_key_card.py`). The record, not the hardware, and
the split is deliberate. Every lock vendor encodes through their own
Windows-only SDK or serial encoder; there is no common protocol, so a guessed
one would be untestable. `_encode_card` is a driver hook whose default writes an
encoder job — which is how most front-office integrations actually work, the
vendor's service watching a directory. What pays for itself immediately is the
audit trail: requirement 21's lost-key charge links straight to the card, so
"who held a card for 301 last Tuesday" has an answer.

**Per-property currency.** A resort selling to foreign guests quotes in a
currency its company does not keep books in. `hotel.property.currency_id` is now
its own field, carried onto every invoice, and Odoo converts on posting. No
arithmetic of our own.

**Housekeeping on a phone.** A scoped *My Rooms* action over the same kanban,
with the room number readable at arm's length and buttons hittable one-handed
off a trolley. Deliberately not a second screen: a second implementation of the
checklist would be a second thing to keep correct.

## 5. Deliberate non-goals

Listed so nobody assumes they were forgotten.

**Channel-manager booking APIs** (Booking.com, Agoda, Expedia). Availability is
covered by iCal above. Pulling *reservations* over their REST APIs needs a
signed contract, a property ID and production credentials from each one — none
of which can be obtained from a development machine. The `hotel.ical.channel`
model is shaped so a real API becomes another `direction` rather than a rewrite.

**Door-lock encoding.** Driver hook implemented, no vendor SDK. Needs the actual
encoder on the actual network; see §4b.

**Rate and restriction push to channels.** iCal cannot express a rate, a minimum
stay or a closed-to-arrival flag. Doing it properly means a channel manager
account, so it belongs with the item above.

**Payment-gateway-specific work** (bKash, Nagad). The deposit flow runs through
Odoo's generic `payment` framework, so any provider module the client installs
works without changes here. A bKash-specific `payment.provider` is its own
module and its own credentials.

**Revenue management / dynamic pricing.** The rate engine resolves a price per
night from configured plans. Deciding *what* that price should be from demand
signals is a different product.
