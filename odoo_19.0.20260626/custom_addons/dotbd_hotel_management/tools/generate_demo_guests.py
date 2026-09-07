"""Regenerate demo/hotel_demo_guests.xml.

Standalone script, not loaded by Odoo — run it with plain `python3` from
anywhere and it writes the fifty-guest demo file next to this one. TODAY
below has to be updated to (roughly) the date the module will actually be
installed on, since every guest's dates are computed relative to it; run it,
then reinstall the module with --with-demo to pick up the new file.
"""
import os
import random
from datetime import date, timedelta

random.seed(11)

TODAY = date(2026, 9, 7)

ROOMS = [
    ("demo_room_001", "demo_rt_villa", 6, 3),
    ("demo_room_101", "demo_rt_hill", 2, 1),
    ("demo_room_102", "demo_rt_hill", 2, 1),
    ("demo_room_103", "demo_rt_hill", 2, 1),
    ("demo_room_104", "demo_rt_sea", 2, 1),
    ("demo_room_105", "demo_rt_sea", 2, 1),
    ("demo_room_106", "demo_rt_sea_balcony", 2, 1),
    ("demo_room_107", "demo_rt_sea_balcony", 2, 1),
    ("demo_room_201", "demo_rt_hill", 2, 1),
    ("demo_room_202", "demo_rt_sea", 2, 1),
    ("demo_room_203", "demo_rt_sea", 2, 1),
    ("demo_room_204", "demo_rt_sea_balcony", 2, 1),
    ("demo_room_205", "demo_rt_sea_balcony", 2, 1),
    ("demo_room_206", "demo_rt_suite", 3, 2),
    ("demo_room_207", "demo_rt_suite", 3, 2),
]

FIRST_NAMES = [
    "Rafiul", "Nusrat", "Imran", "Farzana", "Tanvir", "Shirin", "Mahmud",
    "Rowshan", "Kamal", "Salma", "Anisur", "Jannatul", "Habibur", "Marzia",
    "Shakil", "Nasrin", "Faruk", "Rukhsana", "Zahid", "Taslima", "Emran",
    "Sabrina", "Kamrul", "Afsana", "Rezaul", "Lubna", "Sohel", "Parvin",
    "Rashed", "Shathi", "James", "Olivia", "David", "Emma", "Chen",
    "Aisha", "Mohammed", "Sophia", "Liam", "Priya", "Robiul", "Sumaiya",
    "Faisal", "Nadia", "Arif", "Tahmina", "Jubayer", "Ishrat", "Nayeem", "Popy",
    "Rumana", "Shafiq", "Tania", "Bashir",
]
LAST_NAMES = [
    "Rahman", "Islam", "Ahmed", "Chowdhury", "Hasan", "Akter", "Hossain",
    "Karim", "Uddin", "Sultana", "Alam", "Miah", "Khan", "Begum",
    "Siddique", "Kabir", "Haque", "Reza", "Talukder", "Bhuiyan",
    "Smith", "Johnson", "Wong", "Ali", "Patel",
]
SOURCES = ["phone", "walk_in", "website", "agent", "corporate"]
SOURCE_WEIGHTS = [30, 25, 25, 10, 10]


def guest_name(used):
    while True:
        name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
        if name not in used:
            used.add(name)
            return name


def mobile():
    return f"01{random.choice([7, 8, 9])}{random.randint(10000000, 99999999)}"


def email(name):
    return name.lower().replace(" ", ".") + str(random.randint(1, 999)) + "@example.com"


used_names = set()

# Deterministic per-room timeline in three phases, so every bucket
# (checked_out / checked_in / confirmed / pending / cancelled) is guaranteed
# real, non-overlapping coverage instead of hoping a random spread happens
# to land somewhere useful:
#   1. two finished stays, safely in the past
#   2. for a chosen subset of rooms, one stay deliberately straddling today
#   3. two upcoming stays, safely in the future
CHECKED_IN_ROOMS = set(r[0] for r in random.sample(ROOMS, 9))

bookings = []  # dicts with room_id, rt_id, max_a, max_c, d_from, d_to, force_kind

