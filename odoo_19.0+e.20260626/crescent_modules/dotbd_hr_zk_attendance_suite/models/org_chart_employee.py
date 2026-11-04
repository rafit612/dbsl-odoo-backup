# -*- coding: utf-8 -*-
"""Server-side org-hierarchy builder.

Deliberately does all the work in Python rather than leaning on Odoo's
lazy-loaded JS org-chart widget: a QWeb PDF is rendered by wkhtmltopdf, which
executes no Odoo JavaScript, so anything the widget would have drawn would
simply be missing from the file.
"""

from odoo import api, fields, models


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    def action_print_org_chart(self):
        """Print this employee and everyone beneath them."""
        self.ensure_one()
        return self.env.ref(
            'dotbd_hr_zk_attendance_suite.action_report_org_chart'
        ).report_action(self, data={'root_ids': self.ids})

    # ── tree building ────────────────────────────────────────────────────
    @api.model
    def _org_chart_roots(self, root_ids=None, include_inactive=False):
        """Where the chart starts.

        With no explicit root, everyone who has no manager is a root — note
        that a real hierarchy usually has SEVERAL (this one has 15: the company
        accounts, the administrator, plus agents whose manager was never set),
        so the report must not assume a single CEO.
        """
        Employee = self.with_context(active_test=not include_inactive)
        if root_ids:
            selected = Employee.browse(root_ids).exists()
            # Keep only the TOP-MOST of the selection. Printing from a list view
            # hands over every ticked employee, so selecting all 711 would
            # otherwise make all 711 roots and produce a flat list instead of a
            # hierarchy. Anyone whose manager (at any level) is also selected
            # already appears underneath them.
            chosen = set(selected.ids)

            def has_selected_ancestor(employee):
                seen = set()
                parent = employee.parent_id
                while parent and parent.id not in seen:
                    if parent.id in chosen:
                        return True
                    seen.add(parent.id)
                    parent = parent.parent_id
                return False

            tops = selected.filtered(lambda e: not has_selected_ancestor(e))
            return tops.sorted('name')
        return Employee.search([('parent_id', '=', False)], order='name')

    @api.model
    def _org_chart_tree(self, root_ids=None, max_depth=0, include_inactive=False):
        """Return ``(forest, cycles, unreachable)``.

        ``forest`` is a list of nested dicts:
            {'employee': record, 'depth': int, 'children': [...],
             'descendants': int}

        Two things this guards against, because both exist in real data:

        * **Cycles.** A manager chain that loops back on itself would recurse
          for ever. Every branch carries the set of ids already visited above
          it, and a repeat is dropped and reported instead of hanging the
          report.
        * **Breadth.** The whole hierarchy is read in ONE search and grouped in
          memory, rather than querying children per node — 711 employees would
          otherwise mean 711 queries.
        """
        Employee = self.with_context(active_test=not include_inactive)
        all_employees = Employee.search([], order='name')

        children_by_parent = {}
        for employee in all_employees:
            children_by_parent.setdefault(employee.parent_id.id, []).append(employee)

        cycles = []

        def build(employee, depth, seen):
            node = {'employee': employee, 'depth': depth,
                    'children': [], 'descendants': 0}
            if max_depth and depth >= max_depth:
                # Still report what is being left out, so a truncated chart
                # never silently looks complete.
                node['truncated'] = len(children_by_parent.get(employee.id, []))
                return node
            for child in children_by_parent.get(employee.id, []):
                if child.id in seen:
                    cycles.append(child)
                    continue
                child_node = build(child, depth + 1, seen | {child.id})
                node['children'].append(child_node)
                node['descendants'] += 1 + child_node['descendants']
            return node

        roots = self._org_chart_roots(root_ids, include_inactive)
        forest = [build(root, 0, {root.id}) for root in roots]

        # Anyone not reachable from a root is MISSING from the chart, and that
        # is worse than a loop we can see: employees in a manager cycle have no
        # empty-parent ancestor, so they are not a root and never get visited —
        # they would just quietly disappear. Report them instead.
        # Reported whenever the chart is meant to cover everybody: either no
        # explicit roots, or a selection that already spans the whole company.
        whole_company = not root_ids or len(set(root_ids)) >= len(all_employees)
        if whole_company:
            reached = {node['employee'].id
                       for node in self._org_chart_flatten(forest)}
            unreachable = all_employees.filtered(lambda e: e.id not in reached)
        else:
            unreachable = Employee.browse()

        return forest, cycles, unreachable

    @api.model
    def _org_chart_scoped_tree(self, employees, max_depth=0):
        """Hierarchy restricted to ``employees`` (e.g. one department or one
        work location). Returns ``(forest, cycles)`` like ``_org_chart_tree``.

        Each person hangs under their nearest manager who is ALSO in scope, so
        a team stays together even when a middle manager sits elsewhere. The
        tops of the scoped chart carry ``reports_to``: their manager outside
        the scope, printed in the box so the link upward is not lost.
        """
        in_scope = set(employees.ids)
        parent_of = {}
        for employee in employees:
            seen = set()
            manager = employee.parent_id
            while manager and manager.id not in in_scope and manager.id not in seen:
                seen.add(manager.id)
                manager = manager.parent_id
            parent_of[employee.id] = manager.id if manager and manager.id in in_scope else False

        children_by_parent = {}
        for employee in employees.sorted('name'):
            children_by_parent.setdefault(parent_of[employee.id], []).append(employee)

        cycles = []

        def build(employee, depth, seen):
            node = {'employee': employee, 'depth': depth,
                    'children': [], 'descendants': 0}
            if max_depth and depth >= max_depth:
                node['truncated'] = len(children_by_parent.get(employee.id, []))
                return node
            for child in children_by_parent.get(employee.id, []):
                if child.id in seen:
                    cycles.append(child)
                    continue
                child_node = build(child, depth + 1, seen | {child.id})
                node['children'].append(child_node)
                node['descendants'] += 1 + child_node['descendants']
            return node

        forest = []
        for root in children_by_parent.get(False, []):
            node = build(root, 0, {root.id})
            node['reports_to'] = root.parent_id
            forest.append(node)
        # Employees caught in a manager loop have no in-scope top; chart them
        # as their own roots rather than dropping them.
        reached = {n['employee'].id for n in self._org_chart_flatten(forest)}
        for employee in employees.sorted('name'):
            if employee.id not in reached:
                node = build(employee, 0, {employee.id})
                node['reports_to'] = employee.parent_id
                forest.append(node)
                reached.update(n['employee'].id for n in self._org_chart_flatten([node]))
        return forest, cycles

    @api.model
    def _org_chart_upline(self, employee):
        """The management chain ABOVE an employee, top-most first.

        Cycle-safe for the same reason as the downward walk: a manager loop
        would otherwise spin for ever. Returns [] when the person is already at
        the top.
        """
        chain = []
        seen = set()
        current = employee.parent_id
        while current and current.id not in seen:
            chain.append(current.id)
            seen.add(current.id)
            current = current.parent_id
        chain.reverse()
        # Returned as a RECORDSET (browse preserves the given order) rather than
        # a python list, so callers can use mapped()/filtered() on it like any
        # other Odoo collection.
        return self.browse(chain)

    @api.model
    def _org_chart_flatten(self, nodes):
        """Depth-first list of nodes — used for the indented section, which
        prints deep branches that a box chart cannot fit on paper."""
        out = []
        for node in nodes:
            out.append(node)
            out.extend(self._org_chart_flatten(node['children']))
        return out
