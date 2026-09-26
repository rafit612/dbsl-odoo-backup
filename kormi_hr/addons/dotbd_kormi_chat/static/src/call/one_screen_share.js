/** @odoo-module **/
/**
 * One shared screen per call, the same rule as the phone app. Odoo lets
 * everyone share at once; with two screens up, each person saw a split view
 * and the phones showed only one of them.
 *
 * Written for 18, 19 and 20: the call's conversation is `localChannel` (20)
 * or `state.channel` (18, 19); its sessions are `rtc_session_ids` (19, 20)
 * or `rtcSessions` (18); the flag is `is_screen_sharing_on` (19, 20) or
 * `isScreenSharingOn` (18).
 */
import { Rtc } from "@mail/discuss/call/common/rtc_service";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

function screenSharer(rtc) {
    const channel = rtc.localChannel || rtc.state?.channel || rtc.channel;
    const sessions = channel?.rtc_session_ids || channel?.rtcSessions || [];
    const mine = rtc.localSession || rtc.selfSession;
    return sessions.find(
        (s) => s && s !== mine && s.id !== mine?.id && (s.is_screen_sharing_on ?? s.isScreenSharingOn)
    );
}

patch(Rtc.prototype, {
    async toggleVideo(type, options) {
        const force = typeof options === "boolean" ? options : options?.force;
        // 20 keeps the track on the service, 18 and 19 on its state.
        const sharing = this.screenTrack || this.state?.screenTrack;
        const starting = type === "screen" && force !== false && !sharing;
        if (starting) {
            const other = screenSharer(this);
            if (other) {
                const name =
                    other.channel_member_id?.persona?.name ||
                    other.channelMember?.persona?.name ||
                    other.partner_id?.name ||
                    _t("Someone");
                this.notification?.add(
                    _t("%s is sharing their screen. You can share when they stop.", name),
                    { type: "warning" }
                );
                return;
            }
        }
        return super.toggleVideo(...arguments);
    },
});
