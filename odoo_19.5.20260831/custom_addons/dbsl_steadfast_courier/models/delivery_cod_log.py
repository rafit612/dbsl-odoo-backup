# -*- coding: utf-8 -*-

from odoo import models, fields, api, _


class DeliveryCodLog(models.Model):
    _name = 'delivery.cod.log'
    _description = 'COD Charge Tracking Log'
    _order = 'create_date desc'
    _rec_name = 'display_name'

    display_name = fields.Char(string='Reference', compute='_compute_display_name', store=True)

    # Order Information
    order_id = fields.Many2one('sale.order', string='Sale Order', required=True)
    partner_id = fields.Many2one('res.partner', string='Customer', related='order_id.partner_id', store=True)

    # COD Details
    cod_amount = fields.Float(string='COD Amount (BDT)', required=True)
    cod_charge = fields.Float(string='COD Charge (BDT)', required=True)
    cod_percentage = fields.Float(string='COD Percentage (%)', help="Percentage of COD amount charged as fee")

    # Delivery Information
    location_type = fields.Selection([
        ('inside_dhaka', 'Inside Dhaka'),
        ('outside_dhaka', 'Outside Dhaka'),
        ('suburban', 'Suburban'),
    ], string='Location Type')

    # Status and Notes
    status = fields.Selection([
        ('calculated', 'Calculated'),
        ('charged', 'Charged to Customer'),
        ('paid', 'Paid to Courier'),
        ('reconciled', 'Reconciled'),
    ], string='Status', default='calculated')

    notes = fields.Text(string='Notes')
    courier = fields.Selection([
        ('steadfast', 'Steadfast'),
        ('pathao', 'Pathao'),
        ('redx', 'RedX'),
        ('universal', 'Universal'),
    ], string='Courier', default='universal')

    # System fields
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
    create_date = fields.Datetime(string='Created On', readonly=True)
    create_uid = fields.Many2one('res.users', string='Created By', readonly=True)

    @api.depends('order_id.name', 'cod_amount', 'cod_charge')
    def _compute_display_name(self):
        for record in self:
            if record.order_id:
                record.display_name = f"{record.order_id.name} - COD ৳{record.cod_amount:.2f} (Charge: ৳{record.cod_charge:.2f})"
            else:
                record.display_name = f"COD Log - ৳{record.cod_amount:.2f}"

    def action_mark_charged(self):
        """Mark COD as charged to customer"""
        self.write({'status': 'charged'})
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }

    def action_mark_paid(self):
        """Mark COD charge as paid to courier"""
        self.write({'status': 'paid'})
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }

    def action_reconcile(self):
        """Mark COD as reconciled"""
        self.write({'status': 'reconciled'})
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }