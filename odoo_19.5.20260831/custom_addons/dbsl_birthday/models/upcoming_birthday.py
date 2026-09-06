# -*- coding: utf-8 -*-
# Powered by Dot BD Solutions Limited.
# © 2020-2026 Dot BD Solutions Limited

from odoo import api, fields, models


class UpcomingBirthday(models.Model):
    _name = 'upcoming.birthday'
    _description = 'Upcoming Birthdays View'
    _auto = False
    _order = 'birthday_this_year, name'

    name = fields.Char('Name', readonly=True)
    birthday = fields.Date('Birthday', readonly=True)
    days_until_birthday = fields.Integer('Days Until Birthday', readonly=True)
    employee_id = fields.Many2one('hr.employee', 'Employee', readonly=True)
    work_email = fields.Char('Email', readonly=True)
    mobile_phone = fields.Char('Mobile', readonly=True)
    department_id = fields.Many2one('hr.department', 'Department', readonly=True)
    is_birthday_admin = fields.Boolean('Birthday Admin', readonly=True)
    birthday_this_year = fields.Date('Birthday This Year', readonly=True)
    birthday_status = fields.Selection([
        ('past', 'Past'),
        ('today', 'Today'),
        ('future', 'Upcoming'),
    ], string='Status', readonly=True)

    def init(self):
        """Create SQL view for all birthdays this year with past/today/future status"""
        # NOTE: hr.employee delegates to hr.version (_inherits), so department_id
        # is NOT a column on hr_employee — it lives on hr_version, reached through
        # hr_employee.current_version_id. Selecting it directly fails with
        # 'column "department_id" does not exist'.
        self.env.cr.execute("""
            DROP VIEW IF EXISTS upcoming_birthday;
            CREATE OR REPLACE VIEW upcoming_birthday AS (
                SELECT
                    ROW_NUMBER() OVER (ORDER BY
                        MAKE_DATE(
                            EXTRACT(YEAR FROM CURRENT_DATE)::int,
                            EXTRACT(MONTH FROM e.birthday)::int,
                            EXTRACT(DAY FROM e.birthday)::int
                        ),
                        e.name
                    ) as id,
                    e.id as employee_id,
                    e.name,
                    e.birthday,
                    e.work_email,
                    e.mobile_phone,
                    v.department_id,
                    e.is_birthday_admin,
                    MAKE_DATE(
                        EXTRACT(YEAR FROM CURRENT_DATE)::int,
                        EXTRACT(MONTH FROM e.birthday)::int,
                        EXTRACT(DAY FROM e.birthday)::int
                    ) as birthday_this_year,
                    CASE
                        WHEN MAKE_DATE(
                            EXTRACT(YEAR FROM CURRENT_DATE)::int,
                            EXTRACT(MONTH FROM e.birthday)::int,
                            EXTRACT(DAY FROM e.birthday)::int
                        ) < CURRENT_DATE THEN 'past'
                        WHEN MAKE_DATE(
                            EXTRACT(YEAR FROM CURRENT_DATE)::int,
                            EXTRACT(MONTH FROM e.birthday)::int,
                            EXTRACT(DAY FROM e.birthday)::int
                        ) = CURRENT_DATE THEN 'today'
                        ELSE 'future'
                    END as birthday_status,
                    CASE
                        WHEN MAKE_DATE(
                            EXTRACT(YEAR FROM CURRENT_DATE)::int,
                            EXTRACT(MONTH FROM e.birthday)::int,
                            EXTRACT(DAY FROM e.birthday)::int
                        ) >= CURRENT_DATE
                        THEN MAKE_DATE(
                            EXTRACT(YEAR FROM CURRENT_DATE)::int,
                            EXTRACT(MONTH FROM e.birthday)::int,
                            EXTRACT(DAY FROM e.birthday)::int
                        ) - CURRENT_DATE
                        ELSE 0
                    END as days_until_birthday
                FROM
                    hr_employee e
                    LEFT JOIN hr_version v ON v.id = e.current_version_id
                WHERE
                    e.birthday IS NOT NULL
            )
        """)
