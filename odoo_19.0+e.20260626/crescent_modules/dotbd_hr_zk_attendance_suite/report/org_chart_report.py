# -*- coding: utf-8 -*-

from odoo import api, models


class OrgChartReport(models.AbstractModel):
    """Rendering context for the org-chart PDF.

    The hierarchy is assembled here, in Python, and handed to QWeb as plain
    nested dicts. QWeb then only walks what it is given — no ORM traversal per
    node inside the template, which on a 711-employee tree is the difference
    between one query and hundreds.
    """
    _name = 'report.dotbd_hr_zk_attendance_suite.report_org_chart'
    _description = 'Organization Chart PDF'

    # How many levels are drawn as a classic box chart before the layout
    # switches to an indented tree. Three fits "CEO -> Managers -> Teams"
    # across a landscape A4; beyond that a box chart stops fitting on paper at
    # all (this hierarchy is 15 levels deep with up to 23 reports on a node).
    DEFAULT_BOX_LEVELS = 3

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        Employee = self.env['hr.employee'].sudo()

        root_ids = data.get('root_ids') or (list(docids) if docids else None)
        max_depth = int(data.get('max_depth') or 0)
        include_inactive = bool(data.get('include_inactive'))
        box_levels = int(data.get('box_levels') or self.DEFAULT_BOX_LEVELS)
        show_job = data.get('show_job', True)
        show_contact = bool(data.get('show_contact'))

        show_department = data.get('show_department', True)
        show_location = data.get('show_location', True)
        chart_by = data.get('chart_by') or 'employee'
        common = {
            'doc_ids': docids,
            'doc_model': 'hr.employee',
            'box_levels': box_levels,
            'show_job': show_job,
            'show_contact': show_contact,
            'show_department': show_department,
            'show_location': show_location,
            'chart_by': chart_by,
            'company': self.env.company,
            'flatten': Employee._org_chart_flatten,
        }
        if chart_by in ('department', 'work_location'):
            return dict(common, **self._scoped_sections(
                Employee, chart_by, data, max_depth, include_inactive, box_levels))

        direction = data.get('direction') or 'down'
        focus = Employee.browse(root_ids[0]) if (root_ids and len(root_ids) == 1) else Employee

        # Upline: the chain of managers above the chosen person. Only meaningful
        # for a single starting employee — "the upline of everybody" is not a
        # thing.
        upline = []
        if focus and direction in ('up', 'both'):
            upline = Employee._org_chart_upline(focus)

        # Downline is skipped entirely for an upline-only print, so the report
        # does not spend time building a subtree nobody asked for.
        unreachable = Employee.browse()
        if direction == 'up':
            forest, cycles = [], []
            if focus:
                forest = [{'employee': focus, 'depth': 0,
                           'children': [], 'descendants': 0}]
        else:
            forest, cycles, unreachable = Employee._org_chart_tree(
                root_ids=root_ids, max_depth=max_depth,
                include_inactive=include_inactive)

        total = sum(1 + node['descendants'] for node in forest)
        depth_reached = 0
        for node in Employee._org_chart_flatten(forest):
            depth_reached = max(depth_reached, node['depth'])

        # Branches that continue past the box-chart levels are listed again as
        # indented trees, one section per manager, so nothing is lost off the
        # side of the page.
        deep_sections = []
        for node in Employee._org_chart_flatten(forest):
            if node['depth'] == box_levels - 1 and node['children']:
                deep_sections.append(node)

        return dict(common, **{
            'docs': Employee.browse(root_ids or []),
            'forest': forest,
            'cycles': cycles,
            'unreachable': unreachable,
            'direction': direction,
            'focus': focus,
            'upline': upline,
            'total_employees': total,
            'depth_reached': depth_reached,
            'deep_sections': deep_sections,
        })

    @api.model
    def _scoped_sections(self, Employee, chart_by, data, max_depth,
                         include_inactive, box_levels):
        """One chart per department or work location.

        Department and Work Location filters combine (AND), so "Sales at Head
        Office" is possible. Inside each section the reporting hierarchy of
        the people in it is drawn, as in the employee chart.
        """
        Scoped = Employee.with_context(active_test=not include_inactive)
        domain = []
        if data.get('department_ids'):
            domain.append(('department_id', 'in', data['department_ids']))
        if data.get('work_location_ids'):
            domain.append(('work_location_id', 'in', data['work_location_ids']))
        employees = Scoped.search(domain, order='name')

        group_field = 'department_id' if chart_by == 'department' else 'work_location_id'
        groups = {}
        for employee in employees:
            groups.setdefault(employee[group_field], Scoped.browse())
            groups[employee[group_field]] |= employee

        sections = []
        cycles = []
        for group in sorted(groups, key=lambda g: (not g, g.display_name or '')):
            members = groups[group]
            forest, group_cycles = Scoped._org_chart_scoped_tree(members, max_depth=max_depth)
            cycles += group_cycles
            flat = Scoped._org_chart_flatten(forest)
            sections.append({
                'title': group.display_name if group else (
                    'No Department' if chart_by == 'department' else 'No Work Location'),
                'manager': group.manager_id if chart_by == 'department' and group else False,
                'count': len(members),
                'forest': forest,
                'deep_sections': [n for n in flat
                                  if n['depth'] == box_levels - 1 and n['children']],
            })

        filters = []
        if data.get('department_ids'):
            filters.append('Departments: ' + ', '.join(
                self.env['hr.department'].browse(data['department_ids']).mapped('display_name')))
        if data.get('work_location_ids'):
            filters.append('Work Locations: ' + ', '.join(
                self.env['hr.work.location'].browse(data['work_location_ids']).mapped('name')))
        return {
            'docs': employees,
            'sections': sections,
            'cycles': cycles,
            'total_employees': len(employees),
            'filter_label': ' · '.join(filters),
        }