for room_id, rt_id, max_a, max_c in ROOMS:
    # --- past: four completed stays ---
    cursor = TODAY - timedelta(days=random.randint(55, 60))
    for _ in range(4):
        nights = random.choice([1, 2, 2, 3, 4])
        gap = random.randint(1, 3)
        d_from = cursor + timedelta(days=gap)
        d_to = d_from + timedelta(days=nights)
        if d_to < TODAY:
            bookings.append({
                "room_id": room_id, "rt_id": rt_id, "max_a": max_a, "max_c": max_c,
                "d_from": d_from, "d_to": d_to, "force_kind": "checked_out",
            })
        cursor = d_to

    # --- present: one stay spanning today, for chosen rooms only ---
    if room_id in CHECKED_IN_ROOMS:
        d_from = TODAY - timedelta(days=random.randint(0, 2))
        d_to = TODAY + timedelta(days=random.randint(1, 4))
        bookings.append({
            "room_id": room_id, "rt_id": rt_id, "max_a": max_a, "max_c": max_c,
            "d_from": d_from, "d_to": d_to, "force_kind": "checked_in",
        })
        future_cursor = d_to
    else:
        future_cursor = TODAY + timedelta(days=random.randint(0, 2))

    # --- future: four upcoming stays ---
    cursor = future_cursor
    for _ in range(4):
        nights = random.choice([1, 2, 2, 3, 4, 5])
        gap = random.randint(1, 4)
        d_from = cursor + timedelta(days=gap)
        d_to = d_from + timedelta(days=nights)
        bookings.append({
            "room_id": room_id, "rt_id": rt_id, "max_a": max_a, "max_c": max_c,
            "d_from": d_from, "d_to": d_to, "force_kind": None,
        })
        cursor = d_to

TARGET_COUNT = 100

# Protect every "checked_in" booking, then fill up to TARGET_COUNT from the rest.
forced = [b for b in bookings if b["force_kind"] == "checked_in"]
rest = [b for b in bookings if b["force_kind"] != "checked_in"]
random.shuffle(rest)
bookings = forced + rest[: TARGET_COUNT - len(forced)]
random.shuffle(bookings)

xml_parts = []
xml_parts.append('<?xml version="1.0" encoding="utf-8"?>')
xml_parts.append('<odoo>')
xml_parts.append('    <data>')
xml_parts.append('        <!--')
xml_parts.append('            One hundred guests spread across a real range of dates and states,')
xml_parts.append('            not identical rows with different names. Generated once from a')
xml_parts.append('            script rather than hand-typed: the per-room date bookkeeping (no')
xml_parts.append('            two stays on the same room ever overlap, and a chosen handful of')
xml_parts.append('            rooms deliberately have a stay spanning today) only has to be')
xml_parts.append('            gotten right in one place. See tools/generate_demo_guests.py to')
xml_parts.append('            regenerate with a different guest count or date spread.')
xml_parts.append('        -->')

n_cancelled = 8
n_pending = 12
counters = {"checked_out": 0, "checked_in": 0, "confirmed": 0, "pending_payment": 0, "cancelled": 0}

