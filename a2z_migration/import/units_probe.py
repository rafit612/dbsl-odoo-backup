P = env['project.project'].sudo().search([('is_real_estate','=',True)])
print('%-34s %8s %8s %14s' % ('project', 'units', 'sold', 'capital_target'))
for p in P:
    print('%-34s %8s %8s %14s' % (p.display_name[:34], p.total_units,
          getattr(p, 'units_sold', 'n/a'), getattr(p, 'capital_target', 'n/a')))
print('')
# what the products say
Prod = env['product.template'].sudo()
for p in P:
    n = Prod.search_count([('real_estate_project_id','=',p.id)])
    sold = Prod.search_count([('real_estate_project_id','=',p.id),('re_is_sold','=',True)]) \
           if 're_is_sold' in Prod._fields else 'no re_is_sold field'
    print('%-34s products %5s   flagged sold %s' % (p.display_name[:34], n, sold))
