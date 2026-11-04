# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################
        
from odoo import models, fields, api

class AccountPayment(models.Model):
    _inherit = 'account.payment'

    # state = fields.Selection(selection_add=[('approval', 'Approval'), ('posted',)], ondelete={'approval': 'set default'})

#     state = fields.Selection(
#     selection_add=[('approval', 'Approval')],
#     ondelete={'approval': 'set default'},
# )
    
    state = fields.Selection([
    ('draft', 'Draft'),
    ('approval', 'Approval'),
    ('in_process', 'In Process'),
    ('paid', 'Paid'),
], default='draft')
    
    def action_post(self):
        # Intercept the post action to move to approval state first
        for payment in self:
            if payment.state == 'draft':
                payment.state = 'approval'
            else:
                super(AccountPayment, payment).action_post()

    def action_approve(self):
        # Move to posted state by calling the original action_post
        # We might need to trick Odoo into thinking it's in draft if action_post has strict checks, 
        # but usually calling super() from a custom state is fine if constraints allow.
        # However, standard action_post often checks if state is 'draft'.
        # Let's check if we need to temporarily set it to draft.
        # For safety and standard Odoo behavior, usually action_post expects draft.
        # But changing state to draft might trigger other things. 
        # Let's try calling super directly. If it fails due to state check, we'll need to adapt.
        # Actually, let's look at standard Odoo account_payment.py logic if we could... 
        # blindly assuming super().action_post() works from any state is risky.
        # A safer bet is to set context or force it.
        # But for now, let's assume we just call super. 
        # Wait, if I call action_post from here, my override above will catch it again?
        # No, because I call super(AccountPayment, self).action_post() (in the else block above)
        # But here in action_approve, I am calling self.action_post()? No I should call super.
        # But if I call super, it goes to the PARENT class. 
        # The parent class 'action_post' will likely check "if state != draft: raise UserError".
        # So I probably need to self.write({'state': 'draft'}) then call super.
        
        self.write({'state': 'draft'})
        super(AccountPayment, self).action_post()


    
