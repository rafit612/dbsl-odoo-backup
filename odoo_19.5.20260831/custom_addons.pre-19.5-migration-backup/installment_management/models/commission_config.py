# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class CommissionConfiguration(models.Model):
    """Commission Configuration - Main settings for commission system"""
    _name = 'commission.config'
    _description = 'Commission Configuration'

    name = fields.Char(string='Configuration Name', required=True, default='Commission Settings')
    active = fields.Boolean(string='Active', default=True)

    # Commission Calculation Method
    commission_method = fields.Selection([
        ('product', 'Product-Based Commission'),
        ('category', 'Category-Based Commission'),
        ('hierarchy', 'Hierarchical Commission (Main Method)'),
        ('mixed', 'Mixed (Product + Hierarchy)'),
    ], string='Commission Method', required=True, default='hierarchy',
       help='Main method for calculating commission')

    # Commission Base
    commission_base = fields.Selection([
        ('revenue', 'Revenue (Sales Amount)'),
        ('profit', 'Profit (Sales - Cost)'),
    ], string='Commission Base', required=True, default='revenue',
       help='Calculate commission on revenue or profit')

    # Hierarchical Commission Settings
    enable_hierarchical = fields.Boolean(
        string='Enable Hierarchical Commission',
        default=True,
        help='Enable commission for employee hierarchy (SM→ASM→Manager→GM→CEO)'
    )
    max_hierarchy_levels = fields.Integer(
        string='Max Hierarchy Levels',
        default=0,
        help='Maximum levels in hierarchy to get commission. 0 = unlimited (traverse the full reporting chain, e.g. up to CEO regardless of depth).'
    )

    # Target Settings
    enable_targets = fields.Boolean(string='Enable Targets', default=True)
    target_type = fields.Selection([
        ('amount', 'Sales Amount Target'),
        ('quantity', 'Total Quantity Target'),
        ('product_quantity', 'Product-wise Quantity Target'),
    ], string='Target Type', default='amount')

    # Commission Withdrawal
    min_withdrawal_amount = fields.Monetary(
        string='Minimum Withdrawal Amount',
        currency_field='currency_id',
        default=1000.0,
        help='Minimum amount required to withdraw commission'
    )
    enable_partial_withdrawal = fields.Boolean(
        string='Allow Partial Withdrawal',
        default=True
    )

    # Notifications
    send_commission_sms = fields.Boolean(
        string='Send Commission SMS',
        default=True,
        help='Send SMS when commission is earned'
    )
    send_withdrawal_sms = fields.Boolean(
        string='Send Withdrawal SMS',
        default=True,
        help='Send SMS when commission is withdrawn'
    )

    # Auto-generation
    auto_generate_invoice = fields.Boolean(
        string='Auto-Generate Withdrawal Invoice',
        default=True,
        help='Automatically generate invoice on withdrawal'
    )

    # Cron Job Settings
    enable_commission_cron = fields.Boolean(
        string='Enable Auto Commission Generation (Cron)',
        default=False,
        help='Enable scheduled commission generation via cron job for paid/in-payment invoices'
    )
    commission_cron_interval_days = fields.Integer(
        string='Commission Check Interval (Days)',
        default=1,
        help='How often to check for paid invoices and generate commissions (in days)'
    )

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        default=lambda self: self.env.company.currency_id
    )
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company
    )

    @api.constrains('active')
    def _check_unique_active_config(self):
        """Ensure only one active configuration exists per company"""
        for record in self:
            if record.active:
                existing = self.search([
                    ('active', '=', True),
                    ('company_id', '=', record.company_id.id),
                    ('id', '!=', record.id),
                ])
                if existing:
                    raise ValidationError(_('Only one active configuration is allowed per company!'))

    @api.model
    def get_active_config(self):
        """Get commission configuration from system parameters"""
        ICP = self.env['ir.config_parameter'].sudo()

        # Create a namespace object to hold configuration values
        class Config:
            pass

        config = Config()
        config.commission_method = ICP.get_param('installment_management.commission_method', 'hierarchy')
        config.commission_base = ICP.get_param('installment_management.commission_base', 'revenue')
        config.enable_hierarchical = ICP.get_param('installment_management.enable_hierarchical', 'True') == 'True'
        config.max_hierarchy_levels = int(ICP.get_param('installment_management.max_hierarchy_levels', '0'))  # 0 = unlimited
        config.enable_targets = ICP.get_param('installment_management.enable_targets', 'False') == 'True'
        config.target_type = ICP.get_param('installment_management.target_type', 'amount')
        config.min_withdrawal_amount = float(ICP.get_param('installment_management.min_withdrawal_amount', '1000.0'))
        config.enable_partial_withdrawal = ICP.get_param('installment_management.enable_partial_withdrawal', 'True') == 'True'
        config.send_commission_sms = ICP.get_param('installment_management.send_commission_sms', 'True') == 'True'
        config.send_withdrawal_sms = ICP.get_param('installment_management.send_withdrawal_sms', 'True') == 'True'
        config.auto_generate_invoice = ICP.get_param('installment_management.auto_generate_invoice', 'True') == 'True'
        config.enable_commission_cron = ICP.get_param('installment_management.enable_commission_cron', 'False') == 'True'
        config.commission_cron_interval_days = int(ICP.get_param('installment_management.commission_cron_interval_days', '1'))

        return config
