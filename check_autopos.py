prop = env['hotel.property'].create({
    'name': 'Real Customer Test Property',
    'code': 'RCT',
})
env.cr.flush()
configs = env['pos.config'].search([('hotel_property_id', '=', prop.id)])
print("RESULT auto-created configs:", len(configs), configs.mapped('name'))
if configs:
    cfg = configs[0]
    print("RESULT hotel_allow_room_charge:", cfg.hotel_allow_room_charge)
    print("RESULT hotel_show_room_screen:", cfg.hotel_show_room_screen)
    print("RESULT charge_to_room in payment methods:", 'Charge to Room' in cfg.payment_method_ids.mapped('name'))
env.cr.rollback()
