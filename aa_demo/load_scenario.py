# Six example employees for Advance Aggregate: punches -> overtime -> payslips.
# Run through 2_load_scenario.sh (odoo shell provides 'env').
admin = env.ref('base.user_admin'); admin.tz = 'America/Jamaica'
# give the admin user the attendance + payroll menus
admin.write({'group_ids': [(4, env.ref('dotbd_hr_zk_attendance_suite.group_attendance_admin').id), (4, env.ref('dotbd_hr_zk_attendance_suite.group_dotbd_payroll_visible').id)]})
if env['hr.employee'].search_count([('name', '=', 'Alicia')]):
    raise SystemExit('Scenario already loaded - run 1_create.sh first for a fresh database.')
from datetime import date, datetime, timedelta
import pytz
TZ = pytz.timezone('America/Jamaica')
co = env.company
cal = env['resource.calendar'].create({'name': 'AAL Mon-Fri 8h', 'tz': 'America/Jamaica', 'company_id': co.id,
    'attendance_ids': [(5,0,0)] + [(0,0,{'name':'D%s'%d,'dayofweek':str(d),'hour_from':8,'hour_to':16,'day_period':'morning'}) for d in range(5)]})
co.resource_calendar_id = cal
env['ir.config_parameter'].sudo().set_param('dotbd_hr_zk_attendance_suite.late_check_in_after', '0')
Loc = env['hr.work.location']
locA = Loc.create({'name':'Quarry A','company_id':co.id,'address_id':co.partner_id.id})
locB = Loc.create({'name':'Site B','company_id':co.id,'address_id':co.partner_id.id})
tmpl = env['dotbd.salary.template'].create({'name':'Contractor','wage_type':'hourly','company_id':co.id,'currency_id':co.currency_id.id,
  'component_ids':[(0,0,{'name':'Overtime','code':'OT','component_type':'earning','calculation_type':'percentage','percentage':150}),
                   (0,0,{'name':'Holiday overtime','code':'HOT','component_type':'earning','calculation_type':'percentage','percentage':200}),
                   (0,0,{'name':'Transport Allowance','code':'TRN','component_type':'allowance','calculation_type':'fixed','fixed_amount':5000}),
                   (0,0,{'name':'Meal Allowance','code':'MEAL','component_type':'allowance','calculation_type':'per_working_day','daily_amount':500}),
                   (0,0,{'name':'NIS','code':'NIS','component_type':'deduction','calculation_type':'percentage','percentage':3})],
  'fine_rule_ids':[(0,0,{'name':'Late Fine','rule_type':'fixed_per_late','amount':300}),
                   (0,0,{'name':'Absent Deduction','rule_type':'per_day_absent','amount':1000})]})
names = ['Alicia','Brian','Carla','Devon','Erica','Fabian']
emps = {}
for n in names:
    e = env['hr.employee'].create({'name':n,'tz':'America/Jamaica','company_id':co.id,'resource_calendar_id':cal.id,
        'work_location_id': (locB if n=='Erica' else locA).id, 'wage':850})
    e.version_id.write({'date_version':date(2026,1,1),'contract_date_start':date(2026,1,1)})
    emps[n]=e
env['dotbd.festive.bonus'].create({'name':'Christmas Bonus','bonus_type':'fixed','fixed_amount':10000,'apply_to':'template','salary_template_ids':[(6,0,tmpl.ids)],'active':True})
env['dotbd.festive.bonus'].create({'name':'Performance Bonus 5%','bonus_type':'percentage_gross','percentage':5,'apply_to':'employee','employee_ids':[(6,0,emps['Alicia'].ids)],'active':True})
wiz = env['dotbd.overtime.setup.wizard'].create({'company_id':co.id,'holiday_preset':'jamaica','holiday_year':2026,
   'template_mode':'existing','template_id':tmpl.id,'employee_ids':[(6,0,[e.id for e in emps.values()])],'recompute_from':date(2026,5,1)})