for i, b in enumerate(bookings):
    d_from, d_to = b["d_from"], b["d_to"]
    room_id, rt_id, max_a, max_c = b["room_id"], b["rt_id"], b["max_a"], b["max_c"]
    adults = random.randint(1, max_a)
    children = random.randint(0, min(max_c, 2)) if random.random() < 0.3 else 0

    if b["force_kind"]:
        kind = b["force_kind"]
    elif d_to <= TODAY:
        kind = "checked_out"
    else:
        if counters["cancelled"] < n_cancelled:
            kind = "cancelled"
        elif counters["pending_payment"] < n_pending:
            kind = "pending_payment"
        else:
            kind = "confirmed"

    counters[kind] += 1
    name = guest_name(used_names)
    xmlid = f"demo_guest_booking_{i + 1:02d}"
    src = random.choices(SOURCES, weights=SOURCE_WEIGHTS)[0]

    arrival_dt = f"{d_from.isoformat()} 14:00:00"
    departure_dt = f"{d_to.isoformat()} 12:00:00"

    xml_parts.append(f'        <record id="{xmlid}" model="hotel.booking">')
    xml_parts.append('            <field name="property_id" ref="demo_property"/>')
    xml_parts.append(f'            <field name="guest_name">{name}</field>')
    xml_parts.append(f'            <field name="guest_mobile">{mobile()}</field>')
    xml_parts.append(f'            <field name="guest_email">{email(name)}</field>')
    xml_parts.append(f'            <field name="booking_source">{src}</field>')
    xml_parts.append(f'            <field name="arrival">{arrival_dt}</field>')
    xml_parts.append(f'            <field name="departure">{departure_dt}</field>')
    xml_parts.append(f'            <field name="adults">{adults}</field>')
    if children:
        xml_parts.append(f'            <field name="children">{children}</field>')
        ages = [random.randint(2, 12) for _ in range(children)]
        age_evals = ", ".join(f"(0, 0, {{'age': {a}}})" for a in ages)
        xml_parts.append(f'            <field name="child_age_ids" eval="[{age_evals}]"/>')
    xml_parts.append('            <field name="line_ids" eval="[(0, 0, {')
    xml_parts.append(f"                'room_type_id': ref('{rt_id}'),")
    xml_parts.append(f"                'room_id': ref('{room_id}'),")
    xml_parts.append(f"                'date_from': '{d_from.isoformat()}',")
    xml_parts.append(f"                'date_to': '{d_to.isoformat()}',")
    xml_parts.append(f"                'adults': {adults},")
    if children:
        xml_parts.append(f"                'children': {children},")
    xml_parts.append('            })]"/>')
    xml_parts.append('        </record>')

    if kind == "checked_out":
        xml_parts.append(f'        <function model="hotel.booking" name="action_confirm" eval="[[ref(\'{xmlid}\')]]"/>')
        xml_parts.append(f'        <function model="hotel.room" name="write" eval="[[ref(\'{room_id}\')], {{\'status\': \'ready\'}}]"/>')
        xml_parts.append(f'        <function model="hotel.booking" name="action_check_in" eval="[[ref(\'{xmlid}\')]]"/>')
        xml_parts.append(f'        <function model="hotel.booking" name="_do_check_out" eval="[[ref(\'{xmlid}\')]]"/>')
    elif kind == "checked_in":
        xml_parts.append(f'        <function model="hotel.booking" name="action_confirm" eval="[[ref(\'{xmlid}\')]]"/>')
        xml_parts.append(f'        <function model="hotel.room" name="write" eval="[[ref(\'{room_id}\')], {{\'status\': \'ready\'}}]"/>')
        xml_parts.append(f'        <function model="hotel.booking" name="action_check_in" eval="[[ref(\'{xmlid}\')]]"/>')
    elif kind == "confirmed":
        xml_parts.append(f'        <function model="hotel.booking" name="action_confirm" eval="[[ref(\'{xmlid}\')]]"/>')
    elif kind == "pending_payment":
        xml_parts.append(f'        <function model="hotel.booking" name="action_request_deposit" eval="[[ref(\'{xmlid}\')]]"/>')
    elif kind == "cancelled":
        xml_parts.append(f'        <function model="hotel.booking" name="action_confirm" eval="[[ref(\'{xmlid}\')]]"/>')
        wiz_xmlid = f"demo_cancel_wiz_{i + 1:02d}"
        xml_parts.append(f'        <record id="{wiz_xmlid}" model="hotel.booking.cancel">')
        xml_parts.append(f'            <field name="booking_id" ref="{xmlid}"/>')
        xml_parts.append('            <field name="reason">guest_request</field>')
        xml_parts.append('            <field name="note">Plans changed.</field>')
        xml_parts.append('            <field name="refund_percent">50.0</field>')
        xml_parts.append('        </record>')
        xml_parts.append(f'        <function model="hotel.booking.cancel" name="action_cancel_booking" eval="[[ref(\'{wiz_xmlid}\')]]"/>')

xml_parts.append('    </data>')
xml_parts.append('</odoo>')

out_path = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    'demo', 'hotel_demo_guests.xml',
)
with open(out_path, 'w') as f:
    f.write('\n'.join(xml_parts) + '\n')

print("Generated", len(bookings), "bookings")
print("Kind counts:", counters)
