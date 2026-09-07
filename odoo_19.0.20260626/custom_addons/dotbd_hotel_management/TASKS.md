# TASKS.md — requirement traceability

Every numbered point from the client brief, mapped to the model / file that satisfies it.
The client's own numbering is kept verbatim (including its duplicates and jumps) so the
brief can be read side by side with this table.

| # | Client requirement (paraphrased) | Where it lives | Phase |
|---|---|---|---|
| 1 | Room booking | `hotel.booking`, `hotel.booking.line` | 3 |
| 2 | Pick dates → see available rooms → book on website → pay → locked | `hotel.room._get_available()`, `/hotel/availability`, `/hotel/book`, state `pending_payment` → `confirmed` | 3, 7 |
| 3 | Transport, restaurant, laundry, parking services | `hotel.transport.request`, POS bridge, `hotel.laundry.order`, `hotel.facility.usage` (parking as a facility) | 5, 6 |
| 4 | Configurable check-in / check-out time | `hotel.property.checkin_time` / `.checkout_time` | 1 |
| 5 | Room capacity; extra adults charged **or waived** | `hotel.room.type.base_adults` / `.max_adults` / `.extra_adult_price`; `hotel.booking.line.extra_adults` + `waive_extra_adult` | 1, 3 |
| 6 | On/off season rates, weekly off days, public holidays | `hotel.season`, `hotel.season.line`, `hotel.public.holiday`, `hotel.rate.plan` | 2 |
| 7 | Swimming pool, gym, indoor games, other charges | `hotel.amenity` (chargeable) + `hotel.facility.usage` | 1, 5 |
| 8 | Packages: complimentary breakfast next day, dinner, free pickup/drop, 1 h free pool, transport around | `hotel.package`, `hotel.package.line` (`qty_basis`, `day_rule`, `discount_percent`, `free_hours`) | 2 |
| 9 | Resort ride, restaurant discount | `hotel.package.line` with `discount_percent` < 100 on ride/restaurant products | 2 |
| 10 | Breakfast from 2nd day + checkout day; the door list; child under age free | `hotel.package.line.day_rule`, `hotel.entitlement` (per guest per date), `hotel.child.policy` | 2, 3 |
| 11 | POS room map; click room → complimentary → 100 % discount; online food order asks room number | POS **Room Screen** (`pos_pages`), `pos.order.hotel_room_id`, `pos.order.line.hotel_entitlement_id` | 6 |
| 12 | Late checkout charged hourly / half day; laundry + bills handed together | `hotel.booking._apply_late_checkout()`, `hotel.property.late_checkout_mode`, one `hotel.folio` sweep | 4 |
| 13 | Website takes 40–50 % to confirm, rest on arrival, admin-configurable | `hotel.property.deposit_percent`, `hotel.booking.deposit_amount` / `.balance_due`, `/payment/pay` | 4, 7 |
| 14 | Restaurant bill added to room/guest; POS "add to room bill"; find guest by mobile; room number on kitchen ticket; can be disabled | `pos.config.hotel_allow_room_charge`, Room Screen guest lookup, prep-ticket patch | 6 |
| 15 | Laundry staff access; pay now or add to bill; invoice linked | `group_hotel_laundry`, `hotel.laundry.order.action_pay_now()` / `.action_charge_to_room()`, `hotel.folio.line.invoice_id` | 5 |
| 16 | In-room kit checklist → housekeeping → room ready; manual override; reserved/occupied rooms hidden online; desk can still book | `hotel.kit`, `hotel.kit.item`, `hotel.housekeeping.task`, `hotel.room.status`, `action_force_ready()` | 5 |
| 17 | Guest cancels with mobile/email → pending → admin cancels with refund % | `/hotel/cancel`, state `cancel_requested`, `hotel.booking.cancel` wizard, `refund_percent` → credit note | 4, 7 |
| 18 | Package = per-night room + 60 % off-season discount + complimentary breakfast | `hotel.rate.plan.discount_percent` + `hotel.package` bundled on `hotel.booking.line` | 2 |
| 19 | Room max / min capacity | `hotel.room.type.base_adults`, `.max_adults`, `.max_children`, `.max_occupancy` | 1 |
| 20 | Bed count and types, room totals, has-pool etc.; website photos + video | `hotel.bed.type`, `hotel.room.type.bed`, `hotel.amenity`, `image_ids`, `video_url` | 1 |
| 21 | Lost key charge — instant or on the bill | `hotel.lost.item.charge` with both settlement buttons | 5 |
| 22 | Every service bill and the final bill create linked invoices | `hotel.folio.line.invoice_id` / `.invoice_line_id`, `action_create_final_invoice()` | 4 |
| 23a | Some rooms permanently reserved, released for special occasions | `hotel.room.block` (`reason='permanent_reserved'`) + `exception_ids` unblock windows | 3 |
| 23b | Phone-booking flow end to end; dashboard (active guests, arrivals, checked-in, checked-out, earned, payable, receivable) | `booking_source='phone'`, deposit + confirm buttons, **OWL dashboard** | 4, 8 |
| 24 | Corporate groups — 50 guests, company account, guest list, many rooms | `hotel.booking.is_group_booking`, `corporate_partner_id`, many `hotel.booking.line`s, `hotel.booking.guest` roster | 3 |
| 25 | Seminar room and hallway fees | `hotel.venue`, `hotel.venue.booking` | 1, 5 |
| 26 | Admin/front desk build packages; advance % per package | `hotel.package` (+ `deposit_percent` override), `group_hotel_front_desk` write access | 2 |
| 27a | Three restaurants — settings pick which appear in the room-charge list | `pos.config.hotel_allow_room_charge` per shop | 6 |
| 27b (=47) | Everything is an inventory product with cost/sale price; room as service product | `product_id` on room type, amenity, laundry service, venue, kit item | 1 |
| 28 | Same guest, different room on different nights | one `hotel.booking.line` per room per date range | 3 |
| 29 | Website asks different fields per resort — admin declares mandatory | `hotel.website.field` (`visible`, `required`) driving the booking form | 7 |
| 30 | Role permissions: admin, manager, front desk, laundry, restaurant, shop, bar, pool, gym; admin can add extra | 10 additive groups + `ir.access` rows; extra rights granted per user in the normal Odoo way | 1 |
| 31 | Individual invoices linked to guest + room; search by room or mobile; final invoice lists paid + unpaid + total | `hotel.folio.line` (`room_id`, `guest_id`, `payment_state`), folio search views, Folio report | 4, 8 |
| 32 | Talks to fleet, POS, restaurant, activity, calendar, website, accounting | `depends` on `account`, `product`, `stock`, `point_of_sale`, `fleet`, `website`, `payment`, `mail` | 1, 6, 7 |
| 33 | Floor number | `hotel.floor.number`, `hotel.room.floor_id` | 1 |
| 34 | Balcony / washroom per room | `hotel.room.has_balcony`, `.has_washroom` | 1 |
| 45 | Discount ceilings per user; discount per line or global; VAT/tax on rooms and services | `res.users.hotel_max_discount_percent` enforced by `hotel.discount.mixin` on create/write (**not** a constraint — see PLAN §4a), line `discount` + booking `global_discount`, `tax_ids` everywhere | 4 |
| 46 | Laundry catalogue with rates, per piece or whole lot | `hotel.laundry.service.rate_mode` (`per_piece` / `per_kg` / `per_lot`) | 5 |