wiz.location_line_ids.unlink()
wiz.write({'location_line_ids':[(0,0,{'work_location_id':locB.id,'name':'Site B','rate_overtime':1.75,'rate_rest_day':2.0,'rate_holiday':2.5,'hourly_rate':900,'allowance_per_day':500})]})
print('WIZARD holidays:', wiz.holiday_line_ids.mapped(lambda l:(str(l.date),l.name)))
wiz.action_apply()
def punch(emp, d, hours, start=8.0):
    ci = TZ.localize(datetime.combine(d, datetime.min.time()) + timedelta(hours=start)).astimezone(pytz.utc).replace(tzinfo=None)
    return env['hr.attendance'].create({'employee_id':emp.id,'check_in':ci,'check_out':ci+timedelta(hours=hours)})
M1 = date(2026,5,18); M2 = date(2026,5,25)
def week(emp, monday, hours_by_offset, start=None):
    for off, h in hours_by_offset.items():
        punch(emp, monday+timedelta(days=off), h, (start or {}).get(off, 8.0))
week(emps['Alicia'], M1, {0:8,1:8,2:8,3:8,4:8}); week(emps['Alicia'], M2, {1:8,2:8,3:8,4:8})
week(emps['Brian'], M1, {0:10,1:10,2:10,3:10,4:10}); week(emps['Brian'], M2, {1:8,2:8,3:8,4:8})
week(emps['Carla'], M1, {0:8,1:8,2:8,3:8,4:8,5:8}); week(emps['Carla'], M2, {1:8,2:8,3:8,4:8,6:5})
week(emps['Devon'], M1, {0:8,1:8,2:10,3:8,4:8}); week(emps['Devon'], M2, {0:8,1:8,2:8,3:8,4:8})
week(emps['Erica'], M1, {0:10,1:10,2:10,3:10,4:10}); week(emps['Erica'], M2, {0:6,1:8,2:8,3:8,4:8})
week(emps['Fabian'], M1, {0:7.5,1:7.5,2:7.5,3:8,4:8}, {0:8.5,1:8.5,2:8.5}); week(emps['Fabian'], M2, {1:8,2:8,4:8})
# Erica Thursday at Quarry A (manual correction)
env['hr.attendance'].search([('employee_id','=',emps['Erica'].id),('date','=',date(2026,5,21))]).dotbd_work_location_id = locA
OT = env['hr.attendance.overtime.line']
print('PENDING before approval:', OT.search_count([('status','=','to_approve')]))
for l in OT.search([]):
    if l.employee_id == emps['Devon'] and l.dotbd_ot_type == 'overtime':
        l.action_dotbd_refuse()
    elif l.employee_id == emps['Erica'] and l.date == date(2026,5,22):
        l.write({'manual_duration': 1.0}); l.action_dotbd_approve()
    else:
        l.action_dotbd_approve()
print('\nOVERTIME LINES')
for l in OT.search([], order='employee_id, date'):
    print('  %-7s %s %-9s found=%.2f pay=%.2f x%.2f %-8s %-9s' % (l.employee_id.name, l.date, l.dotbd_ot_type, l.duration, l.manual_duration, l.amount_rate, l.dotbd_work_location_id.name, l.status))
for n, e in emps.items():
    sal = env['dotbd.employee.salary'].create({'employee_id':e.id,'template_id':tmpl.id}); sal.action_activate()
    slip = env['dotbd.payslip'].generate_for_employee(e, date(2026,5,18), date(2026,5,31), salary=sal)
    print('\n=== %s | working_days=%s present=%s absent=%s late=%s late_min=%s hol=%s worked=%.1f | REG=%.2f OT=%.2f RD=%.2f HOL=%.2f pending=%.2f' % (
        n, slip.total_working_days, slip.attendance_days, slip.absent_days, slip.late_count, slip.total_late_minutes, slip.public_holiday_count, slip.worked_hours,
        slip.ot_regular_hours, slip.ot_overtime_hours, slip.ot_rest_day_hours, slip.ot_holiday_hours, slip.ot_pending_hours))
    for l in slip.line_ids.sorted(lambda l:(l.line_type!='earning', l.sequence, l.id)):
        print('   %-9s %-34s %-8s %12.2f   %s' % (l.line_type, l.name[:34], l.code or '', l.amount, l.note or ''))
    print('   GROSS %.2f  DEDUCTIONS %.2f  NET %.2f' % (slip.gross_amount, slip.total_deductions, slip.net_amount))
env.cr.commit()
