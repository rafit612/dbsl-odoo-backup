from odoo import models, fields

class DevTrainingAnalysis(models.Model):
    _name = 'dev.training.analysis'
    _description = 'Employee Training Analysis Report'
    _auto = False  

    employee_id = fields.Many2one('hr.employee', string="Employee")
    department_id = fields.Many2one('hr.department', string="Department")
    start_date = fields.Date(string="Start Date")
    end_date = fields.Date(string="End Date")
    duration = fields.Integer(string="Duration (Days)")
    course_id = fields.Many2one('training.course', string="Course")
    program_id = fields.Many2one('training.program', string="Training Program")
    state = fields.Selection([
        ('to_start', 'To Start'),
        ('running', 'Running'),
        ('on_hold', 'On Hold'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ], string="State")

    def init(self):
    # e.department_id AS department_id,
        """ Create or Replace SQL View for Training Analysis """
        self._cr.execute("""
            CREATE OR REPLACE VIEW dev_training_analysis AS (
                SELECT
                    row_number() OVER() AS id,
                    et.employee_id AS employee_id,
                   
                    et.start_date AS start_date,
                    et.end_date AS end_date,
                    (et.end_date - et.start_date) AS duration,
                    et.course_id AS course_id,
                    et.program_id AS program_id,
                    et.state AS state
                FROM dev_employee_training et
                JOIN hr_employee e ON e.id = et.employee_id
            )
        """)
