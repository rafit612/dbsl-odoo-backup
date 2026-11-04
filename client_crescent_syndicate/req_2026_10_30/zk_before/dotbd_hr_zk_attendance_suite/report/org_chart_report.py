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

        return {
            'doc_ids': docids,
            'doc_model': 'hr.employee',
            'docs': Employee.browse(root_ids or []),
            'forest': forest,
            'cycles': cycles,
            'unreachable': unreachable,
            'direction': direction,
            'focus': focus,
            'upline': upline,
            'total_employees': total,
            'depth_reached': depth_reached,
            'box_levels': box_levels,
            'deep_sections': deep_sections,
            'show_job': show_job,
            'show_contact': show_contact,
            'company': self.env.company,
            'flatten': Employee._org_chart_flatten,
        }
