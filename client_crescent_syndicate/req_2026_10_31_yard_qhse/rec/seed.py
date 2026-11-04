import json, os
env = env(context=dict(env.context, allowed_company_ids=[5], no_mail_to_attendees=True))
env = env(user=2)
co = env.company
co.expense_bill_account_id = env['account.account'].search([('code','=','53300')], limit=1)
vendor = env['res.partner'].search([('name','ilike','PETRO TRADE')], limit=1)
vendor.with_company(5).property_account_payable_id = env['account.account'].search([('code','=','21101')], limit=1)
P = env['product.product']
parts = [P.search([('default_code','=',c)], limit=1) for c in ('10100007','10100035','10100755')]
emps = env['hr.employee'].search([('name','in',['Arsalan Saeed Khan','Muhammad Tahir Kaleem','Syed Azhar Zaidi'])])
for e in emps:
    if not e.work_contact_id.email:
        e.work_contact_id.email = e.name.split()[0].lower() + '@example.com'
loc = env['dev.location'].search([], limit=1)
def meeting(name, yard):
    ev = env['calendar.event'].create({'name':name,'start':'2026-11-02 11:30:00','stop':'2026-11-02 12:30:00','yard_meeting':yard,
        'category':'communication','employee_ids':[(6,0,emps.ids)]})
    ev.state = 'confirm'
    return ev
plan = env['account.analytic.plan'].search([], limit=1) or env['account.analytic.plan'].create({'name':'Cost Centers'})
ana = env['account.analytic.account'].search([('name','=','Yard - Job Cards')], limit=1) or env['account.analytic.account'].create({'name':'Yard - Job Cards','plan_id':plan.id,'company_id':5})
qty = [(100, 878.0), (6, 656.0), (8, 14550.0)]
exp = env['yard.expense'].create({'vendor_id':vendor.id,'price':0,'yard_expense_line_ids':[(0,0,{'product_id':p.id,'qty':q,'price':r}) for p,(q,r) in zip(parts,qty)]})
qe = env['qhsc.expense'].create({'vendor_id':vendor.id,'price':0,'line_ids':[(0,0,{'product_id':parts[0].id,'qty':5,'price':1200.0})]})
used = env['dev.repair.request'].search([('state','!=','done')]).mapped('vehicle_id')
veh = env['fleet.vehicle'].search([('id','not in',used.ids)], limit=1)
partner = env['res.partner'].search([('name','ilike','CRESCENT SYND')], limit=1) or co.partner_id
card = env['dev.repair.request'].create({'desc':'JV-998 Engine Service','phone':'03001234567','customer_id':partner.id,'vehicle_id':veh.id,'team_id':env['crm.team'].search([],limit=1).id,'user_id':2,
    'start_date':'2026-10-30','expected_close_date':'2026-11-07','analytic_account_id':ana.id,
    'product_lines':[(0,0,{'product_id':p.id,'name':p.display_name,'quantity':2,'uom_id':p.uom_id.id,'price':p.standard_price or 500.0}) for p in parts]})
card.onchange_machine() if False else None
out = dict(yard_meeting=meeting('Yard Weekly Meeting', True).id, qhse_meeting=meeting('QHSE Safety Meeting', False).id,
           expense=exp.id, qhse_expense=qe.id, card=card.id, vehicle=veh.id)
env.cr.commit()
open(os.environ['SEED_OUT'],'w').write(json.dumps(out)); print('SEED', out)
