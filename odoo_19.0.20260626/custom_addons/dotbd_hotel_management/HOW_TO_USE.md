# How to Use — Hotel & Resort Management

A day-to-day guide for staff. For architecture and internals see `PLAN.md`;
for the requirement-to-code map see `TASKS.md`; for the Odoo 19.5 API notes
see `AGENTS.md`.

## 1. Install and open

Install the module (**Apps → Hotel & Resort Management**), then open the
**Hotel** app from the main menu. Everything in this guide lives under that
one app.

If this is a fresh database, install with demo data (`--with-demo` or tick
"Load demonstration data" on the database-creation screen) to get a sample
property, rooms, seasons, a package and a couple of bookings to explore
before you enter real data.

## 2. Set yourself up first (as Administrator)

1. **Hotel → Configuration → Properties**: create your property (or edit the
   demo one). Set its currency here if it differs from the company currency —
   `is_foreign_currency` drives price display across the module.
2. **Hotel → Configuration → Floors / Room Types / Rooms**: build the
   physical inventory. A room type carries the bed mix, base capacity and
   photos; a room belongs to a floor and a room type.
3. **Hotel → Pricing → Seasons**: define date ranges plus a weekday mask
   (e.g. a "Weekend" season that only applies Fri–Sat). **Rate Plans** attach
   a price (fixed or % off rack rate) to a season with a priority and minimum
   stay — the highest-priority matching plan wins per night.
4. **Hotel → Pricing → Packages**: each package line has a day rule (e.g.
   "breakfast from night 2"), so a stay only picks up complimentary items
   once the rule is satisfied.
5. **Settings → Users**: assign a Hotel group to each staff member (see §7).
   For front-desk users, set their **discount ceiling** on the user form —
   this is enforced server-side, not just hidden in the UI.

## 3. Taking a booking (Front Desk)

**Hotel → Front Desk → Bookings → New**

1. Pick the property, then search availability by date range — the search
   respects existing bookings and any room blocks (maintenance, owner-use).
2. Add one or more room lines. Each line is one room for one date range, so a
   guest who changes rooms mid-stay is just a second line, not a rebooking.
3. Add extra adults/children if the room's base capacity is exceeded —
   extra-adult and child pricing apply automatically per the child policy.
4. Attach a package if the guest bought one; complimentary entitlements
   appear on **Hotel → Guest Services → Today's List** once the day rule is
   met, ready to be consumed at POS or by staff.
5. Confirm the booking. A deposit request (40–50%, configurable) can be sent
   through Odoo's standard payment framework from here.
6. Check-in / check-out buttons move the booking through its lifecycle and
   drive room status. **Arrivals Today**, **Departures Today** and **In
   House** are pre-filtered views of the same booking list.

Corporate/group bookings work the same way with multiple guests on the
roster (**Booking Guests** tab); group billing consolidates onto one folio.

## 4. Billing

**Hotel → Billing → Folios**

Every booking has a folio that accumulates room charges, POS charges (see
§5), laundry, transport and facility usage. **All Charges** is a flat list of
every folio line across the property, useful for a quick audit.

- Late checkout is billed as an extra folio line, not a rate override.
- Refunds and cancellations always require manager/accountant approval —
  there is no self-service refund button for front desk.
- Final invoicing hands off to standard Odoo accounting from the folio.

## 5. Point of Sale — charging to a room

Open a POS session as usual. A **Rooms** button sits next to Register/Orders
in the navbar:

1. Click **Rooms** to open the room map/search screen and pick the guest's
   room (search by room number or guest mobile).
2. Add products to the order as normal. Any complimentary entitlement the
   guest is owed for that day (breakfast, a package drink, etc.) is applied
   automatically the moment a matching product line is added — you don't
   have to remember to look it up.
3. At payment, choose **Charge to Room** instead of a payment method — it
   posts the order onto the guest's folio — or take a normal payment if the
   guest is settling directly (laundry, transport and facility services
   support both paths the same way).

## 6. Housekeeping

**Hotel → Housekeeping**

- **My Rooms**: a housekeeper's own assigned rooms with the day's checklist.
- **All Tasks** / **Room Status**: supervisor view across the property.
- **Floor Map**: visual room grid — colour shows ready/dirty/inspected/
  out-of-order status. Completing a checklist flips the room's ready status,
  which front desk sees immediately when assigning a room at check-in.

This screen is touch/mobile-friendly for staff carrying a phone or tablet
room to room.

## 7. Who can do what (security groups)

Groups are additive — give someone only what their job needs:

| Group | Typical role | Can do |
|---|---|---|
| Hotel: Read Only | Auditor | View rooms, bookings, availability — no edits |
| Hotel: Front Desk | Receptionist | Bookings, check-in/out, folios, guest data (discounts capped by their user ceiling) |
| Hotel: Housekeeping | Room attendant | Checklists, room status |
| Hotel: Laundry | Laundry staff | Laundry orders, pay-now or charge-to-room |
| Hotel: Restaurant & Bar | POS staff | Room-charge POS screen, entitlement consumption |
| Hotel: Facilities | Pool/gym/games/parking staff | Facility usage logging |
| Hotel: Transport | Driver desk | Transport requests, driver slips |
| Hotel: Accounting | Accounts | Final invoices, refunds, credit notes |
| Hotel: Manager | Property manager | Everything operational (all of the above) |
| Hotel: Administrator | IT/owner | The above plus properties, rooms, security ceilings, website config |

Assign these on **Settings → Users → [user] → Access Rights**, under the
"Hotel" section.

## 8. Website booking

If the Website app is installed, guests can search availability and book
online. **Hotel → Configuration → Website Fields** controls which guest
fields are required on the booking form per property (e.g. make ID number
mandatory for one property, optional for another). The booking funnel
collects the deposit through the same payment framework used internally.

Guests with an account can see their bookings under **My Account → My
Bookings** (portal). A booking confirmation also includes a calendar (.ics)
link if iCal channels are configured (**Hotel → Configuration → iCal
Channels**) for syncing availability with an external channel manager/OTA.

## 9. Key cards

**Hotel → Services → Key Cards** logs issuance/return against a booking.
There is no real card-encoder hardware integration out of the box — the
issuance flow is complete and there's a single driver hook
(`_encode_card()` in `models/hotel_key_card.py`) to wire in a specific
encoder SDK later if one is added.

## 10. Common troubleshooting

- **A newly added product doesn't get its complimentary discount at POS** —
  make sure the guest's package entitlement's day rule is actually satisfied
  for today (check **Today's List**); entitlements are day-gated by design.
- **Can't see a menu** — check the user's Hotel group; menus and the
  underlying records are access-controlled per §7, not just hidden.
- **Discount above the user's ceiling is rejected** — this is enforced on
  save, not just in the UI; raise the ceiling on the user record if the
  discount is legitimate.
