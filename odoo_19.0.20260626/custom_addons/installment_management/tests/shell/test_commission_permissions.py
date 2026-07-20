env = env  # noqa
ICP = env['ir.config_parameter'].sudo()
ICP.set_param('installment_management.enable_hierarchical', 'True')
ICP.set_param('installment_management.enable_auto_commission', 'True')

install_pt = env['installment.payment.type'].search([('code', '=', 'INSTALL')], limit=1)
job = env['hr.job'].create({'name': 'REPRO3 Sales'})
seller = env['hr.employee'].create({'name': 'REPRO3 Seller', 'job_id': job.id, 'enable_commission': True})
env['designation.commission.rule'].create({
    'designation_level_id': job.id,
    'commission_line_ids': [(0, 0, {'payment_type_id': install_pt.id, 'rate_type': 'percent', 'rate': 2.0})],
})
partner = env['res.partner'].create({'name': 'REPRO3 Customer', 'company_type': 'person',
                                     'phone': '+8801711000555', 'street': 'REPRO3 St'})
tmpl = env['product.template'].create({'name': 'REPRO3 Plot', 'is_installment_product': True, 'list_price': 300000.0})
plan = env['installment.plan'].create({
    'partner_id': partner.id, 'employee_id': seller.id,
    'installment_months': 6,
    'product_line_ids': [(0, 0, {'product_id': tmpl.product_variant_id.id, 'quantity': 1, 'price_unit': 300000.0})],
})
plan.action_confirm()
sched = plan.installment_schedule_ids.sorted('installment_number')[:1]
sched.action_create_invoice()
invoice = sched.invoice_id
invoice.action_post()

# Create a NON-manager internal user (typical accounts staff) with Invoicing rights
nonmgr = env['res.users'].create({
    'name': 'REPRO3 NonManager', 'login': 'repro3_nonmgr@example.com',
    'group_ids': [(6, 0, [
        env.ref('base.group_user').id,
        env.ref('installment_management.group_installment_user').id,
        env.ref('account.group_account_invoice').id,
    ])],
})
print('nonmgr has manager group:', nonmgr.has_group('installment_management.group_installment_manager'))
print('nonmgr has user group:', nonmgr.has_group('installment_management.group_installment_user'))

invoice_as_nonmgr = invoice.with_user(nonmgr)
payment_register = env['account.payment.register'].with_user(nonmgr).with_context(
    active_model='account.move', active_ids=invoice_as_nonmgr.ids
).create({})
payment_register.action_create_payments()
invoice.invalidate_recordset()
print('payment_state as recorded by non-manager:', invoice.payment_state)

comms = env['commission.record'].search([('invoice_id', '=', invoice.id)])
print('commission records for this invoice:', len(comms))
for c in comms:
    print('  ', c.name, c.state, c.commission_amount, c.employee_id.name)

env.cr.rollback()
print('=== DONE ===')
