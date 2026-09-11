cfg = env.ref('dotbd_hotel_management.demo_pos_restaurant', raise_if_not_found=False)
if cfg:
    for pm in cfg.payment_method_ids:
        print(pm.id, pm.name, pm.type, pm.journal_id.name if pm.journal_id else None)
else:
    print("demo_pos_restaurant not found")
