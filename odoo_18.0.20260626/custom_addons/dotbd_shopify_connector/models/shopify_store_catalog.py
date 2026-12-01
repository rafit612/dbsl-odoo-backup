# -*- coding: utf-8 -*-
"""Catalogue: prices, markets, metafields and translations.

* **Sale price** — with a Sale Pricelist, Shopify's price is the pricelist
  price and the list price becomes the compare-at (crossed-out) price when
  higher. A compare-at price set on Shopify is kept on the variant.
* **Markets** — Load Markets reads the store's Shopify Markets (countries,
  catalog price list, currency). Each market maps to an Odoo pricelist
  (its prices go to the market's catalog: ``priceListFixedPricesAdd``), and
  to the company / branch its orders belong to. An order is matched to a
  market by its shipping country.
* **Metafields** — every product / customer metafield is kept on the record
  (Shopify Metafields), and mapped ones read into / written from Odoo fields.
* **Translations** — product name and description in the Odoo languages that
  match a published Shopify locale go to Shopify (``translationsRegister``)
  and come back from it.
"""
import json
import logging

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

MARKETS_QUERY = """query($first: Int!, $after: String) { markets(first: $first, after: $after) {
  pageInfo { hasNextPage endCursor } nodes { id name handle status
    conditions { regionsCondition { regions(first: 250) { nodes { ... on MarketRegionCountry { code } } } } }
    catalogs(first: 5) { nodes { id title ... on MarketCatalog { priceList { id currency } } } } } } }"""
FIXED_PRICES_ADD = """mutation($id: ID!, $prices: [PriceListPriceInput!]!) {
  priceListFixedPricesAdd(priceListId: $id, prices: $prices) { prices { variant { id } } userErrors { field message } } }"""
METAFIELDS_SET = """mutation($m: [MetafieldsSetInput!]!) { metafieldsSet(metafields: $m) {
  metafields { id } userErrors { field message } } }"""
LOCALES_QUERY = """{ shopLocales { locale primary published } }"""
TRANSLATABLE = """query($id: ID!) { translatableResource(resourceId: $id) {
  translatableContent { key value digest locale } } }"""
TRANSLATIONS = """query($id: ID!, $locale: String!) { translatableResource(resourceId: $id) {
  translations(locale: $locale) { key value } } }"""
TRANSLATIONS_REGISTER = """mutation($id: ID!, $t: [TranslationInput!]!) {
  translationsRegister(resourceId: $id, translations: $t) { translations { key } userErrors { field message } } }"""
BATCH = 250


class ShopifyMarket(models.Model):
    _name = 'dotbd.shopify.market'
    _description = 'Shopify Market'
    _order = 'store_id, name'

    store_id = fields.Many2one('dotbd.shopify.store', required=True, ondelete='cascade', index=True)
    name = fields.Char(required=True, readonly=True)
    market_gid = fields.Char(required=True, readonly=True)
    active_on_shopify = fields.Boolean(string='Active', readonly=True)
    country_ids = fields.Many2many('res.country', string='Countries', readonly=True)
    price_list_gid = fields.Char(string='Shopify Price List', readonly=True)
    currency_id = fields.Many2one('res.currency', readonly=True)
    pricelist_id = fields.Many2one('product.pricelist', string='Odoo Pricelist',
                                   help="Its prices are sent to the market's catalog, and its orders use it.")
    company_id = fields.Many2one('res.company', string='Company / Branch',
                                 help="Orders from this market belong to this company or branch.")

    _sql_constraints = [
        ('uniq', 'unique(store_id, market_gid)',
         'This market is already loaded.'),
    ]


