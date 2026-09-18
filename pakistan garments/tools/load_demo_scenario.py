"""Load demo data from the command line (same as Garments > Configuration > Load Demo Data).

    ../venv/bin/python -m odoo shell -c ../odoo.conf -d <db> [--db_port ... --addons-path ...] \
        < "<pakistan garments>/tools/load_demo_scenario.py"

Edit OPTIONS below to change what is loaded. Test or training databases only.
"""
OPTIONS = {
    'order_count': 9,               # orders, spread over the 9 stages
    'stage_mode': 'mixed',          # or 'same' with target_stage
    'target_stage': 'released',
    'include_polo': True, 'include_tshirt': True, 'include_hoodie': True,
    'colours_per_order': 2,
    'pieces_per_size': 100,
    'knitting_mode': 'mixed',       # 'subcontract' / 'inhouse' / 'mixed'
    'export_orders': True,
    'with_rejections': True,
    'with_delays': True,
    'set_loss_formula': True,
    'create_demo_users': True,      # garment.user / .planner / .manager / .costing / .override, password demo
    'confirm_test_database': True,
}

env = env  # noqa: F821  (provided by odoo shell)
wizard = env['garment.demo.wizard'].create(OPTIONS)
print(wizard.stage_preview)
result = wizard.action_load()
env.cr.commit()
print(result['params']['message'])
