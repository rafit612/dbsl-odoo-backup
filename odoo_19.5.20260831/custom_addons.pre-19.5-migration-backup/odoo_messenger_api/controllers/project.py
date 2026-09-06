from odoo import http
from odoo.http import request

class MessengerProjectAPI(http.Controller):

    def _has_project_access(self):
        """Check if user has basic project access."""
        user = request.env.user
        return user.has_group('project.group_project_user') or user.has_group('project.group_project_manager') or user.has_group('base.group_system')

    @http.route('/messenger/api/v1/projects', type='jsonrpc', auth='user')
    def get_projects(self, limit=20, offset=0, search='', stage_id=None, status=None, customer_id=None):
        """Retrieve a list of projects based on user access."""
        if not self._has_project_access():
            return {'error': 'Access Denied'}

        user = request.env.user
        domain = []

        if search:
            domain.append('|') # type: ignore
            domain.append(('name', 'ilike', search))
            domain.append(('label_tasks', 'ilike', search))

        if stage_id:
            domain.append(('stage_id', '=', stage_id))
            
        if customer_id:
            domain.append(('partner_id', '=', customer_id))

        if not user.has_group('project.group_project_manager') and not user.has_group('base.group_system'):
            # If standard project user, show projects they participate in or are public
            domain.append('|') # type: ignore
            domain.append(('message_partner_ids', 'in', [user.partner_id.id]))
            domain.append(('privacy_visibility', '!=', 'followers'))

        # Different Odoo versions have different status fields, checking for 'last_update_status' in 19
        if status:
            domain.append(('last_update_status', '=', status))

        projects = request.env['project.project'].sudo().search(domain, limit=limit, offset=offset)

        result = []
        for p in projects:
            result.append({
                'id': p.id,
                'name': p.name,
                'status': p.last_update_status if hasattr(p, 'last_update_status') else 'done',
                'color': p.color,
                'task_count': p.task_count if hasattr(p, 'task_count') else 0,
                'partner_id': p.partner_id.id if p.partner_id else None,
                'partner_name': p.partner_id.name if p.partner_id else '',
                'user_id': p.user_id.id if p.user_id else None,
                'user_name': p.user_id.name if p.user_id else '',
                'stage_id': p.stage_id.id if p.stage_id else None,
                'stage_name': p.stage_id.name if p.stage_id else '',
                'privacy_visibility': p.privacy_visibility,
            })

        return {'projects': result}

    @http.route('/messenger/api/v1/projects/<int:project_id>', type='jsonrpc', auth='user')
    def get_project_detail(self, project_id):
        """Get detail of a specific project."""
        if not self._has_project_access():
            return {'error': 'Access Denied'}

        try:
            p = request.env['project.project'].sudo().search([('id', '=', project_id)], limit=1)
            if not p:
                return {'error': 'Project Not Found'}

            tags = []
            if hasattr(p, 'tag_ids'):
                for t in p.tag_ids:
                    tags.append({'id': t.id, 'name': t.name, 'color': t.color})

            return {
                'id': p.id,
                'name': p.name,
                'description': p.description or '',
                'status': p.last_update_status if hasattr(p, 'last_update_status') else 'done',
                'color': p.color,
                'task_count': p.task_count if hasattr(p, 'task_count') else 0,
                'partner_id': p.partner_id.id if p.partner_id else None,
                'partner_name': p.partner_id.name if p.partner_id else '',
                'user_id': p.user_id.id if p.user_id else None,
                'user_name': p.user_id.name if p.user_id else '',
                'stage_id': p.stage_id.id if p.stage_id else None,
                'stage_name': p.stage_id.name if p.stage_id else '',
                'privacy_visibility': p.privacy_visibility,
                'tags': tags,
                'date': p.date if hasattr(p, 'date') else None,
                'date_start': p.date_start if hasattr(p, 'date_start') else None,
                'alias_name': p.alias_name if hasattr(p, 'alias_name') and p.alias_name else '',
                'alias_domain': p.alias_domain if hasattr(p, 'alias_domain') and p.alias_domain else '',
            }
        except Exception as e:
            return {'error': str(e)}

    @http.route('/messenger/api/v1/projects/<int:project_id>/update', type='jsonrpc', auth='user')
    def update_project(self, project_id, **kwargs):
        """Update a project."""
        user = request.env.user
        if not user.has_group('project.group_project_manager') and not user.has_group('base.group_system'):
            return {'error': 'Access Denied'}

        try:
            p = request.env['project.project'].sudo().search([('id', '=', project_id)], limit=1)
            if not p:
                return {'error': 'Project Not Found'}

            vals = {}
            if 'name' in kwargs:
                vals['name'] = kwargs['name']
            if 'description' in kwargs:
                vals['description'] = kwargs['description']
            if 'status' in kwargs and hasattr(p, 'last_update_status'):
                vals['last_update_status'] = kwargs['status']
            if 'privacy_visibility' in kwargs:
                vals['privacy_visibility'] = kwargs['privacy_visibility']

            if vals:
                p.write(vals)

            return {'success': True}
        except Exception as e:
            return {'error': str(e)}

    @http.route('/messenger/api/v1/tasks', type='jsonrpc', auth='user')
    def get_tasks(self, limit=20, offset=0, search='', stage_id=None, project_id=None, assigned_to_me=False, **kwargs):
        """Retrieve a list of tasks."""
        if not self._has_project_access():
            return {'error': 'Access Denied'}

        user = request.env.user
        domain = []

        if project_id:
            domain.append(('project_id', '=', project_id))

        if search:
            domain.append('|') # type: ignore
            domain.append(('name', 'ilike', search))
            domain.append(('description', 'ilike', search))

        if stage_id:
            domain.append(('stage_id', '=', stage_id))

        kanban_state = kwargs.get('kanban_state')
        if kanban_state:
            domain.append(('kanban_state', '=', kanban_state))

        if assigned_to_me:
            domain.append(('user_ids', 'in', [user.id]))

        if not user.has_group('project.group_project_manager') and not user.has_group('base.group_system'):
            # Only see tasks user is assigned to, or is follower of, or works on
            domain.append('|') # type: ignore
            domain.append(('message_partner_ids', 'in', [user.partner_id.id]))
            domain.append(('user_ids', 'in', [user.id]))

        tasks = request.env['project.task'].sudo().search(domain, limit=limit, offset=offset)

        result = []
        for t in tasks:
            assignees = [{'id': u.id, 'name': u.name, 'avatar_url': f"/messenger/api/v1/avatar/res.users/{u.id}"} for u in t.user_ids] if hasattr(t, 'user_ids') else []
            
            result.append({
                'id': t.id,
                'name': t.name,
                'project_id': t.project_id.id if t.project_id else None,
                'project_name': t.project_id.name if t.project_id else '',
                'stage_id': t.stage_id.id if t.stage_id else None,
                'stage_name': t.stage_id.name if t.stage_id else '',
                'date_deadline': t.date_deadline if hasattr(t, 'date_deadline') else None,
                'priority': t.priority if hasattr(t, 'priority') else '0',
                'kanban_state': t.kanban_state if hasattr(t, 'kanban_state') else 'normal',
                'assignees': assignees,
                'subtask_count': t.subtask_count if hasattr(t, 'subtask_count') else 0,
            })

        # Fetch stages for the kanban board structure
        stages_domain = []
        if project_id:
            stages_domain.append(('project_ids', 'in', [project_id]))
        
        stages = request.env['project.task.type'].sudo().search(stages_domain)
        stages_data = [{'id': s.id, 'name': s.name, 'sequence': s.sequence} for s in stages]

        return {'tasks': result, 'stages': stages_data}

    @http.route('/messenger/api/v1/tasks/<int:task_id>', type='jsonrpc', auth='user')
    def get_task_detail(self, task_id):
        """Get detail of a specific task."""
        if not self._has_project_access():
            return {'error': 'Access Denied'}

        try:
            t = request.env['project.task'].sudo().search([('id', '=', task_id)], limit=1)
            if not t:
                return {'error': 'Task Not Found'}

            tags = []
            if hasattr(t, 'tag_ids'):
                for tag in t.tag_ids:
                    tags.append({'id': tag.id, 'name': tag.name, 'color': tag.color})
            
            assignees = [{'id': u.id, 'name': u.name} for u in t.user_ids] if hasattr(t, 'user_ids') else []

            timesheets = []
            if hasattr(t, 'timesheet_ids'):
                for ts in t.timesheet_ids:
                    timesheets.append({
                        'id': ts.id,
                        'date': ts.date,
                        'name': ts.name or '',
                        'unit_amount': ts.unit_amount,
                        'employee_id': ts.employee_id.id if ts.employee_id else None,
                        'employee_name': ts.employee_id.name if ts.employee_id else '',
                    })

            subtasks = []
            if hasattr(t, 'child_ids'):
                for child in t.child_ids:
                    subtasks.append({
                        'id': child.id,
                        'name': child.name,
                        'stage_name': child.stage_id.name if child.stage_id else '',
                        'is_closed': child.is_closed if hasattr(child, 'is_closed') else False
                    })

            return {
                'id': t.id,
                'name': t.name,
                'description': t.description or '',
                'project_id': t.project_id.id if t.project_id else None,
                'project_name': t.project_id.name if t.project_id else '',
                'stage_id': t.stage_id.id if t.stage_id else None,
                'stage_name': t.stage_id.name if t.stage_id else '',
                'date_deadline': t.date_deadline if hasattr(t, 'date_deadline') else None,
                'priority': t.priority if hasattr(t, 'priority') else '0',
                'kanban_state': t.kanban_state if hasattr(t, 'kanban_state') else 'normal',
                'planned_date_begin': t.planned_date_begin if hasattr(t, 'planned_date_begin') else None,
                'planned_date_end': t.planned_date_end if hasattr(t, 'planned_date_end') else None,
                'parent_id': t.parent_id.id if hasattr(t, 'parent_id') and t.parent_id else None,
                'depend_on_ids': [d.id for d in t.depend_on_ids] if hasattr(t, 'depend_on_ids') else [],
                'assignees': assignees,
                'tags': tags,
                'timesheets': timesheets,
                'subtasks': subtasks,
                'allocated_hours': t.allocated_hours if hasattr(t, 'allocated_hours') else 0.0,
                'effective_hours': t.effective_hours if hasattr(t, 'effective_hours') else 0.0,
                'remaining_hours': t.remaining_hours if hasattr(t, 'remaining_hours') else 0.0,
                'progress': t.progress if hasattr(t, 'progress') else 0.0,
                'partner_id': t.partner_id.id if t.partner_id else None,
                'partner_name': t.partner_id.name if t.partner_id else '',
            }
        except Exception as e:
            return {'error': str(e)}

    @http.route('/messenger/api/v1/projects/create', type='jsonrpc', auth='user')
    def create_project(self, **kwargs):
        """Create a new project."""
        user = request.env.user
        if not user.has_group('project.group_project_manager') and not user.has_group('base.group_system'):
            return {'error': 'Access Denied'}

        try:
            name = kwargs.get('name')
            if not name:
                return {'error': 'Project Name is required'}

            vals = {
                'name': name,
                'description': kwargs.get('description', ''),
            }

            if 'privacy_visibility' in kwargs:
                vals['privacy_visibility'] = kwargs['privacy_visibility']
            if 'partner_id' in kwargs:
                vals['partner_id'] = kwargs['partner_id']
            if 'user_id' in kwargs:
                vals['user_id'] = kwargs['user_id']
            else:
                vals['user_id'] = user.id

            new_project = request.env['project.project'].sudo().create(vals)
            return {'success': True, 'project_id': new_project.id}
        except Exception as e:
            return {'error': str(e)}

    @http.route('/messenger/api/v1/tasks/create', type='jsonrpc', auth='user')
    def create_task(self, **kwargs):
        """Create a new task."""
        if not self._has_project_access():
            return {'error': 'Access Denied'}

        try:
            name = kwargs.get('name')
            project_id = kwargs.get('project_id')
            
            if not name:
                return {'error': 'Task Name is required'}

            vals = {
                'name': name,
                'description': kwargs.get('description', ''),
            }
            
            if project_id:
                vals['project_id'] = project_id
            if 'parent_id' in kwargs:
                vals['parent_id'] = kwargs['parent_id']
            if 'stage_id' in kwargs:
                vals['stage_id'] = kwargs['stage_id']
            if 'user_ids' in kwargs and kwargs['user_ids']:
                vals['user_ids'] = [(6, 0, kwargs['user_ids'])]
            else:
                vals['user_ids'] = [(6, 0, [request.env.user.id])]
            if 'tag_ids' in kwargs and kwargs['tag_ids']:
                vals['tag_ids'] = [(6, 0, kwargs['tag_ids'])]

            new_task = request.env['project.task'].sudo().create(vals)
            return {'success': True, 'task_id': new_task.id}
        except Exception as e:
            return {'error': str(e)}

    @http.route('/messenger/api/v1/tasks/<int:task_id>/update', type='jsonrpc', auth='user')
    def update_task(self, task_id, **kwargs):
        """Update a task (stage, deadline, kanban_state, etc.)."""
        if not self._has_project_access():
            return {'error': 'Access Denied'}

        try:
            t = request.env['project.task'].sudo().search([('id', '=', task_id)], limit=1)
            if not t:
                return {'error': 'Task Not Found'}

            vals = {}
            if 'name' in kwargs:
                vals['name'] = kwargs['name']
            if 'stage_id' in kwargs:
                vals['stage_id'] = kwargs['stage_id']
            if 'date_deadline' in kwargs:
                vals['date_deadline'] = kwargs['date_deadline']
            if 'planned_date_begin' in kwargs:
                vals['planned_date_begin'] = kwargs['planned_date_begin']
            if 'planned_date_end' in kwargs:
                vals['planned_date_end'] = kwargs['planned_date_end']
            if 'priority' in kwargs:
                vals['priority'] = kwargs['priority']
            if 'kanban_state' in kwargs:
                vals['kanban_state'] = kwargs['kanban_state']
            if 'description' in kwargs:
                vals['description'] = kwargs['description']
            if 'parent_id' in kwargs:
                vals['parent_id'] = kwargs['parent_id']
                
            if 'user_ids' in kwargs:
                vals['user_ids'] = [(6, 0, kwargs['user_ids'])]
            if 'tag_ids' in kwargs:
                vals['tag_ids'] = [(6, 0, kwargs['tag_ids'])]
            if 'depend_on_ids' in kwargs:
                vals['depend_on_ids'] = [(6, 0, kwargs['depend_on_ids'])]
                
            if vals:
                t.write(vals)

            return {'success': True}
        except Exception as e:
            return {'error': str(e)}

    @http.route('/messenger/api/v1/tasks/<int:task_id>/timesheet', type='jsonrpc', auth='user')
    def add_timesheet(self, task_id, description, hours):
        """Add a timesheet entry to a task."""
        if not self._has_project_access():
            return {'error': 'Access Denied'}

        try:
            t = request.env['project.task'].sudo().search([('id', '=', task_id)], limit=1)
            if not t:
                return {'error': 'Task Not Found'}

            # Find employee for current user
            employee = request.env['hr.employee'].sudo().search([('user_id', '=', request.env.user.id)], limit=1)
            
            vals = {
                'task_id': t.id,
                'project_id': t.project_id.id if t.project_id else False,
                'name': description,
                'unit_amount': hours, # Hours spent
            }
            if employee:
                vals['employee_id'] = employee.id

            request.env['account.analytic.line'].sudo().create(vals)

            return {'success': True}
        except Exception as e:
            return {'error': str(e)}
