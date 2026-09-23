from odoo import _, api, models

TEMPLATE_URL = '/dotbd_garment_planning/static/xlsx/%s'


def _template(label, filename):
    return {'label': label, 'template': TEMPLATE_URL % filename}


class ProductAttribute(models.Model):
    _inherit = 'product.attribute'

    @api.model
    def get_import_templates(self):
        return super().get_import_templates() + [
            _template(_('1. Garment colour and size values'), '1_garment_attribute_values.xlsx')]


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    @api.model
    def get_import_templates(self):
        return super().get_import_templates() + [
            _template(_('2. Yarn, fabrics, accessories and packing'), '2_garment_materials.xlsx'),
            _template(_('3. Dyed fabrics and garments (colour x size)'), '3_garment_products.xlsx'),
        ]


class GarmentYarnComposition(models.Model):
    _inherit = 'garment.yarn.composition'

    @api.model
    def get_import_templates(self):
        return [_template(_('4. Yarn composition of grey fabrics'), '4_garment_yarn_composition.xlsx')]


class GarmentSizeConsumption(models.Model):
    _inherit = 'garment.size.consumption'

    @api.model
    def get_import_templates(self):
        return [_template(_('5. Size-wise fabric consumption'), '5_garment_size_consumption.xlsx')]


class GarmentAccessoryRule(models.Model):
    _inherit = 'garment.accessory.rule'

    @api.model
    def get_import_templates(self):
        return [_template(_('6. Accessory and packing rules'), '6_garment_accessory_rules.xlsx')]


class GarmentLabDip(models.Model):
    _inherit = 'garment.lab.dip'

    @api.model
    def get_import_templates(self):
        return [_template(_('7. Lab dips'), '7_garment_lab_dips.xlsx')]


class GarmentLossFormula(models.Model):
    _inherit = 'garment.loss.formula'

    @api.model
    def get_import_templates(self):
        return [_template(_('8. Loss formulas'), '8_garment_loss_formulas.xlsx')]
