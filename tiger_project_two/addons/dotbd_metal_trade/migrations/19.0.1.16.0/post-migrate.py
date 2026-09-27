def migrate(cr, version):
    # bank charges, amendment fees and the LC premium are bank fees, booked as expenses, not goods cost
    # (the client's accountant, 2026-09-24). The data file is noupdate: change the starter types once here.
    cr.execute("""
        UPDATE metal_lc_cost_type t SET capitalize = FALSE
          FROM ir_model_data d
         WHERE d.module = 'dotbd_metal_trade' AND d.model = 'metal.lc.cost.type' AND d.res_id = t.id
           AND d.name IN ('cost_type_bank_charge', 'cost_type_amendment', 'cost_type_premium')
    """)
