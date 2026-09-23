/** @odoo-module **/

import { Component, onWillStart, proxy, usePlugin, signal } from "@odoo/owl";
import { ActionPlugin, standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { NotificationPlugin } from "@web/core/notifications/notification_plugin";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

const STATUS_LABELS = {
    available: "Available",
    ready: "Ready",
    reserved: "Reserved",
    occupied: "Occupied",
    dirty: "Awaiting cleaning",
    cleaning: "Being cleaned",
    blocked: "Blocked",
    out_of_order: "Out of order",
};

/**
 * The floor map the front desk works from.
 *
 * Positions are stored against the floor's own coordinate space, not in
 * pixels, so the same layout reads correctly on a phone at the desk and on a
 * wall display in the back office. Rooms nobody has placed yet sit in a tray
 * underneath rather than piling up at the origin, which is what makes the
 * editing mode usable on an existing property.
 *
 * Drag-to-position is deliberately behind an explicit Edit toggle. A duty
 * manager glancing at occupancy should not be able to rearrange the building
 * by brushing the screen.
 */
export class HotelRoomMap extends Component {
    static template = "dotbd_hotel_management.HotelRoomMap";
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);
        this.notification = usePlugin(NotificationPlugin);
        this.canvasRef = signal.ref();

        this.state = proxy({
            loading: true,
            properties: [],
            propertyId: null,
            floors: [],
            floorId: null,
            rooms: [],
            editMode: false,
            dirty: false,
            dragging: null,
        });

        onWillStart(async () => {
            this.state.properties = await this.orm.searchRead(
                "hotel.property",
                [],
                ["id", "name"]
            );
            this.state.propertyId = this.state.properties[0]?.id ?? null;
            if (this.state.propertyId) {
                await this.load();
            } else {
                this.state.loading = false;
            }
        });
    }

    async load() {
        this.state.loading = true;
        const data = await this.orm.call("hotel.room", "get_floor_map", [
            this.state.propertyId,
        ]);
        this.state.floors = data.floors;
        this.state.rooms = data.rooms;
        if (!this.state.floorId || !data.floors.some((f) => f.id === this.state.floorId)) {
            this.state.floorId = data.floors[0]?.id ?? null;
        }
        this.state.dirty = false;
        this.state.loading = false;
    }

    get currentFloor() {
        return this.state.floors.find((f) => f.id === this.state.floorId) || null;
    }

    get placedRooms() {
        return this.state.rooms.filter(
            (r) => r.floor_id === this.state.floorId && r.positioned
        );
    }

    /** Rooms on this floor that nobody has put on the plan yet. */
    get unplacedRooms() {
        return this.state.rooms.filter(
            (r) => r.floor_id === this.state.floorId && !r.positioned
        );
    }

    get occupancy() {
        const onFloor = this.state.rooms.filter((r) => r.floor_id === this.state.floorId);
        const occupied = onFloor.filter((r) => r.status === "occupied").length;
        return { total: onFloor.length, occupied };
    }

    statusLabel(room) {
        return STATUS_LABELS[room.status] || room.status;
    }

    statusClass(room) {
        return `o_hotel_map_room--${room.status}`;
    }

    async onPropertyChange(ev) {
        this.state.propertyId = parseInt(ev.target.value, 10);
        this.state.floorId = null;
        await this.load();
    }

    selectFloor(floorId) {
        this.state.floorId = floorId;
    }

    toggleEdit() {
        if (this.state.editMode && this.state.dirty) {
            this.save();
            return;
        }
        this.state.editMode = !this.state.editMode;
    }

    /** Convert a pointer event into the floor's coordinate space. */
    _toPlanCoords(ev) {
        const canvas = this.canvasRef();
        const floor = this.currentFloor;
        if (!canvas || !floor) {
            return { x: 0, y: 0, scale: 1 };
        }
        const rect = canvas.getBoundingClientRect();
        const scale = rect.width / (floor.plan_width || 1000);
        return {
            x: (ev.clientX - rect.left) / scale,
            y: (ev.clientY - rect.top) / scale,
            scale,
        };
    }

    onRoomPointerDown(room, ev) {
        if (!this.state.editMode) {
            return;
        }
        ev.preventDefault();
        const { x, y } = this._toPlanCoords(ev);
        this.state.dragging = {
            id: room.id,
            offsetX: x - room.map_x,
            offsetY: y - room.map_y,
        };
        // Capture on the canvas so a fast drag that leaves the tile still works.
        this.canvasRef()?.setPointerCapture?.(ev.pointerId);
    }

    onCanvasPointerMove(ev) {
        const drag = this.state.dragging;
        if (!drag) {
            return;
        }
        const floor = this.currentFloor;
        const room = this.state.rooms.find((r) => r.id === drag.id);
        if (!room || !floor) {
            return;
        }
        const { x, y } = this._toPlanCoords(ev);
        // Clamp inside the plan so a room cannot be dragged out of existence.
        room.map_x = Math.max(
            0,
            Math.min(Math.round(x - drag.offsetX), floor.plan_width - room.map_width)
        );
        room.map_y = Math.max(
            0,
            Math.min(Math.round(y - drag.offsetY), floor.plan_height - room.map_height)
        );
        room.positioned = true;
        this.state.dirty = true;
    }

    onCanvasPointerUp() {
        this.state.dragging = null;
    }

    /** Drop an unplaced room onto the middle of the plan. */
    placeRoom(room) {
        const floor = this.currentFloor;
        if (!floor) {
            return;
        }
        room.map_x = Math.round((floor.plan_width - room.map_width) / 2);
        room.map_y = Math.round((floor.plan_height - room.map_height) / 2);
        room.positioned = true;
        this.state.dirty = true;
    }

    async save() {
        const positions = this.state.rooms
            .filter((r) => r.floor_id === this.state.floorId && r.positioned)
            .map((r) => ({
                id: r.id,
                map_x: r.map_x,
                map_y: r.map_y,
                map_width: r.map_width,
                map_height: r.map_height,
            }));
        await this.orm.call("hotel.room", "save_map_positions", [positions]);
        this.state.dirty = false;
        this.state.editMode = false;
        this.notification.add(_t("Floor layout saved."), { type: "success" });
    }

    async discard() {
        this.state.editMode = false;
        await this.load();
    }

    /** Outside edit mode, clicking a room opens whatever matters about it. */
    openRoom(room) {
        if (this.state.editMode) {
            return;
        }
        if (room.booking_id) {
            this.action.doAction({
                type: "ir.actions.act_window",
                res_model: "hotel.booking",
                res_id: room.booking_id,
                views: [[false, "form"]],
            });
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hotel.room",
            res_id: room.id,
            views: [[false, "form"]],
        });
    }
}

registry.category("actions").add("hotel_room_map", HotelRoomMap);
