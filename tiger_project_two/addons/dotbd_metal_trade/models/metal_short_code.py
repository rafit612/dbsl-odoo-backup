import re

from odoo import api, fields, models
from odoo.fields import Domain


def code_key(text):
    """BM06-201-4F, bm06 201 4f and bm062014f are the same code."""
    return re.sub(r'[\W_]', '', text or '').upper()


def purchase_code_domain(text):
    """Every word typed is in the purchase code: 6k 2b finds "6K with 2B"."""
    words = (text or '').split()[:6]
    return Domain.AND([[('mt_purchase_code', 'ilike', word)] for word in words]) if words else Domain.FALSE


class ProductTemplate(models.Model):
    """A product with variants has one short code (BM); each variant's is built from it and its attribute values, in
    the order of the attribute lines: BM06-201-4F. Odoo hides the Internal Reference of such a product, so the code
    needs its own field on the main page (client 2026-11-01)."""
    _inherit = 'product.template'

    mt_short_code = fields.Char(
        'Short Code', copy=False, tracking=True,
        help="The code of this product, e.g. BM. Each variant gets it with its values: BM06-201-4F. New variants get "
             "theirs by themselves. Salespeople can type the code with or without the dashes.")

    mt_purchase_code = fields.Char('Purchase Code', compute='_compute_mt_purchase_code',
                                   inverse='_inverse_mt_purchase_code', search='_search_mt_purchase_code',
                                   help="The code the purchase team and the supplier know this product by, e.g. 6K with "
                                        "2B. With variants, each variant has its own.")

    @api.depends('product_variant_ids.mt_purchase_code')
    def _compute_mt_purchase_code(self):
        self._compute_template_field_from_variant_field('mt_purchase_code')

    def _inverse_mt_purchase_code(self):
        self._set_product_variant_field('mt_purchase_code')

    def _search_mt_purchase_code(self, operator, value):
        return [('product_variant_ids.mt_purchase_code', operator, value)]

    @api.model
    def _mt_clean_code(self, code):
        return re.sub(r'\s+', '', code or '').upper() or False

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('mt_short_code'):
                vals['mt_short_code'] = self._mt_clean_code(vals['mt_short_code'])
        templates = super().create(vals_list)
        # the variant did not exist yet when the field's inverse ran
        for template, vals in zip(templates, vals_list):
            if vals.get('mt_purchase_code') and len(template.product_variant_ids) == 1:
                template.product_variant_ids.mt_purchase_code = vals['mt_purchase_code']
        return templates

    def write(self, vals):
        old = {}
        if 'mt_short_code' in vals:
            vals = dict(vals, mt_short_code=self._mt_clean_code(vals['mt_short_code']))
            old = {template.id: template.mt_short_code for template in self}
        result = super().write(vals)
        if old:
            for template in self:
                template._mt_apply_short_code(old.get(template.id))
        return result

    def _create_variant_ids(self):
        """New variants take their code as soon as they exist."""
        result = super()._create_variant_ids()
        self.filtered('mt_short_code')._mt_apply_short_code()
        return result

    def _mt_apply_short_code(self, old_base=None):
        """Give the variants their code: empty ones, and those still on the code of the old base. A code typed by hand
        stays. Returns (variants done, variants that keep another code)."""
        done = kept = self.env['product.product']
        for template in self.filtered('mt_short_code'):
            for variant in template.with_context(active_test=False).product_variant_ids:
                code = variant._mt_variant_code(template.mt_short_code)
                if variant.default_code in (False, '', code) or (
                        old_base and variant.default_code == variant._mt_variant_code(old_base)):
                    if variant.default_code != code:
                        variant.default_code = code
                    done |= variant
                else:
                    kept |= variant
        return done, kept

    def _mt_suggest_short_code(self):
        """The initials of the name (Both Mirror: BM), with a number when another product has them."""
        self.ensure_one()
        words = re.findall(r'[^\W_]+', self.name or '')
        base = (''.join(word[0] for word in words) if len(words) > 1 else ''.join(words)[:3]).upper() or 'P'
        Template = self.with_context(active_test=False).sudo()
        code, number = base, 1
        while Template.search_count([('mt_short_code', '=', code), ('id', '!=', self.id)]):
            number += 1
            code = '%s%d' % (base, number)
        return code

    def action_mt_auto_short_code(self):
        """The button on the main page: a code for the product if it has none, then for all its variants."""
        done = kept = self.env['product.product']
        for template in self:
            if not template.mt_short_code:
                template.mt_short_code = template._mt_suggest_short_code()
            variants, others = template._mt_apply_short_code()
            done |= variants
            kept |= others
        message = self.env._('%(count)s variant(s) have their code, e.g. %(code)s.',
                             count=len(done), code=done[:1].default_code or '-')
        if kept:
            message += ' ' + self.env._('%s kept a code typed before: clear it to replace it.', len(kept))
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success', 'sticky': False, 'title': self.env._('Short codes ready'),
                       'message': message, 'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }

    def mt_code_match(self, term):
        """What a typed code says about this product: one variant, or the values to start the configurator on."""
        self.ensure_one()
        key = code_key(term)
        if not key or len(self.product_variant_ids) < 2:
            return {}
        matches = self.product_variant_ids.filtered(lambda p: (p.mt_code_key or '').startswith(key))
        if not matches:
            matches = self.product_variant_ids.filtered_domain(purchase_code_domain(term))
        if not matches:
            return {}
        if len(matches) == 1:
            return {'product_id': matches.id, 'product_name': matches.display_name}
        return {'ptav_ids': matches[0].product_template_attribute_value_ids.ids}


