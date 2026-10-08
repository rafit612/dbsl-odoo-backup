import { ImStatus, imStatusDataRegistry } from "@mail/core/common/im_status";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

/**
 * Odoo 20 derives a contact's status from its users and only knows
 * online / away / busy / offline, so "on_call" is read on the user itself.
 */
function isOnCall({ persona, user } = {}) {
    return user?.imStatusUI === "on_call" || persona?.user_ids?.some((u) => u.imStatusUI === "on_call");
}

// A colleague on a call shows a phone instead of the online dot.
imStatusDataRegistry.add(
    "dotbd_voip_on_call",
    {
        condition: isOnCall,
        icon: { on_call: "phone_in_talk", default: "phone_in_talk" },
        iconClass: { on_call: "oi-filled o_dotbd_on_call", default: "oi-filled o_dotbd_on_call" },
        title: { on_call: _t("On a call"), default: _t("On a call") },
    },
    { sequence: 95 }
);

patch(ImStatus.prototype, {
    get colorClass() {
        return isOnCall({ persona: this.persona, user: this.user }) ? "text-danger" : super.colorClass;
    },
});
