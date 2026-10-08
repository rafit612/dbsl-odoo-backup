import { phoneCallHandlerRegistry } from "@web/core/phone/phone_call";

import { softphoneUi } from "./voip_service";

/**
 * Every "call this number" in Odoo 20 (phone fields, chatter activities...)
 * goes through the phone_call_handlers registry. With Enterprise Phone
 * installed (the bridge removes our softphone), we only take desk-phone
 * users and leave the rest to Enterprise's own handler.
 */
phoneCallHandlerRegistry.add(
    "dotbd_voip",
    {
        isApplicable(env) {
            const voip = env.services.dotbd_voip;
            if (!voip) {
                return false;
            }
            // Before the configuration arrives, claim the call and decide in execute().
            if (!voip.state.loaded) {
                return true;
            }
            if (!voip.config || voip.callMethod === "tel") {
                return false;
            }
            return softphoneUi.enabled || voip.callMethod === "desk_phone";
        },

        async execute(env, params, { fallback }) {
            const voip = env.services.dotbd_voip;
            await voip.ready;
            if (!voip.config || voip.callMethod === "tel"
                    || (!softphoneUi.enabled && voip.callMethod !== "desk_phone")) {
                return fallback();
            }
            await voip.makeCall({
                phone_number: params.phoneNumber,
                res_model: params.resModel,
                res_id: params.resId,
                activity_id: params.activity?.id,
                partner_id: params.resModel === "res.partner" ? params.resId : false,
            });
            return true;
        },
    },
    { sequence: 10 }
);
