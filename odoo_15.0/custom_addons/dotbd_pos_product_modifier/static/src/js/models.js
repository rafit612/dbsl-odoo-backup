odoo.define('dotbd_pos_product_modifier.models', function (require) {
    'use strict';
    /* Odoo 15 version — Backbone-style POS models + client-side load_models
       (the server loader-params architecture only exists in 16+). */
    var models = require('point_of_sale.models');

    function idOf(v) {
        return Array.isArray(v) ? v[0] : v && typeof v === 'object' ? v.id : v;
    }

    models.load_fields('product.product', ['pos_modifier_ok', 'product_tmpl_id']);

    models.load_models([{
        model: 'pos.modifier.line',
        fields: ['product_tmpl_id', 'product_id', 'extra_price', 'sequence'],
        domain: [],
        loaded: function (self, lines) {
            self.pos_modifier_lines = lines || [];
        },
    }]);

    var _super_posmodel = models.PosModel.prototype;
    models.PosModel = models.PosModel.extend({
        productHasModifiers: function (product) {
            if (!product || !product.pos_modifier_ok) {
                return false;
            }
            var tmplId = idOf(product.product_tmpl_id);
            return (this.pos_modifier_lines || []).some(function (l) {
                return idOf(l.product_tmpl_id) === tmplId && idOf(l.product_id);
            });
        },
    });

    var _super_orderline = models.Orderline.prototype;
    models.Orderline = models.Orderline.extend({
        init_from_JSON: function (json) {
            _super_orderline.init_from_JSON.apply(this, arguments);
            this.pos_modifier_line_id = json.pos_modifier_line_id || false;
        },
        export_as_JSON: function () {
            var json = _super_orderline.export_as_JSON.apply(this, arguments);
            json.pos_modifier_line_id = this.pos_modifier_line_id || false;
            return json;
        },
        get_full_product_name: function () {
            var name = _super_orderline.get_full_product_name.apply(this, arguments);
            if (this.pos_modifier_line_id) {
                var price = this.get_unit_price() || 0;
                var suffix = '  (+ ' + this.pos.format_currency(price) + ')';
                if (price && name && name.indexOf(suffix) === -1) {
                    name = name + suffix;
                }
            }
            return name;
        },
    });
});