class ShopifyMetafieldMap(models.Model):
    _name = 'dotbd.shopify.metafield.map'
    _description = 'Shopify Metafield Mapping'
    _order = 'store_id, applies_to, namespace, key'

    store_id = fields.Many2one('dotbd.shopify.store', required=True, ondelete='cascade', index=True)
    applies_to = fields.Selection([('product', 'Products'), ('customer', 'Customers')], required=True, default='product')
    namespace = fields.Char(required=True, default='custom')
    key = fields.Char(required=True)
    metafield_type = fields.Char(string='Shopify Type', default='single_line_text_field', required=True,
                                 help="e.g. single_line_text_field, multi_line_text_field, number_integer, "
                                      "number_decimal, boolean, date.")
    field_id = fields.Many2one('ir.model.fields', string='Odoo Field', required=True, ondelete='cascade',
                               domain="[('model', '=', applies_to == 'product' and 'product.template' or 'res.partner'),"
                                      " ('ttype', 'in', ('char', 'text', 'html', 'integer', 'float', 'boolean', 'date', "
                                      "'selection', 'monetary')), ('readonly', '=', False)]")
    direction = fields.Selection([('import', 'Shopify → Odoo'), ('export', 'Odoo → Shopify'), ('both', 'Both ways')],
                                 default='both', required=True)

    def _to_odoo(self, value):
        ftype = self.field_id.ttype
        if value in (None, ''):
            return False
        if ftype == 'integer':
            return int(float(value))
        if ftype in ('float', 'monetary'):
            return float(value)
        if ftype == 'boolean':
            return str(value).lower() in ('true', '1', 'yes')
        return value

    def _to_shopify(self, value):
        if value in (False, None):
            return None
        if self.field_id.ttype == 'boolean':
            return 'true' if value else 'false'
        return str(value)


