from odoo import api, fields, SUPERUSER_ID


def migrate(cr, version):
    """Staff already on upcoming meetings become attendees, without emailing anyone now."""
    env = api.Environment(cr, SUPERUSER_ID, {'no_mail_to_attendees': True, 'dont_notify': True})
    env['calendar.event'].search([
        ('employee_ids', '!=', False), ('start', '>=', fields.Datetime.now()),
    ])._sync_staff_attendees()
