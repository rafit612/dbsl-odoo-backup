/** Kormi AI is a chatbot: no call or video buttons in a chat with it. */
import { Thread } from "@mail/core/common/thread_model";
import { patch } from "@web/core/utils/patch";

patch(Thread.prototype, {
    get allowCalls() {
        if (this.channel_type === "chat" && this.displayName === "Kormi AI") {
            return false;
        }
        return super.allowCalls;
    },
});
