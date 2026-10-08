import { Activity } from "@mail/core/web/activity";
import { patch } from "@web/core/utils/patch";

/** A call activity shows its number; clicking it calls through the phone. */
patch(Activity.prototype, {
    onClickDotbdVoipPhone(ev) {
        ev.preventDefault();
        const activity = this.props.activity;
        this.env.services.dotbd_voip?.makeCall({
            phone_number: activity.dotbd_voip_phone,
            res_model: activity.res_model,
            res_id: activity.res_id,
            activity_id: activity.id,
        });
    },
});
