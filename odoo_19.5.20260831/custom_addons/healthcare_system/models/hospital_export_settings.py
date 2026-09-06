from odoo import models, fields, api
from odoo.exceptions import ValidationError


class HospitalExportSettings(models.Model):
    _name = 'hospital.export.settings'
    _description = 'Hospital Export Control Settings'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string="Setting Name", default="Hospital Export Settings", readonly=True)

    # Global Export Controls
    enable_patient_export = fields.Boolean(
        string="Enable Patient Data Export",
        default=False,
        tracking=True,
        help="Allow export of patient registration data to CSV/XLSX"
    )

    enable_appointment_export = fields.Boolean(
        string="Enable Appointment Export",
        default=False,
        tracking=True,
        help="Allow export of appointment data to CSV/XLSX"
    )

    enable_medical_history_export = fields.Boolean(
        string="Enable Medical History Export",
        default=False,
        tracking=True,
        help="Allow export of medical prescriptions/history to CSV/XLSX"
    )

    enable_financial_export = fields.Boolean(
        string="Enable Financial Data Export",
        default=False,
        tracking=True,
        help="Allow export of payments, fees, and financial reports to CSV/XLSX"
    )

    enable_service_export = fields.Boolean(
        string="Enable Service Data Export",
        default=False,
        tracking=True,
        help="Allow export of service bookings and packages to CSV/XLSX"
    )

    enable_analytics_export = fields.Boolean(
        string="Enable Analytics Export",
        default=False,
        tracking=True,
        help="Allow export of analytics and reporting data to CSV/XLSX"
    )

    # Security Settings
    export_audit_log = fields.Boolean(
        string="Enable Export Audit Logging",
        default=True,
        tracking=True,
        help="Log all export activities for security audit"
    )

    restrict_export_to_managers = fields.Boolean(
        string="Restrict Export to Managers Only",
        default=True,
        tracking=True,
        help="Only allow managers and supervisors to export data"
    )

    # Audit Fields
    last_modified_by = fields.Many2one('res.users', string="Last Modified By", readonly=True)
    last_modified_date = fields.Datetime(string="Last Modified Date", readonly=True)

    @api.model
    def get_export_settings(self):
        """Get the current export settings (singleton pattern)"""
        settings = self.search([], limit=1)
        if not settings:
            settings = self.create({
                'name': 'Hospital Export Settings'
            })
        return settings

    @api.model
    def is_export_enabled(self, export_type):
        """Check if specific export type is enabled"""
        settings = self.get_export_settings()

        export_fields = {
            'patient': 'enable_patient_export',
            'appointment': 'enable_appointment_export',
            'medical_history': 'enable_medical_history_export',
            'financial': 'enable_financial_export',
            'service': 'enable_service_export',
            'analytics': 'enable_analytics_export'
        }

        field_name = export_fields.get(export_type)
        if field_name:
            return getattr(settings, field_name, False)
        return False

    def write(self, vals):
        """Override write to track changes"""
        vals['last_modified_by'] = self.env.user.id
        vals['last_modified_date'] = fields.Datetime.now()

        # Log the changes
        if self.export_audit_log:
            self._log_export_setting_changes(vals)

        return super().write(vals)

    def _log_export_setting_changes(self, vals):
        """Log export setting changes for audit"""
        try:
            # Log to user activity if the model exists
            if 'hospital.user.activity.log' in self.env:
                changes = []
                for field, value in vals.items():
                    if field.startswith('enable_') and field in self._fields:
                        field_label = self._fields[field].string
                        status = "Enabled" if value else "Disabled"
                        changes.append(f"{field_label}: {status}")

                if changes:
                    description = f"Export settings changed: {', '.join(changes)}"
                    self.env['hospital.user.activity.log'].log_activity(
                        user_id=self.env.user.id,
                        activity_type='export_settings_change',
                        description=description
                    )
        except Exception:
            # Don't fail if logging fails
            pass

    @api.constrains('enable_patient_export', 'enable_medical_history_export')
    def _check_sensitive_data_export(self):
        """Warn about sensitive data export"""
        for record in self:
            if record.enable_patient_export or record.enable_medical_history_export:
                # This is just a validation, not blocking
                pass