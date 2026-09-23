# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class DeliveryPriceAdjustmentWizard(models.TransientModel):
    _name = 'delivery.price.adjustment.wizard'
    _description = 'Bulk Delivery Price Adjustment'

    # Adjustment Type
    adjustment_type = fields.Selection([
        ('location_wise', 'Location-wise Adjustment'),
        ('weight_wise', 'Weight Charge Adjustment'),
        ('cod_wise', 'COD Charge Adjustment'),
        ('percentage', 'Percentage Adjustment (All Prices)'),
    ], string='Adjustment Type', required=True, default='location_wise')

    # Location-wise adjustments
    location_type = fields.Selection([
        ('inside_dhaka', 'Inside Dhaka'),
        ('outside_dhaka', 'Outside Dhaka'),
        ('suburban', 'Suburban'),
        ('all_locations', 'All Locations'),
    ], string='Apply to Location')

    # Adjustment values
    base_price_adjustment = fields.Float(string='Base Price Adjustment (BDT)')
    weight_charge_adjustment = fields.Float(string='Weight Charge per KG Adjustment (BDT)')
    cod_percentage_adjustment = fields.Float(string='COD Percentage Adjustment (%)')
    percentage_adjustment = fields.Float(string='Overall Percentage Increase/Decrease (%)')

    # Preview
    affected_rules_count = fields.Integer(string='Affected Rules', compute='_compute_affected_rules', store=False)
    preview_text = fields.Text(string='Preview Changes', compute='_compute_preview', store=False)

    @api.depends('adjustment_type', 'location_type', 'base_price_adjustment', 'weight_charge_adjustment', 'cod_percentage_adjustment', 'percentage_adjustment')
    def _compute_affected_rules(self):
        for record in self:
            domain = []
            if record.adjustment_type == 'location_wise' and record.location_type != 'all_locations':
                domain.append(('location_type', '=', record.location_type))

            rules = self.env['courier.pricing'].search(domain)
            record.affected_rules_count = len(rules)

    @api.depends('adjustment_type', 'location_type', 'affected_rules_count', 'base_price_adjustment', 'weight_charge_adjustment', 'cod_percentage_adjustment', 'percentage_adjustment')
    def _compute_preview(self):
        for record in self:
            if not record.affected_rules_count:
                record.preview_text = "No rules will be affected with current settings."
                continue

            preview_lines = [f"Will affect {record.affected_rules_count} pricing rules:\n"]

            if record.adjustment_type == 'location_wise':
                location_name = dict(record._fields['location_type'].selection).get(record.location_type, 'All Locations')
                preview_lines.append(f"📍 Location: {location_name}")

                if record.base_price_adjustment:
                    preview_lines.append(f"• Base Price: {'+'if record.base_price_adjustment > 0 else ''}{record.base_price_adjustment} BDT")
                if record.weight_charge_adjustment:
                    preview_lines.append(f"• Weight Charge per KG: {'+'if record.weight_charge_adjustment > 0 else ''}{record.weight_charge_adjustment} BDT")
                if record.cod_percentage_adjustment:
                    preview_lines.append(f"• COD Percentage: {'+'if record.cod_percentage_adjustment > 0 else ''}{record.cod_percentage_adjustment}%")

            elif record.adjustment_type == 'weight_wise':
                preview_lines.append(f"⚖️ Weight Charge Adjustment: {'+'if record.weight_charge_adjustment > 0 else ''}{record.weight_charge_adjustment} BDT per KG")

            elif record.adjustment_type == 'cod_wise':
                preview_lines.append(f"💰 COD Charge Adjustment: {'+'if record.cod_percentage_adjustment > 0 else ''}{record.cod_percentage_adjustment}%")

            elif record.adjustment_type == 'percentage':
                preview_lines.append(f"📊 Overall Price Adjustment: {'+'if record.percentage_adjustment > 0 else ''}{record.percentage_adjustment}%")

            record.preview_text = '\n'.join(preview_lines)

    def action_apply_adjustment(self):
        """Apply the pricing adjustments"""
        if not self.affected_rules_count:
            raise ValidationError(_("No pricing rules will be affected. Please adjust your settings."))

        # Get affected rules
        domain = []
        if self.adjustment_type == 'location_wise' and self.location_type != 'all_locations':
            domain.append(('location_type', '=', self.location_type))

        rules = self.env['courier.pricing'].search(domain)

        if not rules:
            raise ValidationError(_("No pricing rules found to update."))

        updated_count = 0

        for rule in rules:
            updates = {}

            if self.adjustment_type == 'location_wise':
                if self.base_price_adjustment:
                    new_base_price = rule.base_price + self.base_price_adjustment
                    updates['base_price'] = max(new_base_price, 0)  # Prevent negative prices

                if self.weight_charge_adjustment:
                    new_weight_charge = rule.price_per_kg + self.weight_charge_adjustment
                    updates['price_per_kg'] = max(new_weight_charge, 0)

                if self.cod_percentage_adjustment:
                    new_cod_percentage = rule.cod_charge_percent + self.cod_percentage_adjustment
                    updates['cod_charge_percent'] = max(new_cod_percentage, 0)

            elif self.adjustment_type == 'weight_wise':
                if self.weight_charge_adjustment:
                    new_weight_charge = rule.price_per_kg + self.weight_charge_adjustment
                    updates['price_per_kg'] = max(new_weight_charge, 0)

            elif self.adjustment_type == 'cod_wise':
                if self.cod_percentage_adjustment:
                    new_cod_percentage = rule.cod_charge_percent + self.cod_percentage_adjustment
                    updates['cod_charge_percent'] = max(new_cod_percentage, 0)

            elif self.adjustment_type == 'percentage':
                if self.percentage_adjustment:
                    multiplier = 1 + (self.percentage_adjustment / 100)
                    updates['base_price'] = max(rule.base_price * multiplier, 0)
                    updates['price_per_kg'] = max(rule.price_per_kg * multiplier, 0)

            if updates:
                rule.write(updates)
                updated_count += 1

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Pricing Updated Successfully'),
                'message': _('%d pricing rules have been updated with new rates.') % updated_count,
                'type': 'success',
                'sticky': True,
            }
        }

    def action_reset_to_defaults(self):
        """Reset all pricing to default values"""
        # Delete all existing rules
        existing_rules = self.env['courier.pricing'].search([])
        existing_rules.unlink()

        # Load default pricing
        self.env['courier.pricing'].load_default_courier_pricing_data()

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Pricing Reset Complete'),
                'message': _('All pricing rules have been reset to default values.'),
                'type': 'success',
                'sticky': True,
            }
        }