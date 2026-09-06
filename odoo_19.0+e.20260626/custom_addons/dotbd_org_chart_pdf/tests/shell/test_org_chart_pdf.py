# ══════════════════════════════════════════════════════════════════════════
#  dotbd_org_chart_pdf — full-hierarchy org chart as a server-rendered PDF
#
#  Built against the real shape of the Maryland hierarchy: 711 employees,
#  15 levels deep, up to 23 direct reports on one node, and 15 roots rather
#  than a single CEO. Those numbers drove the design — a pure box chart of
#  that would be metres wide, so the top levels are boxes and the depth
#  continues as an indented tree.
# ══════════════════════════════════════════════════════════════════════════
import io

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

_admin = env['res.users'].search([('login', '=', 'admin')], limit=1)
env = env(user=_admin)
env.user.group_ids = [(4, env.ref('hr.group_hr_manager').id)]

E = env['hr.employee']
Report = env['ir.actions.report'].sudo()
RN = 'dotbd_org_chart_pdf.report_org_chart'

# ── a deliberately awkward hierarchy: several roots, a wide node, a deep chain ──
def mk(name, parent=None, job=None):
    return E.create({'name': name, 'parent_id': parent.id if parent else False,
                     'job_id': job.id if job else False})

env['hr.job'].with_context(active_test=False).search([]).write({'hierarchy_level': 0})
j_ceo = env['hr.job'].create({'name': 'OC Chief Executive', 'hierarchy_level': 1})
j_mgr = env['hr.job'].create({'name': 'OC Manager', 'hierarchy_level': 5})
j_team = env['hr.job'].create({'name': 'OC Team Member', 'hierarchy_level': 9})

ceo = mk('OC CEO', None, j_ceo)
managers = [mk('OC Manager %d' % i, ceo, j_mgr) for i in range(3)]
team = []
for m in managers:
    team += [mk('OC Member %s-%d' % (m.name[-1], k), m, j_team) for k in range(4)]
# a deep chain hanging off the first team member, to exercise depth
deep_parent = team[0]
for d in range(8):
    deep_parent = mk('OC Deep %d' % d, deep_parent, j_team)
# a second root, because real data has many
other_root = mk('OC Second Root', None, j_ceo)
mk('OC Second Child', other_root, j_team)
print('   fixture: 1 CEO, 3 managers, %d team, an 8-deep chain, 2 roots' % len(team))

# ══════ 1. the tree is built in Python, not by a JS widget ══════
forest, cycles, unreachable = E._org_chart_tree()
assert forest, 'no roots found'
assert not cycles
roots = [n['employee'].name for n in forest]
assert 'OC CEO' in roots and 'OC Second Root' in roots
ok('the hierarchy is assembled server-side and returns ALL roots (%d here) — it does '
   'not assume a single CEO, which real data does not have' % len(forest))

ceo_node = [n for n in forest if n['employee'] == ceo][0]
assert len(ceo_node['children']) == 3, len(ceo_node['children'])
assert ceo_node['descendants'] == 3 + len(team) + 8, ceo_node['descendants']
ok('CEO -> Managers -> Teams is a real parent/child structure: 3 managers and %d '
   'people beneath in total' % ceo_node['descendants'])

flat = E._org_chart_flatten(forest)
assert max(n['depth'] for n in flat) >= 10
ok('the recursive walk reaches the full depth of the chain (%d levels)'
   % (max(n['depth'] for n in flat) + 1))

# ══════ 2. a manager loop cannot hide people or hang the report ══════
# A -> B -> A means NEITHER has an empty Manager, so neither is a root and
# neither is reachable from the top: without this check they would silently
# vanish from the chart rather than being reported.
a = mk('OC Cycle A'); b = mk('OC Cycle B', a)
a.write({'parent_id': b.id})
forest2, cycles2, unreachable2 = E._org_chart_tree()
assert b in unreachable2 and a in unreachable2, unreachable2.mapped('name')
ok('employees stuck in a manager loop are reported as MISSING from the chart (%s) '
   'instead of disappearing without trace'
   % ', '.join(unreachable2.mapped('name')[:2]))

# Selecting EVERY employee and printing must still give a hierarchy, not 700
# roots side by side — the top-most of the selection are used as the roots.
all_ids = E.search([]).ids
tops = E._org_chart_roots(root_ids=all_ids)
assert ceo in tops and managers[0] not in tops, tops.mapped('name')[:6]
ok('selecting every employee and pressing Print still yields a TREE: only the '
   'top-most of the selection become roots (%d of %d), not one root per person'
   % (len(tops), len(all_ids)))

warn_html = Report._render_qweb_html(RN, all_ids, data={})[0].decode()
assert 'are missing from' in warn_html and 'OC Cycle A' in warn_html
ok('the PDF prints that warning on the page, naming who to fix, so a broken chart '
   'cannot be mistaken for a complete one')

# A loop hanging BELOW a real root must also not recurse for ever.
deep_a = mk('OC Loop Child', ceo)
deep_b = mk('OC Loop Grandchild', deep_a)
deep_a.write({'parent_id': deep_b.id})
forest3, cycles3, _u3 = E._org_chart_tree()
assert isinstance(forest3, list)
ok('and a loop further down the tree still terminates — the walk carries the ids it '
   'has already seen on each branch')
deep_a.write({'parent_id': ceo.id})
a.write({'parent_id': False}); b.write({'parent_id': False})

