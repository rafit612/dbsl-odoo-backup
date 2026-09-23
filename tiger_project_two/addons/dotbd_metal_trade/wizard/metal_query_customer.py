from odoo import api, fields, models
from odoo.exceptions import UserError


class MetalQueryCustomer(models.TransientModel):
    """Who is this for? Search by name or mobile, or create the contact, then carry out the decision."""
    _name = 'metal.query.customer'
    _description = 'Customer for the Order Query'

    query_id = fields.Many2one('metal.order.query', required=True, readonly=True)
    decision = fields.Selection([
        ('quote_available', 'Quotation for the Available Stock'),
        ('full_demand', 'Quotation for the Full Demand'),
        ('pre_order', 'Pre-Order Quotation'),
        ('cancelled', 'Cancel — Just Record the Demand'),
    ], required=True, readonly=True)
    mode = fields.Selection([('existing', 'Existing Customer'), ('new', 'New Customer')],
                            default='existing', required=True)
    partner_id = fields.Many2one('res.partner', 'Customer')
    partner_type = fields.Selection([('b2b', 'B2B'), ('b2c', 'B2C')], 'Customer Type', default='b2b', required=True)
    name = fields.Char('Name')
    phone = fields.Char('Mobile')
    email = fields.Char('E-mail')
    city = fields.Char('City')
    existing_phone = fields.Char('Mobile on File', related='partner_id.phone', readonly=True)
    summary = fields.Char('What Was Asked', compute='_compute_summary')

    @api.depends('query_id')
    def _compute_summary(self):
        for wizard in self:
            query = wizard.query_id
            wizard.summary = query and self.env._(
                '%(lines)s product(s) · asked %(asked)s · available %(available)s · short %(short)s',
                lines=len(query.line_ids), asked=query.asked_summary,
                available=query.available_summary, short=query.short_summary)

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        if self.partner_id:
            self.name = self.partner_id.name
            self.phone = self.partner_id.phone or self.phone
            self.email = self.partner_id.email or self.email

    def action_confirm(self):
        """Save or update the contact, then apply the decision on the query."""
        self.ensure_one()
        if self.mode == 'new':
            if not self.name:
                raise UserError(self.env._("Type the customer's name."))
            partner = self.env['res.partner'].create({
                'name': self.name, 'phone': self.phone or False, 'email': self.email or False,
                'city': self.city or False, 'company_type': 'company' if self.partner_type == 'b2b' else 'person',
                'customer_rank': 1,
            })
        else:
            partner = self.partner_id
            if not partner:
                raise UserError(self.env._("Choose the customer, or switch to New Customer."))
            # the person exists but the mobile was never filled in: keep what the seller typed
            values = {}
            if self.phone and not partner.phone:
                values['phone'] = self.phone
            if self.email and not partner.email:
                values['email'] = self.email
            if values:
                partner.write(values)
                partner.message_post(body=self.env._('Contact details completed from an order query.'))
        self.query_id.write({'partner_id': partner.id, 'partner_type': self.partner_type})
        return self.query_id._mt_apply(self.decision)
