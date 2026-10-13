import { patch } from "@web/core/utils/patch";
import { MrpDisplayAction } from "@mrp_workorder/mrp_display/mrp_display_action";
import { MrpDisplayRecord } from "@mrp_workorder/mrp_display/mrp_display_record";

// what a cutting order's card needs to show
const CUTTING_FIELDS = [
    "mt_is_cutting",
    "mt_cut_kind_id",
    "mt_input_product_id",
    "mt_input_lot_id",
    "mt_output_summary",
    "mt_output_qty",
    "mt_wastage_qty",
    "mt_sale_order_id",
    "mt_sale_partner_id",
    "mt_output_location_id",
];

patch(MrpDisplayAction.prototype, {
    get fieldsStructure() {
        const structure = super.fieldsStructure;
        structure["mrp.production"] = [...structure["mrp.production"], ...CUTTING_FIELDS];
        return structure;
    },
});

patch(MrpDisplayRecord.prototype, {
    /** The Manufacturing Order behind the card, whether the card is the order itself or one of its work orders. */
    get cuttingProduction() {
        const production = this.props.record.resModel === "mrp.production" ? this.props.record : this.props.production;
        return production?.data?.mt_is_cutting ? production : null;
    },

    /** The short "what came out" form; the card is read again when it closes. */
    async openCuttingOutputs(ev) {
        ev.stopPropagation(); // a click on the header starts the work order
        const production = this.cuttingProduction;
        const action = await this.model.orm.call("mrp.production", "action_mt_shop_floor_outputs", [production.resId]);
        return this.model.action.doAction(action, {
            onClose: () => this.env.reload(production),
        });
    },
});