class ProductProduct(models.Model):
    _inherit = 'product.product'

    mt_purchase_code = fields.Char('Purchase Code', index='btree_not_null', tracking=True,
                                   help="The code the purchase team and the supplier know this variant by, e.g. 6K with "
                                        "2B. Type it on a purchase order line to find the variant.")
    mt_code_key = fields.Char('Code to Search', compute='_compute_mt_code_key', store=True, index=True,
                              help="The short code without dashes or spaces.")

    @api.depends('default_code')
    def _compute_mt_code_key(self):
        for product in self:
            product.mt_code_key = code_key(product.default_code) or False

    def _mt_variant_code(self, base):
        """BM + 06 + -201 + -4F: the first value joins the code, the others follow a dash."""
        self.ensure_one()
        values = self.product_template_attribute_value_ids.sorted(
            lambda ptav: (ptav.attribute_line_id.sequence, ptav.attribute_line_id.id))
        names = [re.sub(r'\s+', '', ptav.name or '').upper() for ptav in values]
        if not names:
            return base
        return '-'.join([base + names[0]] + names[1:])

    @api.readonly
    def _search_display_name(self, operator, value):
        domain = super()._search_display_name(operator, value)
        key = code_key(value) if isinstance(value, str) and operator in ('ilike', '=ilike') else ''
        if not key:
            return domain
        return Domain.OR([domain, [('mt_code_key', '=like', key + '%')], purchase_code_domain(value)])

    @api.model
    def name_search(self, name='', domain=None, operator='ilike', limit=100):
        """Codes first, typed with or without the dashes: bm06, bm06-201, bm062014f. Purchase lines and every other
        product box search through here."""
        result = super().name_search(name, domain, operator, limit)
        key = code_key(name) if operator in ('ilike', '=ilike') else ''
        if not key:
            return result
        products = self.search_fetch(
            Domain(domain or Domain.TRUE) & (Domain('mt_code_key', '=like', key + '%') | purchase_code_domain(name)),
            ['display_name'], order='mt_code_key', limit=limit)
        found = [(product.id, product.display_name) for product in products.sudo()]
        rest = [row for row in result if row[0] not in products.ids]
        return (found + rest)[:limit] if limit else found + rest


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    mt_purchase_code = fields.Char(related='product_id.mt_purchase_code', string='Purchase Code')
