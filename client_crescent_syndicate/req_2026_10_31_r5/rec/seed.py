import json, os
env = env(context=dict(env.context, allowed_company_ids=[5], no_mail_to_attendees=True)); env = env(user=2)
P = env['product.product']
parts = [P.search([('default_code','=',c)], limit=1) for c in ('10100007','10100035')]
plan = env['account.analytic.plan'].search([], limit=1)
ana = env['account.analytic.account'].search([('name','=','Yard - Job Cards')], limit=1) or env['account.analytic.account'].create({'name':'Yard - Job Cards','plan_id':plan.id,'company_id':5})
used = env['dev.repair.request'].search([('state','!=','done')]).mapped('product_id')
veh = env['fleet.vehicle'].search([('model_id','not in',used.ids)], limit=1)
card = env['dev.repair.request'].create({'desc':'Part request demo','phone':'03001234567','customer_id':env.company.partner_id.id,'vehicle_id':veh.id,
  'team_id':env['crm.team'].search([],limit=1).id,'user_id':2,'start_date':'2026-10-30','expected_close_date':'2026-11-07','analytic_account_id':ana.id})
emp = env['hr.employee'].search([('company_id','=',5)], limit=1)
req = env['purchase.request'].create({'employee_id':emp.id,'date':'2026-10-31','repair_request_id':card.id,'vehicle_id':veh.id,
  'product_ids':[(0,0,{'product_id':p.id,'description':p.name,'quantity':5,'uom_id':p.uom_id.id}) for p in parts]})
req.state='approved'
env.company.expense_bill_account_id = env['account.account'].search([('code','=','53300')], limit=1)
vendor = env['res.partner'].search([('name','ilike','PETRO TRADE')], limit=1)
vendor.with_company(5).property_account_payable_id = env['account.account'].search([('code','=','21101')], limit=1)
exp = env['yard.expense'].create({'vendor_id':vendor.id,'price':0,'yard_expense_line_ids':[(0,0,{'product_id':parts[0].id,'qty':10,'price':878.0}),(0,0,{'product_id':parts[1].id,'qty':6,'price':656.0})]})
env.cr.commit()
json.dump(dict(card=card.id, card_name=card.name, request=req.id, expense=exp.id), open(os.environ['SEED_OUT'],'w')); print('SEED', card.name, req.name)
