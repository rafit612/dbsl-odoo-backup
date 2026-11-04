from odoo import api, SUPERUSER_ID

# One saved column -> the columns that replace it. "Device Punches" is what spread
# one attendance over several Excel rows and left the others blank.
REPLACE = {
    'check_in': ['check_in_date', 'check_in_time'],
    'check_out': ['check_out_date', 'check_out_time'],
    'late': ['tolerance_late_time'],
    'late_check': ['tolerance_late_time'],
    'zk_punch_ids/device_id': ['check_in_device_id', 'check_out_device_id'],
}


def migrate(cr, version):
    """Saved attendance export templates get the separate date, time, late-minute and device columns."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    for template in env['ir.exports'].search([('resource', '=', 'hr.attendance')]):
        current = template.export_fields.sorted('id').mapped('name')
        wanted = []
        for name in current:
            for field in REPLACE.get(name, [name]):
                if field not in wanted:
                    wanted.append(field)
        if wanted != current:
            template.export_fields.unlink()
            template.write({'export_fields': [(0, 0, {'name': name}) for name in wanted]})