## Second pass additions

| # | Client requirement | Where it lives |
|---|---|---|
| 11 | Room map (POS floor-map equivalent) | `hotel.room.map_x/map_y` in the floor's coordinate space, `hotel.floor.plan_image`, OWL **Floor Map** (`static/src/js/room_map/`) with drag-to-arrange behind an explicit toggle; the POS Room Screen reads the same coordinates |
| 21 | Lost key charge | `hotel.key.card.action_mark_lost()` raises a `hotel.lost.item.charge` linked back to the card, so the charge on the bill is traceable to a specific card |
| 22 | Everything linked to invoices | plus per-property currency: `hotel.property.currency_id` is carried onto the deposit, folio, service and refund invoices |
| 31 | Guest can see their own record | `/my/bookings` for a signed-in customer and a tokened link for one without an account, showing the stay, the inclusions and the bill |
| 32 | Connected to other modules | plus `portal`, and availability exchange with external channels over iCal |
| — | Sold on another channel must not be resold here | `hotel.ical.channel` export (our booked nights) and import (their reservations become `hotel.room.block`) |
| — | Housekeeping works off a trolley | scoped **My Rooms** action, phone-sized targets |

## Cross-cutting

| Concern | Decision |
|---|---|
| Multi-property | `hotel.property` on every operational model; the client's own vendor runs two resorts on one brand |
| Multi-company | one global `ir.access` restriction per model on `company_id` |
| Odoo 19.5 security | `security/ir.access.csv` — `ir.rule` and `ir.model.access` no longer exist |
| Money | never a bare float — always `product_id` + `account.move` |
| Per-night pricing | `hotel.booking.line.night` rows, so `6000 + 5000 = 11000` is auditable |
| Verification | automated tests plus **real-browser tours** of the website funnel and the POS room screen — the only way to test OWL `t-inherit`, which is applied client side |
