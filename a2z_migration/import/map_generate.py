# -*- coding: utf-8 -*-
"""Lay out every real-estate project's plots on the map (run on demand).

Calls project.project.action_generate_schematic_map(), which places each plot
by block -> road -> plot number. These are DIAGRAM positions: the order and
grouping are true, the boundaries are not. It never overwrites a shape that was
traced from the survey plan.
"""
import os

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

Project = env['project.project'].sudo()
Product = env['product.template'].sudo()

projects = Project.search([('is_real_estate', '=', True)])
if not projects:
    projects = Project.search([])
print('projects to lay out: %s' % len(projects))

total = 0
for project in projects:
    count = Product.search_count([('real_estate_project_id', '=', project.id)])
    if not count:
        continue
    project.action_generate_schematic_map()
    shaped = Product.search_count([('real_estate_project_id', '=', project.id),
                                   ('map_shape', '!=', False)])
    total += shaped
    print('   %-34s %6s plots -> %6s shaped   canvas %sx%s'
          % (project.display_name[:34], '{:,}'.format(count),
             '{:,}'.format(shaped), project.map_width, project.map_height))

print('')
print('   %-34s %6s' % ('plots with a shape, all projects', '{:,}'.format(total)))
print('   %-34s %6s' % ('still unshaped',
                        '{:,}'.format(Product.search_count(
                            [('real_estate_project_id', '!=', False),
                             ('map_shape', '=', False)]))))

if DRY:
    env.cr.rollback()
    print('ROLLED BACK')
else:
    env.cr.commit()
    print('COMMITTED')
