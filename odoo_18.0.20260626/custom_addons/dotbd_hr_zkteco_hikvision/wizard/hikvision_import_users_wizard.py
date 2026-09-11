# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class HikvisionImportUsersWizard(models.TransientModel):
    """Wizard to preview and import employees from Hikvision device."""
    _name = 'hikvision.import.users.wizard'
    _description = 'Import Employees from Hikvision Device'

    device_id = fields.Many2one('biometric.device.details', string='Device', readonly=True)
    line_ids = fields.One2many('hikvision.import.users.wizard.line', 'wizard_id', string='Device Users')
    total_count = fields.Integer(string='Total on Device', compute='_compute_counts')
    new_count = fields.Integer(string='New', compute='_compute_counts')
    existing_count = fields.Integer(string='Already in Odoo', compute='_compute_counts')
    selected_count = fields.Integer(string='Selected', compute='_compute_counts')
    conflict_count = fields.Integer(
        string='ID Conflicts', compute='_compute_counts',
        help='Device users whose ID already belongs to a DIFFERENT person in '
             'Odoo. Almost always caused by two vendors numbering their users '
             'independently — see the warning on this screen.')

    @api.depends('line_ids', 'line_ids.is_selected', 'line_ids.status')
    def _compute_counts(self):
        for rec in self:
            rec.total_count = len(rec.line_ids)
            rec.new_count = len(rec.line_ids.filtered(lambda l: l.status == 'new'))
            rec.existing_count = len(rec.line_ids.filtered(lambda l: l.status == 'exists'))
            rec.selected_count = len(rec.line_ids.filtered(lambda l: l.is_selected))
            rec.conflict_count = len(rec.line_ids.filtered(
                lambda l: l.status == 'conflict'))

    def action_select_all_new(self):
        self.line_ids.filtered(lambda l: l.status == 'new').write({'is_selected': True})

    def action_deselect_all(self):
        self.line_ids.write({'is_selected': False})

    def action_import_selected(self):
        """Create employees for the selected device users, and map them.

        Every imported or already-linked user gets a
        ``biometric.device.enrollment`` row recording what this ID means **on
        this device**. That mapping is what lets the same number identify two
        different people on two different devices, so a colliding ID is now
        importable rather than something the admin has to fix by renumbering
        hardware and re-enrolling biometrics.
        """
        self.ensure_one()
        Enrollment = self.env['biometric.device.enrollment']
        # 'exists' lines are already the right person; record the mapping for
        # them too, so this device's roster is fully described and a later
        # rename on either side cannot turn them into a guess.
        for line in self.line_ids.filtered(
                lambda l: l.status == 'exists' and l.employee_id):
            Enrollment._record(self.device_id, line.pin, line.employee_id, line.name)

        selected = self.line_ids.filtered(
            lambda l: l.is_selected and l.status in ('new', 'conflict'))
        if not selected:
            raise UserError(_("No users selected for import."))

        created = 0
        for line in selected:
            if line.status == 'conflict':
                # Deliberately NOT given a device_id_num: that field is unique
                # per company and already held by the other person. This
                # employee is identified on this device by the mapping row
                # below, which is per-device and therefore free of the clash.
                employee = self.env['hr.employee'].create({
                    'name': line.name or f'Device User {line.pin}',
                    'company_id': self.device_id.company_id.id,
                })
            else:
                employee = self.env['hr.employee'].create({
                    'name': line.name or f'Device User {line.pin}',
                    'device_id_num': line.pin,
                    'company_id': self.device_id.company_id.id,
                })
            Enrollment._record(self.device_id, line.pin, employee, line.name)
            created += 1

        conflicts = len(selected.filtered(lambda l: l.status == 'conflict'))
        message = _('%s employee(s) imported successfully.') % created
        if conflicts:
            message += _(
                '\n\n%s of them had an ID already used by somebody else in '
                'Odoo. They were created as separate people and mapped to '
                'this device only, so both keep their own attendance — no '
                'renumbering needed.') % conflicts
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Import Complete'),
                'message': message,
                'type': 'success',
                'sticky': bool(conflicts),
            }
        }


class HikvisionImportUsersWizardLine(models.TransientModel):
    _name = 'hikvision.import.users.wizard.line'
    _description = 'Hikvision Device User Line'
    _order = 'pin asc'

    wizard_id = fields.Many2one('hikvision.import.users.wizard', ondelete='cascade')
    pin = fields.Char(string='Device ID (PIN)', readonly=True)
    name = fields.Char(string='Name on Device', readonly=True)
    privilege = fields.Selection([
        ('0', 'User'),
        ('14', 'Administrator'),
    ], string='Role', readonly=True)
    status = fields.Selection([
        ('new', 'New'),
        ('exists', 'Already in Odoo'),
        ('conflict', 'ID Conflict — different person'),
    ], string='Status', readonly=True,
        help="'ID Conflict' means this device ID already belongs to somebody "
             "else in Odoo. hr.employee.device_id_num is unique per company "
             "and shared by both vendors, so two devices numbered "
             "independently can both claim the same ID for different people. "
             "Importing it would merge two people into one record and record "
             "one person's attendance against the other, so these lines "
             "cannot be imported — renumber the user on the device first.")
    employee_id = fields.Many2one('hr.employee', string='Linked Employee', readonly=True)
    is_selected = fields.Boolean(string='Import', default=False)
    has_face = fields.Boolean(string='Face', readonly=True,
                              help='Employee has a face template enrolled on the device.')
    has_fingerprint = fields.Boolean(string='Fingerprint', readonly=True,
                                     help='Employee has at least one fingerprint enrolled.')
    has_card = fields.Boolean(string='Card', readonly=True,
                              help='Employee has at least one card enrolled.')
