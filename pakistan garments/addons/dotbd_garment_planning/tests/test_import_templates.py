from odoo.tests import TransactionCase, tagged
from odoo.tools import file_open

IMPORT_OPTIONS = {
    'import_skip_records': [], 'import_set_empty_fields': [], 'fallback_values': {},
    'name_create_enabled_fields': {}, 'encoding': '', 'separator': '', 'quoting': '"',
    'date_format': '%Y-%m-%d', 'datetime_format': '', 'float_thousand_separator': ',',
    'float_decimal_separator': '.', 'advanced': True, 'has_headers': True, 'keep_matches': False,
    'limit': 2000, 'skip': 0, 'tracking_disable': True,
}

# (file, model) in the order the client imports them
TEMPLATES = [
    ('1_garment_attribute_values.xlsx', 'product.attribute'),
    ('2_garment_materials.xlsx', 'product.template'),
    ('3_garment_products.xlsx', 'product.template'),
    ('4_garment_yarn_composition.xlsx', 'garment.yarn.composition'),
    ('5_garment_size_consumption.xlsx', 'garment.size.consumption'),
    ('6_garment_accessory_rules.xlsx', 'garment.accessory.rule'),
    ('7_garment_lab_dips.xlsx', 'garment.lab.dip'),
    ('8_garment_loss_formulas.xlsx', 'garment.loss.formula'),
]


@tagged('post_install', '-at_install')
class TestImportTemplates(TransactionCase):
    """Phase 1: the shipped xlsx templates import with the standard Import dialog, in order,
    and give a garment that is ready for planning."""

    def _import(self, filename, model):
        content = file_open('dotbd_garment_planning/static/xlsx/%s' % filename, 'rb').read()
        wizard = self.env['base_import.import'].create({
            'res_model': model,
            'file': content,
            'file_type': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        preview = wizard.parse_preview({'has_headers': True})
        self.assertIsNone(preview.get('error'), filename)
        unmatched = [preview['headers'][i] for i in range(len(preview['headers'])) if not preview['matches'].get(i)]
        self.assertFalse(unmatched, "%s: columns without a field: %s" % (filename, unmatched))
        fields = ['/'.join(preview['matches'][i]) for i in range(len(preview['headers']))]
        result = wizard.execute_import(fields, preview['headers'], IMPORT_OPTIONS)
        self.assertFalse(result['messages'], "%s: %s" % (filename, result['messages']))
        return self.env[model].browse(result['ids'])

    def test_templates_import_in_order(self):
        for filename, model in TEMPLATES:
            with self.subTest(template=filename):
                self._import(filename, model)
        polo = self.env['product.template'].search([('name', '=', 'Polo Shirt')])
        self.assertEqual(polo.garment_item_type, 'garment')
        self.assertEqual(len(polo.product_variant_ids), 6)
        self.assertIn(self.env.ref('stock.route_warehouse0_mto'), polo.route_ids)
        self.assertEqual(len(polo.garment_size_consumption_ids), 3)
        carton = polo.garment_accessory_rule_ids.filtered(lambda r: r.component_id.name == 'Export Carton')
        self.assertEqual((carton.pack_size, carton.rounding), (20, 'up'))
        dyed = self.env['product.template'].search([('name', '=', 'Dyed Pique')])
        self.assertEqual(dyed.garment_grey_fabric_id.name, 'Grey Pique')
        self.assertEqual(len(dyed.product_variant_ids), 2)
        grey = dyed.garment_grey_fabric_id.product_tmpl_id
        self.assertEqual(sum(grey.garment_yarn_composition_ids.mapped('share_pct')), 100)
        self.assertTrue(self.env['garment.lab.dip'].search([('name', '=', 'LD-001')]).colour_value_id)
        self.assertEqual(self.env['garment.loss.formula'].search([('name', '=', 'Pique losses')]).dyeing_loss_pct, 8)

    def test_templates_offered_in_import_dialog(self):
        for model in ('garment.size.consumption', 'garment.accessory.rule', 'garment.yarn.composition',
                      'garment.lab.dip', 'garment.loss.formula'):
            templates = self.env[model].get_import_templates()
            self.assertTrue(templates, model)
            for template in templates:
                file_open(template['template'].lstrip('/'), 'rb').close()
        labels = [t['label'] for t in self.env['product.template'].get_import_templates()]
        self.assertIn('3. Dyed fabrics and garments (colour x size)', labels)
