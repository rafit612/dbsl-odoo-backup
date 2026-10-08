/** Kormi AI is a chatbot: no call or video buttons in a chat with it. */
import { DiscussChannel } from "@mail/discuss/core/common/discuss_channel_model";
import { patch } from "@web/core/utils/patch";

patch(DiscussChannel.prototype, {
    get allowCalls() {
        if (this.channel_type === "chat" && this.displayName === "Kormi AI") {
            return false;
        }
        return super.allowCalls;
    },
});
