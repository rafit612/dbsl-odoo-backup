import json, os
env = env(context=dict(env.context, allowed_company_ids=[5])); env = env(user=2)
A=env['account.account']; exp53=A.search([('code','=','53300')],limit=1); st=A.search([('account_type','=','asset_current')],limit=1)
P=env['product.product']; p1=P.search([('default_code','=','10100007')],limit=1)
p1.categ_id.with_company(5).write({'property_account_expense_categ_id':exp53.id,'property_account_income_categ_id':False,'property_stock_valuation_account_id':st.id})
p1.with_company(5).write({'property_account_income_id':False,'property_account_expense_id':exp53.id})
card=env['dev.repair.request'].search([('analytic_account_id','!=',False),('state','not in',('done','cancel'))],limit=1,order='id desc')
env.cr.commit(); json.dump(dict(card=card.name), open(os.environ['SEED_OUT'],'w')); print('SEED',card.name)
