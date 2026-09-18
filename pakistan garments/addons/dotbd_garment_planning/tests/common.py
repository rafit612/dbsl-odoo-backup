from odoo import Command
from odoo.tests import TransactionCase


class GarmentCommon(TransactionCase):
    """Worked scenario of 01_CLIENT_REQUIREMENT_FLOW.md section 4: 1,000 polo shirts,
    Black/White x S/M/L, knitting loss 3%, dyeing loss 8%."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.uom_kg = cls.env.ref('uom.product_uom_kgm')
        cls.uom_unit = cls.env.ref('uom.product_uom_unit')
        cls.warehouse = cls.env['stock.warehouse'].search([('company_id', '=', cls.company.id)], limit=1)
        cls.stock_location = cls.warehouse.lot_stock_id

        cls.colour_attr = cls.company.garment_colour_attribute_id
        cls.size_attr = cls.company.garment_size_attribute_id
        Value = cls.env['product.attribute.value']
        cls.black = Value.create({'name': 'Black', 'attribute_id': cls.colour_attr.id, 'sequence': 1})
        cls.white = Value.create({'name': 'White', 'attribute_id': cls.colour_attr.id, 'sequence': 2})
        cls.size_s = Value.create({'name': 'S', 'attribute_id': cls.size_attr.id, 'sequence': 1})
        cls.size_m = Value.create({'name': 'M', 'attribute_id': cls.size_attr.id, 'sequence': 2})
        cls.size_l = Value.create({'name': 'L', 'attribute_id': cls.size_attr.id, 'sequence': 3})

        cls.formula = cls.company.garment_loss_formula_id
        cls.formula.write({'knitting_loss_pct': 3.0, 'dyeing_loss_pct': 8.0, 'cutting_allowance_pct': 0.0})

        Partner = cls.env['res.partner']
        cls.customer = Partner.create({'name': 'ABC USA'})
        cls.yarn_vendor = Partner.create({'name': 'Yarn Supplier', 'garment_vendor_role': 'yarn_supplier'})
        cls.knitter = Partner.create({'name': 'Knit Co', 'garment_vendor_role': 'knitter'})
        cls.dye_mill = Partner.create({'name': 'ABC Dyeing', 'garment_vendor_role': 'dye_mill'})

        Template = cls.env['product.template']
        cls.cotton = Template.create({
            'name': 'Cotton 30/1 Combed', 'garment_item_type': 'yarn', 'uom_id': cls.uom_kg.id,
            'yarn_count': '30/1', 'yarn_content': '100% Cotton', 'bag_capacity': 25.0, 'standard_price': 3.0,
            'seller_ids': [Command.create({'partner_id': cls.yarn_vendor.id, 'price': 3.0})],
        }).product_variant_id
        cls.spandex = Template.create({
            'name': 'Spandex 40D', 'garment_item_type': 'yarn', 'uom_id': cls.uom_kg.id,
            'yarn_count': '40D', 'bag_capacity': 5.0, 'standard_price': 8.0,
            'seller_ids': [Command.create({'partner_id': cls.yarn_vendor.id, 'price': 8.0})],
        }).product_variant_id
        cls.grey = Template.create({
            'name': 'Grey Pique', 'garment_item_type': 'grey_fabric', 'uom_id': cls.uom_kg.id,
            'garment_yarn_composition_ids': [
                Command.create({'product_id': cls.cotton.id, 'share_pct': 95.0}),
                Command.create({'product_id': cls.spandex.id, 'share_pct': 5.0}),
            ],
            'seller_ids': [Command.create({'partner_id': cls.knitter.id, 'price': 0.5})],
        }).product_variant_id
        cls.dyed_tmpl = Template.create({
            'name': 'Dyed Pique', 'garment_item_type': 'dyed_fabric', 'uom_id': cls.uom_kg.id,
            'garment_grey_fabric_id': cls.grey.id,
            'attribute_line_ids': [Command.create({
                'attribute_id': cls.colour_attr.id, 'value_ids': [Command.set((cls.black | cls.white).ids)]})],
            'seller_ids': [Command.create({'partner_id': cls.dye_mill.id, 'price': 1.2})],
        })
        cls.dyed_black = cls.dyed_tmpl.product_variant_ids.filtered(
            lambda v: cls.black in v.product_template_attribute_value_ids.product_attribute_value_id)
        cls.dyed_white = cls.dyed_tmpl.product_variant_ids - cls.dyed_black

        def accessory(name, item_type='accessory', price=0.1):
            return Template.create({
                'name': name, 'garment_item_type': item_type, 'uom_id': cls.uom_unit.id, 'standard_price': price,
            }).product_variant_id
        cls.button = accessory('Button')
        cls.main_label = accessory('Main Label')
        cls.size_label_s = accessory('Size Label S')
        cls.size_label_m = accessory('Size Label M')
        cls.size_label_l = accessory('Size Label L')
        cls.polybag = accessory('Polybag', 'packing')
        cls.carton = accessory('Carton', 'packing', 1.0)

        cls.polo = Template.create({
            'name': 'Polo Shirt', 'garment_item_type': 'garment', 'uom_id': cls.uom_unit.id,
            'attribute_line_ids': [
                Command.create({'attribute_id': cls.colour_attr.id, 'value_ids': [Command.set((cls.black | cls.white).ids)]}),
                Command.create({'attribute_id': cls.size_attr.id, 'value_ids': [Command.set((cls.size_s | cls.size_m | cls.size_l).ids)]}),
            ],
            'garment_size_consumption_ids': [
                Command.create({'fabric_tmpl_id': cls.dyed_tmpl.id, 'size_value_id': cls.size_s.id, 'kg_per_piece': 0.35}),
                Command.create({'fabric_tmpl_id': cls.dyed_tmpl.id, 'size_value_id': cls.size_m.id, 'kg_per_piece': 0.38}),
                Command.create({'fabric_tmpl_id': cls.dyed_tmpl.id, 'size_value_id': cls.size_l.id, 'kg_per_piece': 0.42}),
            ],
            'garment_accessory_rule_ids': [
                Command.create({'component_id': cls.button.id, 'calc_method': 'per_piece', 'factor': 3.0}),
                Command.create({'component_id': cls.main_label.id, 'calc_method': 'per_piece', 'factor': 1.0}),
                Command.create({'component_id': cls.size_label_s.id, 'calc_method': 'per_piece', 'factor': 1.0,
                                'size_value_ids': [Command.set(cls.size_s.ids)]}),
                Command.create({'component_id': cls.size_label_m.id, 'calc_method': 'per_piece', 'factor': 1.0,
                                'size_value_ids': [Command.set(cls.size_m.ids)]}),
                Command.create({'component_id': cls.size_label_l.id, 'calc_method': 'per_piece', 'factor': 1.0,
                                'size_value_ids': [Command.set(cls.size_l.ids)]}),
                Command.create({'component_id': cls.polybag.id, 'calc_method': 'per_piece', 'factor': 1.0, 'section': 'packing'}),
                Command.create({'component_id': cls.carton.id, 'calc_method': 'per_piece', 'factor': 1.0,
                                'pack_size': 20.0, 'section': 'packing'}),
            ],
        })
        cls.quantities = {
            (cls.black, cls.size_s): 100, (cls.black, cls.size_m): 200, (cls.black, cls.size_l): 200,
            (cls.white, cls.size_s): 100, (cls.white, cls.size_m): 200, (cls.white, cls.size_l): 200,
        }

        cls.lab_dip_black = cls.env['garment.lab.dip'].create({
            'name': 'LD-001', 'colour_value_id': cls.black.id, 'partner_id': cls.customer.id})
        cls.lab_dip_white = cls.env['garment.lab.dip'].create({
            'name': 'LD-002', 'colour_value_id': cls.white.id, 'partner_id': cls.customer.id})
        (cls.lab_dip_black | cls.lab_dip_white).action_approve()

    @classmethod
    def polo_variant(cls, colour, size):
        return cls.polo.product_variant_ids.filtered(
            lambda v: {colour, size} <= set(v.product_template_attribute_value_ids.product_attribute_value_id))

    @classmethod
    def create_order(cls, quantities=None, **vals):
        quantities = quantities or cls.quantities
        return cls.env['sale.order'].create(dict({
            'partner_id': cls.customer.id,
            'is_export': True,
            'export_cost_center': 'CC-01',
            'order_line': [Command.create({
                'product_id': cls.polo_variant(colour, size).id,
                'product_uom_qty': qty,
            }) for (colour, size), qty in quantities.items()],
        }, **vals))

    @classmethod
    def confirmed_plan(cls, **vals):
        order = cls.create_order(**vals)
        order.action_confirm()
        return order, order.garment_plan_id

    @classmethod
    def create_user(cls, login, *group_xmlids):
        return cls.env['res.users'].create({
            'name': login, 'login': login,
            'group_ids': [Command.set([cls.env.ref(x).id for x in group_xmlids])],
        })
