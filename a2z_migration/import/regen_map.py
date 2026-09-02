Project = env['project.project'].sudo()
projects = Project.search([])
for proj in projects:
    n = env['product.template'].sudo().search_count([('real_estate_project_id','=',proj.id)])
    if not n:
        continue
    proj.action_generate_schematic_map()
    print('%-34s %5s plots   canvas %s x %s' % (proj.display_name[:34], n,
          proj.map_width, proj.map_height))
env.cr.commit()
print('')
# Do any two schematic cells overlap? That is what made it unreadable.
env.cr.execute("""
    SELECT count(*) FROM product_template
     WHERE map_shape IS NOT NULL AND map_is_schematic = true""")
print('schematic plots: %s' % '{:,}'.format(env.cr.fetchone()[0]))
env.cr.execute("""
    SELECT map_shape, count(*) FROM product_template
     WHERE map_shape IS NOT NULL AND map_is_schematic = true
     GROUP BY 1 HAVING count(*) > 1 ORDER BY 2 DESC LIMIT 5""")
dupes = env.cr.fetchall()
print('cells sharing an identical position: %s   (must be 0)' % len(dupes))
for shape, n in dupes:
    print('   %s x%s' % (shape[:50], n))