class ShopifyStore(models.Model):
    _inherit = 'dotbd.shopify.store'

    sale_pricelist_id = fields.Many2one('product.pricelist', string='Sale Pricelist',
                                        help="Shopify shows this pricelist's price; the list price is the "
                                             "crossed-out compare-at price when higher.")
    market_ids = fields.One2many('dotbd.shopify.market', 'store_id', string='Markets')
    metafield_map_ids = fields.One2many('dotbd.shopify.metafield.map', 'store_id', string='Metafield Mapping')
    translate_products = fields.Boolean(string='Translate Products', default=True,
                                        help="Name and description in the Odoo languages matching a published "
                                             "Shopify locale, both ways.")

    # ------------------------------------------------------------ prices --
    def _variant_payload(self, product, option_values):
        values = super()._variant_payload(product, option_values)
        if self.sale_pricelist_id:
            price = self.sale_pricelist_id._get_product_price(product, 1.0)
            values['price'] = '%.2f' % price
            values['compareAtPrice'] = '%.2f' % product.lst_price if product.lst_price > price + 0.004 else None
        return values

    def _bind_variant(self, product, variant):
        super()._bind_variant(product, variant)
        compare = variant.get('compareAtPrice')
        if 'shopify_compare_at_price' in product._fields:
            product.with_context(shopify_from_store=True).shopify_compare_at_price = self._to_float(compare)

    # ----------------------------------------------------------- markets --
    def action_load_markets(self):
        self.ensure_one()
        log = self.with_company(self.company_id)._run('other', self._load_markets)
        return self._notify(_('Markets'), log.message)

    def _load_markets(self):
        Market = self.env['dotbd.shopify.market']
        Country = self.env['res.country']
        Currency = self.env['res.currency'].with_context(active_test=False)
        for node in self._client().paginate(MARKETS_QUERY, ['markets'], page_size=20):
            codes = [r['code'] for r in ((((node.get('conditions') or {}).get('regionsCondition') or {})
                                          .get('regions') or {}).get('nodes') or []) if r.get('code')]
            catalog = next((c for c in (node.get('catalogs') or {}).get('nodes') or [] if c.get('priceList')), None)
            values = {'name': node['name'], 'active_on_shopify': node.get('status') == 'ACTIVE',
                      'country_ids': [Command.set(Country.search([('code', 'in', codes)]).ids)],
                      'price_list_gid': catalog and catalog['priceList']['id'] or False,
                      'currency_id': catalog and Currency.search([('name', '=', catalog['priceList']['currency'])],
                                                                 limit=1).id or False}
            market = Market.search([('store_id', '=', self.id), ('market_gid', '=', node['id'])], limit=1)
            if market:
                market.write(values)
            else:
                Market.create(dict(values, store_id=self.id, market_gid=node['id'], company_id=self.company_id.id))
        return {'record_count': len(self.market_ids),
                'message': _('%(n)s markets: %(names)s', n=len(self.market_ids),
                             names=', '.join(self.market_ids.mapped('name')))}

    def _auto_setup_steps(self):
        steps = super()._auto_setup_steps()
        return steps[:-1] + [(_('Load markets'), self._load_markets)] + steps[-1:]

    def action_push_market_prices(self):
        self.ensure_one()
        log = self.with_company(self.company_id)._run('product', self._push_market_prices)
        return self._log_notice(log, _('Market prices sent'))

    def _push_market_prices(self):
        markets = self.market_ids.filtered(lambda m: m.pricelist_id and m.price_list_gid)
        if not markets:
            raise UserError(_('Map a market with a catalog price list to an Odoo pricelist first.'))
        Binding = self.env['dotbd.shopify.binding']
        variants = Binding.search([('store_id', '=', self.id), ('model_name', '=', 'product.product')])
        client = self._client()
        sent = 0
        for market in markets:
            currency = market.currency_id.name or market.pricelist_id.currency_id.name
            prices = []
            for binding in variants:
                product = binding._odoo_record()
                if not product or product.product_tmpl_id.shopify_exclude:
                    continue
                price = market.pricelist_id._get_product_price(product, 1.0)
                prices.append({'variantId': binding.shopify_gid,
                               'price': {'amount': '%.2f' % price, 'currencyCode': currency}})
            for start in range(0, len(prices), BATCH):
                client.mutate(FIXED_PRICES_ADD, {'id': market.price_list_gid, 'prices': prices[start:start + BATCH]},
                              'priceListFixedPricesAdd')
            sent += len(prices)
        return {'record_count': sent, 'updated_count': sent,
                'message': _('%(n)s prices to %(m)s', n=sent, m=', '.join(markets.mapped('name')))}

    def _order_market(self, node):
        address = node.get('shippingAddress') or node.get('billingAddress') or {}
        code = address.get('countryCodeV2')
        return self.market_ids.filtered(lambda m: code and code in m.country_ids.mapped('code'))[:1]

    def _order_pricelist(self, node):
        market = self._order_market(node)
        code = self._order_currency_code(node)
        if market.pricelist_id and market.pricelist_id.currency_id.name == code:
            return market.pricelist_id
        return super()._order_pricelist(node)

    def _order_values(self, node):
        values = super()._order_values(node)
        market = self._order_market(node)
        if values and market.company_id and market.company_id != self.company_id:
            values['company_id'] = market.company_id.id
        return values

    # -------------------------------------------------------- metafields --
    def _metafield_maps(self, applies_to, directions):
        return self.metafield_map_ids.filtered(lambda m: m.applies_to == applies_to and m.direction in directions)

    def _apply_metafields(self, record, node, applies_to):
        metafields = ((node.get('metafields') or {}).get('nodes')) or []
        if 'shopify_metafields' in record._fields:
            raw = {'%s.%s' % (m['namespace'], m['key']): m['value'] for m in metafields}
            if raw != (record.shopify_metafields or {}):
                record.with_context(shopify_from_store=True).shopify_metafields = raw
        values = {}
        by_key = {(m['namespace'], m['key']): m['value'] for m in metafields}
        for mapping in self._metafield_maps(applies_to, ('import', 'both')):
            if (mapping.namespace, mapping.key) in by_key:
                values[mapping.field_id.name] = mapping._to_odoo(by_key[(mapping.namespace, mapping.key)])
        if values:
            record.with_context(shopify_from_store=True).write(values)

    def _metafields_payload(self, record, applies_to, owner_gid=None):
        payload = []
        for mapping in self._metafield_maps(applies_to, ('export', 'both')):
            value = mapping._to_shopify(record[mapping.field_id.name])
            if value is None:
                continue
            item = {'namespace': mapping.namespace, 'key': mapping.key, 'type': mapping.metafield_type, 'value': value}
            if owner_gid:
                item['ownerId'] = owner_gid
            payload.append(item)
        return payload

    def _import_product_record(self, node):
        outcome = super()._import_product_record(node)
        if outcome in ('created', 'updated'):
            template = self.env['dotbd.shopify.binding'].with_context(active_test=False).find(
                self, 'product.template', node['id'])
            if template:
                self._apply_metafields(template, node, 'product')
                if self.translate_products and not self.env.context.get('shopify_skip_translations'):
                    self._import_translations(template, node['id'])
        return outcome

    def _import_customer_record(self, node):
        outcome = super()._import_customer_record(node)
        partner = self.env['dotbd.shopify.binding'].with_context(active_test=False).find(self, 'res.partner', node['id'])
        if partner:
            self._apply_metafields(partner, node, 'customer')
        return outcome

    def _product_payload(self, template, status=None, new=False):
        payload = super()._product_payload(template, status=status, new=new)
        metafields = self._metafields_payload(template, 'product')
        if metafields:
            payload['metafields'] = metafields
        return payload

    def _export_product(self, template, status=None):
        node = super()._export_product(template, status=status)
        if node and self.translate_products:
            self._export_translations(template, node['id'])
        return node

    def _export_customer(self, partner):
        customer = super()._export_customer(partner)
        metafields = self._metafields_payload(partner, 'customer', owner_gid=customer['id'])
        if metafields:
            self._client().mutate(METAFIELDS_SET, {'m': metafields}, 'metafieldsSet')
        return customer

    # ------------------------------------------------------ translations --
    def _translation_langs(self):
        """{Shopify locale: Odoo lang code} for the published, non-primary
        Shopify locales that have an active Odoo language."""
        cache = self.env.cr.cache.setdefault('dotbd_shopify_locales', {})
        if self.id in cache:
            return cache[self.id]
        locales = self._client().query(LOCALES_QUERY)['shopLocales']
        langs = self.env['res.lang'].search([])
        result = {}
        for locale in locales:
            if locale['primary'] or not locale['published']:
                continue
            lang = langs.filtered(lambda l: l.iso_code == locale['locale'] or l.code.split('_')[0] == locale['locale']
                                  or l.code.replace('_', '-') == locale['locale'])[:1]
            if lang:
                result[locale['locale']] = lang.code
        cache[self.id] = result
        return result

    def _export_translations(self, template, product_gid):
        langs = self._translation_langs()
        if not langs:
            return 0
        client = self._client()
        content = {c['key']: c for c in client.query(TRANSLATABLE, {'id': product_gid})['translatableResource']
                   ['translatableContent']}
        sent = 0
        for locale, lang in langs.items():
            local = template.with_context(lang=lang)
            translations = []
            for key, value in (('title', local.name), ('body_html', str(local.shopify_description or ''))):
                if key in content and value and value != content[key]['value']:
                    translations.append({'locale': locale, 'key': key, 'value': value,
                                         'translatableContentDigest': content[key]['digest']})
            if translations:
                client.mutate(TRANSLATIONS_REGISTER, {'id': product_gid, 't': translations}, 'translationsRegister')
                sent += len(translations)
        return sent

    def _import_translations(self, template, product_gid):
        langs = self._translation_langs()
        client = self._client()
        for locale, lang in langs.items():
            translations = client.query(TRANSLATIONS, {'id': product_gid, 'locale': locale})['translatableResource']
            values = {}
            for item in (translations or {}).get('translations') or []:
                if item['key'] == 'title' and item['value']:
                    values['name'] = item['value']
                elif item['key'] == 'body_html' and item['value']:
                    values['shopify_description'] = item['value']
            if values:
                template.with_context(lang=lang, shopify_from_store=True).write(values)