# ══════ 3. the PDF renders, on paper, with no JavaScript ══════
pdf, ctype = Report._render_qweb_pdf(RN, E.search([]).ids, data={})
assert ctype == 'pdf' and pdf[:4] == b'%PDF', (ctype, pdf[:20])
ok('renders a real PDF (%d KB) — wkhtmltopdf runs no Odoo JS, so nothing depends on '
   'the lazy-loaded org-chart widget' % (len(pdf) // 1024))

action = env.ref('dotbd_org_chart_pdf.action_report_org_chart')
paper = action.paperformat_id
assert paper.format in ('A4', 'Letter') and paper.orientation == 'Landscape'
ok('paper format is %s %s — sized for standard paper, not an arbitrary canvas'
   % (paper.format, paper.orientation))

# ══════ 4. content checks on the rendered HTML ══════
html = Report._render_qweb_html(RN, E.search([]).ids, data={})[0].decode()
assert 'OC CEO' in html and 'OC Manager 0' in html and 'OC Member 0-0' in html
ok('the chart contains the CEO, the managers and the team members beneath them')

assert 'Teams in Detail' in html
assert 'OC Deep 7' in html, 'the deep chain never made it into the document'
ok('levels past the box chart are printed as indented trees, so the 8-deep chain '
   'still appears instead of running off the page')

assert 'oc-node lvl0' in html and 'oc-node lvl1' in html
ok('levels are visually distinct (lvl0/lvl1/lvl2 styling) so the structure reads as '
   'a chart rather than a list')

# ══════ 5. a subtree — one employee and everyone below ══════
sub = Report._render_qweb_html(RN, managers[0].ids,
                               data={'root_ids': managers[0].ids})[0].decode()
assert 'OC Manager 0' in sub
assert 'OC Member 1-0' not in sub, 'another manager\'s team leaked into the subtree'
ok('printing from one employee gives only them and their own team — another '
   'manager\'s people are not included')

# ══════ 6. upline — the chain ABOVE somebody ══════
up = Report._render_qweb_html(RN, team[0].ids,
                             data={'root_ids': team[0].ids, 'direction': 'up'})[0].decode()
assert 'Reporting line above' in up
assert 'OC CEO' in up and 'OC Manager 0' in up and team[0].name in up
assert 'OC Member 0-1' not in up, 'the downline leaked into an upline-only print'
ok('an upline print shows the manager chain above the person (CEO -> Manager -> them) '
   'and nothing from below')

both = Report._render_qweb_html(RN, managers[0].ids,
                                data={'root_ids': managers[0].ids, 'direction': 'both'})[0].decode()
assert 'Reporting line above' in both and 'OC Member 0-0' in both
ok('"both" prints the upline AND the team in one document')

top_up = Report._render_qweb_html(RN, ceo.ids,
                                  data={'root_ids': ceo.ids, 'direction': 'up'})[0].decode()
assert 'Already at the top' in top_up
ok('asking for the upline of somebody at the top says so rather than printing an '
   'empty page')

chain = E._org_chart_upline(team[0])
assert chain and chain[0] == ceo, chain.mapped('name')
assert chain.mapped('name') == ['OC CEO', 'OC Manager 0'], chain.mapped('name')
ok('the upline comes back as an ordered recordset, top-most first (%s), so it can be '
   'used like any other Odoo collection' % ' -> '.join(chain.mapped('name')))

# ══════ 7. depth limit reports what it hides ══════
limited = Report._render_qweb_html(RN, E.search([]).ids,
                                   data={'max_depth': 2, 'box_levels': 2})[0].decode()
assert 'not shown' in limited
ok('a depth limit marks the branches it truncated ("+N not shown") so a partial '
   'chart never looks complete')

# ══════ 8. the entry points the user asked for ══════
wiz = env['org.chart.wizard'].create({'direction': 'down', 'box_levels': 3})
act = wiz.action_print()
# On a company with no report layout configured, Odoo wraps every report action
# in its document-layout configurator first — standard framework behaviour, and
# a one-off nudge for the admin, so accept either shape here.
report_act = act
if act.get('type') == 'ir.actions.act_window':
    report_act = act.get('context', {}).get('report_action', {})
assert report_act.get('type') == 'ir.actions.report', act.get('type')
assert report_act.get('report_name') == RN, report_act.get('report_name')
ok('the "Print Full Org Chart" wizard returns the org-chart report action')

menu = env.ref('dotbd_org_chart_pdf.menu_org_chart_pdf')
assert menu.action.id == env.ref('dotbd_org_chart_pdf.action_org_chart_wizard').id
print('   menu path:', menu.complete_name)
ok('it is reachable as a submenu inside the Employees app')

form = env.ref('dotbd_org_chart_pdf.view_employee_form_org_chart').arch_db
assert 'action_print_org_chart' in form
btn = managers[0].action_print_org_chart()
btn_report = btn if btn.get('type') == 'ir.actions.report' else \
    btn.get('context', {}).get('report_action', {})
assert btn_report.get('report_name') == RN, btn.get('type')
ok('and there is a "Print Org Chart" button on the employee form for that person\'s '
   'own team')

# ══════ 9. guards ══════
from odoo.exceptions import UserError
try:
    env['org.chart.wizard'].create({'direction': 'up'}).action_print()
    raise AssertionError('upline with no employee should be refused')
except UserError as e:
    assert 'Start From' in str(e), str(e)[:120]
ok('asking for an upline without naming an employee explains what is missing')

try:
    env['org.chart.wizard'].create({'max_depth': 1, 'box_levels': 3}).action_print()
    raise AssertionError('inconsistent depth/box settings should be refused')
except UserError as e:
    assert 'cannot be less than' in str(e), str(e)[:120]
ok('a depth limit smaller than the box levels is refused instead of silently cutting '
   'the box chart in half')

print()
print('=== ORG CHART PDF: %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
