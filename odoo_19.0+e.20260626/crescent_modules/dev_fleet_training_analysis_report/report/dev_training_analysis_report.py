from odoo import models, fields

class FleetTrainingAnalysis(models.Model):
    _name = 'fleet.training.analysis'
    _description = 'Fleet Training Analysis Report'
    _auto = False  # SQL View

    name = fields.Char(string='Training')
    category = fields.Selection([
        ('management_training', 'Management Training'),
        ('non_management_training', 'Non Management Training')],
        string='Training Category')

    course_title = fields.Char(string='Course Title')
    type_id = fields.Many2one('dev.training.type', string='Training Type')
    department = fields.Many2one('dev.department', string='Department')
    plan_date = fields.Date(string='Planned Date')
    actual_date = fields.Date(string='Actual Date')
    expiry_date = fields.Date(string='Expiry Date')
    duration = fields.Float(string='Duration (Hours)')
    plan_time = fields.Float(string='Planned Time (HH:MM)')
    actual_time = fields.Float(string='Actual Time (HH:MM)')
    source = fields.Selection([
        ('external', 'External'),
        ('internal', 'Internal'),
        ('online', 'Online'),
        ('vendor', 'Vendor')],
        string='Source of Training')

    status = fields.Selection([
        ('draft', 'Draft'),
        ('planned', 'Planned'),
        ('in_progress', 'In Progress'),
        ('done', 'Completed'),
        ('cancelled', 'Cancelled')],
        string='Status')

    training_compliance = fields.Selection([
        ('compliant', 'Compliant'),
        ('non_compliant', 'Non-Compliant'),
        ('not_applicable', 'Not Applicable')],
        string="Training Compliance")

    identified_by_id = fields.Many2one('hr.employee', string='Identified By')
    re_evaluated_by_id = fields.Many2one('hr.employee', string='Re-Evaluated By')
    location_id = fields.Many2one('dev.location', string='Location')

    def init(self):
        """SQL View for Fleet Training Analysis"""
        self.env.cr.execute("""
            CREATE OR REPLACE VIEW fleet_training_analysis AS (
                SELECT
                    row_number() OVER() AS id,
                    ft.name AS name,
                    ft.category AS category,
                    ft.course_title AS course_title,
                    ft.type_id AS type_id,
                    ft.department AS department,
                    ft.plan_date AS plan_date,
                    ft.actual_date AS actual_date,
                    ft.expiry_date AS expiry_date,
                    ft.duration AS duration,
                    ft.plan_time AS plan_time,
                    ft.actual_time AS actual_time,
                    ft.source AS source,
                    ft.status AS status,
                    ft.training_compliance AS training_compliance,
                    ft.identified_by_id AS identified_by_id,
                    ft.re_evaluated_by_id AS re_evaluated_by_id,
                    ft.location_id AS location_id
                FROM fleet_training ft
            )
        """)

