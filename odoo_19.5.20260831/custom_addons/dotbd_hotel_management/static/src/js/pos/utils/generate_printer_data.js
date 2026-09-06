import { patch } from "@web/core/utils/patch";
import { GeneratePrinterData } from "@point_of_sale/app/utils/printer/generate_printer_data";

/**
 * Mirror of the Python receipt generator, for tickets printed from the till.
 *
 * The room number has to reach the kitchen ticket as well as the customer
 * receipt: in an in-room dining outlet the ticket *is* the delivery
 * instruction, and without it the runner comes back to ask.
 */
patch(GeneratePrinterData.prototype, {
    get commonExtraData() {
        const extraData = super.commonExtraData;
        if (this.config.hotel_property_id) {
            extraData.hotel_room_name = this.order?.hotel_room_id?.name || false;
            extraData.hotel_guest_name = this.order?.hotel_booking_id?.guest_name || false;
            extraData.hotel_charge_to_room = Boolean(this.order?.hotel_charge_to_room);
        }
        return extraData;
    },
});