class ProductProduct(models.Model):
    _inherit = 'product.product'

    shopify_compare_at_price = fields.Float(string='Shopify Compare-at Price', digits='Product Price',
                                            help="The crossed-out price on Shopify.")


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    shopify_metafields = fields.Json(string='Shopify Metafields', readonly=True, copy=False)
    shopify_metafields_text = fields.Text(string='Shopify Metafields', compute='_compute_shopify_metafields_text')

    @api.depends('shopify_metafields')
    def _compute_shopify_metafields_text(self):
        for record in self:
            record.shopify_metafields_text = json.dumps(record.shopify_metafields, indent=1, ensure_ascii=False) \
                if record.shopify_metafields else False

    def write(self, vals):
        result = super().write(vals)
        if not self.env.context.get('shopify_from_store'):
            mapped = set(self.env['dotbd.shopify.metafield.map'].sudo().search([
                ('applies_to', '=', 'product'), ('direction', 'in', ('export', 'both'))]).field_id.mapped('name'))
            if mapped & set(vals):
                self._shopify_queue_changed()
        return result


class ResPartner(models.Model):
    _inherit = 'res.partner'

    shopify_metafields = fields.Json(string='Shopify Metafields', readonly=True, copy=False)
    shopify_metafields_text = fields.Text(string='Shopify Metafields', compute='_compute_shopify_metafields_text')

    @api.depends('shopify_metafields')
    def _compute_shopify_metafields_text(self):
        for record in self:
            record.shopify_metafields_text = json.dumps(record.shopify_metafields, indent=1, ensure_ascii=False) \
                if record.shopify_metafields else False
