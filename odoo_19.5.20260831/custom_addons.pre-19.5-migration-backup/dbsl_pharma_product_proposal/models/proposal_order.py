# -*- coding: utf-8 -*-
###############################################################################
#
#    Dot BD Solutions Limited
#
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited(<https://www.dotbdsolutions.com>)
#    Author: Rafiur Rahman Rafit(<https://rafit.dmanfashion.com>)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
###############################################################################
from odoo import api, fields, models


class ProposalOrder(models.Model):
    """Model to add Product Proposal order details"""
    _name = 'proposal.order'
    _description = 'Product Proposal order'

    proposal_product_id = fields.Many2one(
        comodel_name='pharma.product.proposal',
        help='Product proposal.')
    is_approved = fields.Boolean(
        string='Is Approved', related='proposal_product_id.is_approved')
    proposal_type = fields.Selection(string='Proposal Type', selection=[
        ('new_medicine', 'New Medicine Product'),
        ('generic_medicine', 'Generic Medicine'),
        ('medicine_variation', 'Medicine Variation'),
        ('otc_product', 'Over-the-Counter Product'),
        ('medical_device', 'Medical Device'),
        ('pharmaceutical_raw_material', 'Pharmaceutical Raw Material')],
                                        help='Type of pharmaceutical product proposal',
                                        required=True, default='new_medicine')
    product_ids = fields.Many2many(
        comodel_name='product.product',
        relation='proposal_order_product_rel',
        column1='order_id',
        column2='product_id',
        string='Related Products',
        help='Products related to this pharmaceutical proposal')
    description = fields.Text(string="Product Description",
                              help='Detailed pharmaceutical product description')
    therapeutic_area = fields.Char(string='Therapeutic Area')
    dosage_form = fields.Char(string='Dosage Form')
    strength = fields.Char(string='Strength/Concentration')
    indication = fields.Text(string='Medical Indication')
    contraindications = fields.Text(string='Contraindications')
    side_effects = fields.Text(string='Side Effects')
    storage_conditions = fields.Text(string='Storage Conditions')
    quantity = fields.Integer(string='Quantity', help='Product quantity')
    uom_id = fields.Many2one('uom.uom', string='Unit of Measure',
                             help='Product unit of measure from inventory UoM')
    partner_id = fields.Many2one(comodel_name='res.partner', string='Vendor',
                                 help='Vendor for the product proposal',
                                 readonly=False)
    recipe_details = fields.Text(string='Recipe Details',
                                 help='Detailed recipe information')
    regulatory_notes = fields.Text(string='Regulatory Notes',
                                   help='Notes for regulatory compliance')


    @api.onchange('product_ids')
    def _onchange_products(self):
        """Fetching product vendors from selected products"""
        vendors_list = []
        for product in self.product_ids:
            vendors_list.extend([seller.partner_id.id for seller in product.seller_ids])
        return {'domain': {'partner_id': [('id', 'in', list(set(vendors_list)))]}}
