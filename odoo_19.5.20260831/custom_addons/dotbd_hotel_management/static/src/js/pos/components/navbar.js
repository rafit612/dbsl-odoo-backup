import { Navbar } from "@point_of_sale/app/components/navbar/navbar";
import { patch } from "@web/core/utils/patch";

patch(Navbar.prototype, {
    get showHotelRoomButton() {
        return Boolean(
            this.pos?.config?.hotel_show_room_screen &&
                this.pos?.config?.hotel_property_id
        );
    },

    get hotelRoomButtonLabel() {
        return this.pos?.getOrder()?.hotel_room_id?.name || "Rooms";
    },

    onClickHotelRoomButton() {
        this.pos.navigate("HotelRoomScreen");
    },
});
