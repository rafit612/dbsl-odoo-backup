# -*- coding: utf-8 -*-
from odoo import api, fields, models


class DbslTodo(models.Model):
    _name = 'dbsl.todo'
    _description = 'Dashboard Todo Item'
    _order = 'is_done, sequence, id desc'

    name = fields.Char(string='Task', required=True)
    sequence = fields.Integer(string='Sequence', default=10)
    is_done = fields.Boolean(string='Done', default=False)
    done_date = fields.Datetime(string='Completed On', readonly=True)
    # Todos are personal: every user keeps their own list on the board.
    user_id = fields.Many2one(
        'res.users', string='Owner', required=True, ondelete='cascade',
        default=lambda self: self.env.user, index=True)
    company_id = fields.Many2one(
        'res.company', string='Company',
        default=lambda self: self.env.company)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('is_done') and not vals.get('done_date'):
                vals['done_date'] = fields.Datetime.now()
        return super().create(vals_list)

    def write(self, vals):
        if 'is_done' in vals:
            vals['done_date'] = fields.Datetime.now() if vals['is_done'] else False
        return super().write(vals)
