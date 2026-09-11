prop = env.ref('dotbd_hotel_management.demo_property', raise_if_not_found=False)
print("BEFORE demo_property exists:", bool(prop))

wiz = env['hotel.demo.data.wizard'].create({})
print("already_loaded flag:", wiz.already_loaded)
result = wiz.action_load_demo_data()
print("action result:", result)
env.cr.commit()

prop2 = env.ref('dotbd_hotel_management.demo_property', raise_if_not_found=False)
print("AFTER demo_property exists:", bool(prop2), prop2.name if prop2 else None)

rooms = env['hotel.room'].search_count([])
guests = env['hotel.booking'].search_count([])
print("room count:", rooms, "booking count:", guests)

# calling again should refuse
wiz2 = env['hotel.demo.data.wizard'].create({})
print("second call already_loaded flag:", wiz2.already_loaded)
try:
    wiz2.action_load_demo_data()
    print("ERROR: second call did not raise")
except Exception as e:
    print("second call correctly raised:", type(e).__name__, str(e)[:80])
