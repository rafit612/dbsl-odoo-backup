import { patch } from "@web/core/utils/patch";
import { PhoneField } from "@web/views/fields/phone/phone_field";

patch(PhoneField.prototype, {
    setup() {
        super.setup();
        // Look the service up lazily: field tests run without it.
        this.dotbdVoip = this.env.services.dotbd_voip;
    },

    /** Call through Odoo instead of following the tel: link. */
    onDotbdVoipClick(ev) {
        const voip = this.dotbdVoip;
        if (!voip?.config || voip.callMethod === "tel") {
            return;
        }
        ev.preventDefault();
        ev.stopPropagation();
        const { record, name } = this.props;
        voip.makeCall({
            phone_number: record.data[name],
            res_model: record.resModel,
            res_id: record.resId || false,
            partner_id: record.resModel === "res.partner" ? record.resId : false,
        });
    },
});
