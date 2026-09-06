import { PosStore } from "@point_of_sale/app/services/pos_store";
import { patch } from "@web/core/utils/patch";

/**
 * Re-check entitlements whenever a line is added to the order.
 *
 * Attaching a room only records the intent to charge it; the actual guest is
 * usually selected *before* anything has been ordered yet, so there is
 * nothing on the order for `applyHotelEntitlements()` to discount at that
 * point. `processOrderlineConfiguration` is core's own designated hook for
 * "a line was just added, do something with it" — patching it here means a
 * breakfast added after the room is picked still gets matched against the
 * guest's package, not just one added before.
 */
patch(PosStore.prototype, {
    processOrderlineConfiguration(order, values, extraConfig) {
        const result = super.processOrderlineConfiguration(order, values, extraConfig);
        order.applyHotelEntitlements?.();
        return result;
    },
});
