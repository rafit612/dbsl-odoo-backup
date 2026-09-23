import { PosOrderline } from "@point_of_sale/app/models/pos_order_line";
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";

patch(PosOrderline.prototype, {
    /** Shown on the line and the receipt, so the guest can see why it is free. */
    get hotelEntitlementLabel() {
        const ent = this.hotel_entitlement_id;
        if (!ent) {
            return "";
        }
        return ent.discount_percent >= 100
            ? _t("Included in package")
            : _t("Package: %s%% off", Math.round(ent.discount_percent));
    },
});
