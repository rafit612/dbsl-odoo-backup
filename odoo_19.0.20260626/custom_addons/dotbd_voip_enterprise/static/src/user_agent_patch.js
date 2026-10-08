import { UserAgent } from "@voip/core/user_agent_service";
import { patch } from "@web/core/utils/patch";

/**
 * Every Enterprise call button ends in UserAgent.makeCall. Users whose call
 * method is "My desk phone" dial on their Grandstream phone instead.
 */
patch(UserAgent.prototype, {
    async makeCall(data, options = {}) {
        const dotbdVoip = this.env.services.dotbd_voip;
        if (options.type !== "transfer" && dotbdVoip) {
            await dotbdVoip.ready;
            if (dotbdVoip.callMethod === "desk_phone") {
                return dotbdVoip.makeCall({
                    phone_number: data.phone_number,
                    partner_id: data.partner?.id,
                    res_model: data.res_model,
                    res_id: data.res_id,
                    activity_id: data.activity?.id,
                });
            }
        }
        return super.makeCall(...arguments);
    },
});
