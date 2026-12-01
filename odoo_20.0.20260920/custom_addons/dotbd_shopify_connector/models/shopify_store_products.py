# -*- coding: utf-8 -*-
"""Products both ways.

Shopify → Odoo: a product becomes a product.template; its options become
Odoo attributes and each Shopify variant is matched to the Odoo variant with
the same option values (or the single variant of a product without options).
SKU, barcode, price, product type (→ category under the store's root), tags,
vendor, SEO title/description, status and the main image come along.

Odoo → Shopify: ``productSet`` creates or updates the product with all its
variants in one call (checked against the 2026-10 schema: variant barcodes
are a list, ``optionValues`` name the option, the webhook address is
``uri``). A new product is published to the Online Store sales channel and
arrives as Draft or Active (store option).

Variant prices: Odoo prices a variant as list price + the extras of its
attribute values. On import the lowest Shopify price is the list price and,
for a product with one option, each value gets its own extra; a product with
several options whose prices do not follow one option keeps the lowest
price (noted on the product).
"""
import base64
import logging

import requests

from odoo import Command, _, fields, models
from odoo.exceptions import UserError


_logger = logging.getLogger(__name__)

PRODUCT_FIELDS = """
  id legacyResourceId title handle status descriptionHtml description vendor productType tags updatedAt
  hasOnlyDefaultVariant hasVariantsThatRequiresComponents seo { title description }
  featuredMedia { id preview { image { url } } }
  options { name position values }
  metafields(first: 30) { nodes { namespace key type value } }
  variants(first: 100) { nodes { id sku price compareAtPrice
    barcodes(first: 1) { nodes { value } }
    selectedOptions { name value }
    inventoryItem { id tracked measurement { weight { value unit } } } } }
"""
PRODUCTS_QUERY = """query($first: Int!, $after: String, $query: String) {
  products(first: $first, after: $after, query: $query) {
    pageInfo { hasNextPage endCursor } nodes { %s } } }""" % PRODUCT_FIELDS
PRODUCT_QUERY = """query($id: ID!) { product(id: $id) { %s } }""" % PRODUCT_FIELDS
PRODUCT_SET = """mutation($input: ProductSetInput!, $identifier: ProductSetIdentifiers) {
  productSet(input: $input, identifier: $identifier, synchronous: true) {
    product { %s } userErrors { field message code } } }""" % PRODUCT_FIELDS
PUBLISH = """mutation($id: ID!, $input: [PublicationInput!]!) {
  publishablePublish(id: $id, input: $input) { userErrors { field message } } }"""
PUBLICATIONS = """{ publications(first: 20) { nodes { id name } } }"""
PRODUCT_DELETE = """mutation($id: ID!) { productDelete(input: {id: $id}) { deletedProductId userErrors { field message } } }"""
WEIGHT_KG = {'KILOGRAMS': 1.0, 'GRAMS': 0.001, 'POUNDS': 0.45359237, 'OUNCES': 0.028349523125}
MAX_IMAGE_BYTES = 5 * 1024 * 1024


