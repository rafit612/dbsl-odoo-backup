def migrate(cr, version):
    # the starter insurance type is covered by CIF/CIP; data files are noupdate, so set it once here
    cr.execute("""
        UPDATE metal_lc_cost_type t SET incoterm_part = 'insurance'
          FROM ir_model_data d
         WHERE d.module = 'dotbd_metal_trade' AND d.name = 'cost_type_insurance'
           AND d.model = 'metal.lc.cost.type' AND d.res_id = t.id AND t.incoterm_part IS NULL
    """)
    # the new "Responsible" was filled by the upgrade user (OdooBot) on existing LCs: give them to their creator
    cr.execute("""
        UPDATE metal_lc SET user_id = create_uid
         WHERE create_uid IS NOT NULL AND (user_id IS NULL OR user_id = 1)
    """)