class ShopifyStore(models.Model):
    _inherit = 'dotbd.shopify.store'

    # ============================================================== import ==
    def action_import_products(self):
        self.ensure_one()
        store = self.with_company(self.company_id).with_context(shopify_force_import=True)
        return self._log_notice(store._run('product', store._import_products), _('Products imported'))

    def _search_filter(self, since=None):
        return "updated_at:>'%s'" % fields.Datetime.to_string(since).replace(' ', 'T') + 'Z' if since else None

    def _import_products(self, since=None, ids=None, query=None):
        client = self._client()
        counters = {'record_count': 0, 'created_count': 0, 'updated_count': 0, 'skipped_count': 0}
        if ids:
            nodes = (client.query(PRODUCT_QUERY, {'id': pid})['product'] for pid in ids)
        else:
            nodes = client.paginate(PRODUCTS_QUERY, ['products'], {'query': query or self._search_filter(since)})
        for node in nodes:
            if not node:
                continue
            counters['record_count'] += 1
            outcome = self._import_safely(self._import_product_record, node) or 'skipped'
            counters['%s_count' % outcome] += 1
        return counters

    def _import_safely(self, importer, node):
        """One record in its own savepoint: a webhook and the scheduled sync
        importing the same record at once must not fail the whole run."""
        import psycopg2
        try:
            with self.env.cr.savepoint():
                return importer(node)
        except (psycopg2.IntegrityError, psycopg2.errors.SerializationFailure,
                psycopg2.errors.DeadlockDetected) as exc:
            _logger.info('Shopify %s: %s imported concurrently, skipped here: %s',
                         self.name, node.get('id'), str(exc).splitlines()[0])
            return None

    def _import_product_record(self, node):
        """Create or update one product from its Shopify node. Returns
        'created', 'updated' or 'skipped'."""
        self = self.with_context(shopify_from_store=True)
        Binding = self.env['dotbd.shopify.binding']
        template = Binding.with_context(active_test=False).find(self, 'product.template', node['id'])
        if template and template.shopify_exclude:
            return 'skipped'
        if not self.env.context.get('shopify_force_import'):
            if self.product_sync == 'off' or (not template and self.product_sync != 'create_update'):
                return 'skipped'
        values = self._product_values(node, template)
        if template:
            template.with_context(active_test=False).write(values)
            outcome = 'updated'
        else:
            template = self.env['product.template'].create(values)
            outcome = 'created'
        binding = Binding.bind(self, template, node['id'], ref=node.get('handle'),
                               updated_at=self._parse_datetime(node.get('updatedAt')))
        binding.remote_status = node.get('status')
        self._import_product_options(template, node)
        self._import_product_image(template, binding, node)
        return outcome

    def _product_values(self, node, template=None):
        variants = (node.get('variants') or {}).get('nodes') or []
        prices = [self._to_float(v.get('price')) for v in variants] or [0.0]
        values = {
            'name': node['title'],
            'list_price': min(prices),
            'shopify_description': node.get('descriptionHtml') or False,
            'description_sale': node.get('description') or False,
            'shopify_vendor': node.get('vendor') or False,
            'shopify_seo_title': (node.get('seo') or {}).get('title') or False,
            'shopify_seo_description': (node.get('seo') or {}).get('description') or False,
            'sale_ok': True,
            'product_tag_ids': [Command.set(self._product_tags(node.get('tags') or []).ids)],
        }
        if not template:
            values['type'] = 'consu'
        # Shopify tracks its inventory: Odoo tracks the stock too (only ever
        # switched on, never off, so a choice made in Odoo stands).
        tracked = any((v.get('inventoryItem') or {}).get('tracked') for v in variants)
        if tracked and 'is_storable' in self.env['product.template']._fields \
                and not (template and template.is_storable) and (not template or template.type == 'consu'):
            values['is_storable'] = True
        category = self._product_category(node.get('productType'))
        if category:
            values['categ_id'] = category.id
        if node.get('hasOnlyDefaultVariant') and variants:
            variant = variants[0]
            values['default_code'] = variant.get('sku') or False
            values['barcode'] = self._variant_barcode(variant) or False
            weight = self._variant_weight(variant)
            if weight is not None:
                values['weight'] = weight
        return values

    def _product_tags(self, names):
        Tag = self.env['product.tag']
        tags = Tag.browse()
        for name in names:
            tags |= Tag.search([('name', '=ilike', name)], limit=1) or Tag.create({'name': name})
        return tags

    def _product_category(self, product_type):
        if not product_type:
            return self.env['product.category']
        Category = self.env['product.category']
        parent = self.product_categ_id
        domain = [('name', '=ilike', product_type), ('parent_id', '=', parent.id or False)]
        return Category.search(domain, limit=1) or Category.create({'name': product_type, 'parent_id': parent.id})

    @staticmethod
    def _variant_barcode(variant):
        nodes = ((variant.get('barcodes') or {}).get('nodes')) or []
        return nodes[0]['value'] if nodes else None

    @staticmethod
    def _variant_weight(variant):
        weight = (((variant.get('inventoryItem') or {}).get('measurement') or {}).get('weight')) or {}
        if weight.get('value') is None:
            return None
        return float(weight['value']) * WEIGHT_KG.get(weight.get('unit'), 1.0)

    def _import_product_options(self, template, node):
        """Options → attribute lines (values only ever added, so a variant
        customised in Odoo survives every sync), then each Shopify variant
        bound to the Odoo variant with the same values."""
        Binding = self.env['dotbd.shopify.binding']
        variants = (node.get('variants') or {}).get('nodes') or []
        if node.get('hasOnlyDefaultVariant'):
            if variants and template.product_variant_ids:
                self._bind_variant(template.product_variant_ids[:1], variants[0])
            return
        Attribute = self.env['product.attribute']
        for option in sorted(node.get('options') or [], key=lambda o: o.get('position') or 0):
            # never a "never create variants" attribute (Odoo 18 ships Size / Fabric so)
            attribute = Attribute.search([('name', '=ilike', option['name']),
                                          ('create_variant', '!=', 'no_variant')], limit=1) \
                or Attribute.create({'name': option['name'], 'create_variant': 'always'})
            values = self.env['product.attribute.value']
            for value_name in option.get('values') or []:
                values |= attribute.value_ids.filtered(lambda v: v.name.lower() == value_name.lower())[:1] \
                    or self.env['product.attribute.value'].create({'attribute_id': attribute.id, 'name': value_name})
            line = template.attribute_line_ids.filtered(lambda l: l.attribute_id == attribute)
            if line:
                missing = values - line.value_ids
                if missing:
                    line.value_ids = [Command.link(v.id) for v in missing]
            else:
                template.attribute_line_ids = [Command.create({'attribute_id': attribute.id,
                                                               'value_ids': [Command.set(values.ids)]})]
        template.invalidate_recordset(['product_variant_ids'])
        for variant in variants:
            wanted = {(o['name'].lower(), o['value'].lower()) for o in variant.get('selectedOptions') or []}
            product = template.product_variant_ids.filtered(lambda p: {
                (v.attribute_id.name.lower(), v.name.lower())
                for v in p.product_template_attribute_value_ids} == wanted)[:1]
            if product:
                self._bind_variant(product, variant)
        self._import_variant_prices(template, variants)
        return Binding

    def _bind_variant(self, product, variant):
        values = {}
        if variant.get('sku'):
            values['default_code'] = variant['sku']
        barcode = self._variant_barcode(variant)
        if barcode and not self.env['product.product'].search_count(
                [('barcode', '=', barcode), ('id', '!=', product.id)]):
            values['barcode'] = barcode
        weight = self._variant_weight(variant)
        if weight is not None:
            values['weight'] = weight
        if values:
            product.write(values)
        binding = self.env['dotbd.shopify.binding'].bind(self, product, variant['id'], ref=variant.get('sku'))
        item = variant.get('inventoryItem') or {}
        binding.write({'inventory_item_gid': item.get('id'), 'inventory_tracked': bool(item.get('tracked'))})

    def _import_variant_prices(self, template, variants):
        """One option: each value gets the extra over the lowest price."""
        if len(template.attribute_line_ids) != 1 or not variants:
            return
        base = template.list_price
        for variant in variants:
            option = (variant.get('selectedOptions') or [{}])[0]
            ptav = template.attribute_line_ids.product_template_value_ids.filtered(
                lambda v: v.name.lower() == (option.get('value') or '').lower())[:1]
            if ptav:
                extra = round(self._to_float(variant.get('price')) - base, 2)
                if ptav.price_extra != extra:
                    ptav.price_extra = extra

    def _import_product_image(self, template, binding, node):
        media = node.get('featuredMedia') or {}
        url = (((media.get('preview') or {}).get('image')) or {}).get('url')
        if not url or binding.image_ref == media.get('id'):
            return
        try:
            response = requests.get(url, timeout=30)
            response.raise_for_status()
            if len(response.content) > MAX_IMAGE_BYTES:
                raise ValueError('image over 5 MB')
        except (requests.RequestException, ValueError) as exc:
            _logger.warning('Shopify %s: image of %s not downloaded: %s', self.name, node.get('id'), exc)
            return
        template.image_1920 = base64.b64encode(response.content)
        binding.write({'image_ref': media.get('id'), 'image_checksum': template._shopify_image_checksum()})

    # webhook / queue handlers --------------------------------------------------
    def _job_import_product(self, product_gid):
        return self._import_products(ids=[product_gid])

    def _job_product_deleted(self, product_gid):
        """Deleted on Shopify: the link goes, the Odoo product stays (it may
        have stock, orders, …) and is archived."""
        Binding = self.env['dotbd.shopify.binding']
        template = Binding.with_context(active_test=False).find(self, 'product.template', product_gid)
        bindings = Binding.search([('store_id', '=', self.id), ('model_name', '=', 'product.template'),
                                   ('shopify_gid', '=', product_gid)])
        if template:
            variant_bindings = Binding.search([('store_id', '=', self.id), ('model_name', '=', 'product.product'),
                                               ('res_id', 'in', template.with_context(active_test=False)
                                                .product_variant_ids.ids)])
            bindings |= variant_bindings
            if not Binding.search_count([('model_name', '=', 'product.template'), ('res_id', '=', template.id),
                                         ('id', 'not in', bindings.ids)]):
                template.with_context(shopify_from_store=True).active = False
            template.message_post(body=_('Deleted on Shopify store %s: archived in Odoo.', self.name))
        bindings.unlink()

    # ============================================================== export ==
    def _job_export_product(self, template_id):
        template = self.env['product.template'].with_context(active_test=False).browse(int(template_id)).exists()
        if not template or template.shopify_exclude:
            return None
        return self._export_product(template)

    def _export_product(self, template, status=None):
        """Create or update ``template`` on Shopify with its variants."""
        self.ensure_one()
        Binding = self.env['dotbd.shopify.binding']
        client = self._client()
        binding = Binding.for_record(self, template)
        payload = self._product_payload(template, status=status, new=not binding)
        variables = {'input': payload}
        if binding:
            variables['identifier'] = {'id': binding.shopify_gid}
        result = client.mutate(PRODUCT_SET, variables, 'productSet')
        node = result['product']
        binding = Binding.bind(self, template, node['id'], ref=node.get('handle'), direction='export',
                               updated_at=self._parse_datetime(node.get('updatedAt')))
        binding.remote_status = node.get('status')
        self.with_context(shopify_from_store=True)._import_product_options(template, node)
        if payload.get('status') and not variables.get('identifier'):
            self._publish(client, node['id'])
        return node

    def _product_payload(self, template, status=None, new=False):
        payload = {
            'title': template.name,
            'descriptionHtml': str(template.shopify_description or '') or (template.description_sale or ''),
            'vendor': template.shopify_vendor or '',
            'productType': template.categ_id.name if template.categ_id
            and template.categ_id != self.product_categ_id else '',
            'tags': template.product_tag_ids.mapped('name'),
        }
        if template.shopify_seo_title or template.shopify_seo_description:
            payload['seo'] = {'title': template.shopify_seo_title or '',
                              'description': template.shopify_seo_description or ''}
        if status or new:
            payload['status'] = status or self.export_status
        lines = template.attribute_line_ids.filtered(lambda l: l.attribute_id.create_variant != 'no_variant')
        products = template.product_variant_ids
        if lines:
            payload['productOptions'] = [{'name': line.attribute_id.name,
                                          'values': [{'name': v.name} for v in line.value_ids]}
                                         for line in lines]
            payload['variants'] = [self._variant_payload(p, [{
                'optionName': v.attribute_id.name, 'name': v.name}
                for v in p.product_template_attribute_value_ids
                if v.attribute_line_id in lines]) for p in products]
        else:
            payload['productOptions'] = [{'name': 'Title', 'values': [{'name': 'Default Title'}]}]
            payload['variants'] = [self._variant_payload(products[:1], [
                {'optionName': 'Title', 'name': 'Default Title'}])]
        return payload

    def _variant_payload(self, product, option_values):
        values = {'optionValues': option_values, 'price': '%.2f' % product.lst_price,
                  'sku': product.default_code or ''}
        binding = self.env['dotbd.shopify.binding'].for_record(self, product)
        if binding:
            values['id'] = binding.shopify_gid
        if product.barcode:
            values['barcodes'] = [{'value': product.barcode}]
        return values

    def _publish(self, client, product_gid):
        """Make a new product visible on the Online Store sales channel."""
        publications = client.query(PUBLICATIONS)['publications']['nodes']
        online = [p for p in publications if p['name'] == 'Online Store']
        if online:
            client.mutate(PUBLISH, {'id': product_gid, 'input': [{'publicationId': online[0]['id']}]},
                          'publishablePublish')

    def _set_product_status(self, template, status):
        binding = self.env['dotbd.shopify.binding'].for_record(self, template)
        if not binding:
            raise UserError(_('%s is not on Shopify yet: use Export to Shopify.', template.display_name))
        result = self._client().mutate(PRODUCT_SET, {
            'input': dict(self._product_payload(template), status=status),
            'identifier': {'id': binding.shopify_gid}}, 'productSet')
        binding.remote_status = result['product']['status']
        if status == 'ACTIVE':
            self._publish(self._client(), binding.shopify_gid)

    def _delete_product(self, template):
        binding = self.env['dotbd.shopify.binding'].for_record(self, template)
        if not binding:
            return False
        self._client().mutate(PRODUCT_DELETE, {'id': binding.shopify_gid}, 'productDelete')
        Binding = self.env['dotbd.shopify.binding']
        (binding | Binding.search([('store_id', '=', self.id), ('model_name', '=', 'product.product'),
                                   ('res_id', 'in', template.with_context(active_test=False)
                                    .product_variant_ids.ids)])).unlink()
        return True

    # ============================================================== helpers ==
    @staticmethod
    def _to_float(value):
        try:
            return float(value)
        except (TypeError, ValueError):
            return 0.0

    @staticmethod
    def _parse_datetime(value):
        if not value:
            return False
        return fields.Datetime.to_datetime(value.replace('T', ' ').replace('Z', '')[:19])

