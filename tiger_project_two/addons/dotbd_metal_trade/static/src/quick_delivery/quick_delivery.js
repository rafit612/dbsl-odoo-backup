import { Component, onMounted, onWillStart, onWillUnmount, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

/**
 * Quick Inventory Delivery: the store person finds a delivery (customer, mobile, order or delivery number),
 * chooses where each product leaves from, says what really goes out, validates with or without a backorder,
 * adds what the customer pays for the delivery (labour, transport...) to the sales order — the salesperson
 * invoices it, nothing is invoiced here. Returns come back the same short way.
 * It wears the Quick Invoice look (same classes) so the three quick screens feel like one tool.
 */
export class QuickDelivery extends Component {
    static template = "dotbd_metal_trade.QuickDelivery";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.searchRef = useRef("search");
        this.state = useState({
            boot: null,
            loading: true,
            mode: "deliver", // or "return"
            term: "",
            warehouseId: "",
            status: "all", // filter chip: all, ready, waiting, late, today
            counts: {},
            list: [],
            searching: false,
            highlighted: 0,
            picking: null, // the chosen delivery: {card, customer, lines}
            detailLoading: false,
            lines: [], // what the screen will send: inputs per line
            confirm: null, // the validate question
            working: false,
            result: null,
        });
        this.timers = {};
        this.listSerial = 0;
        this.alive = true;

        onWillStart(async () => {
            try {
                this.state.boot = await this.rpc("bootstrap");
                await this.search();
            } catch (error) {
                this.showError(error, _t("Unable to open Quick Inventory Delivery."));
            } finally {
                this.state.loading = false;
            }
        });
        onMounted(() => this.focusSearch());
        onWillUnmount(() => {
            this.alive = false;
            Object.values(this.timers).forEach((timer) => clearTimeout(timer));
        });
    }

    rpc(method, args = []) {
        return this.orm.call("metal.quick.delivery", method, args);
    }

    showError(error, fallback) {
        const message = error.data?.message || error.message || fallback;
        this.notification.add(message, { type: "danger" });
        return message;
    }

    focusSearch() {
        clearTimeout(this.timers.focus);
        this.timers.focus = setTimeout(() => this.searchRef.el?.focus());
    }

    // ------------------------------------------------------------------ the list

    async search() {
        const serial = ++this.listSerial;
        this.state.searching = true;
        try {
            const warehouse = this.state.warehouseId || false;
            const [rows, counts] = await Promise.all([
                this.rpc("search_deliveries", [this.state.term, this.state.mode, warehouse, this.state.status]),
                this.state.mode === "return" ? Promise.resolve({}) : this.rpc("delivery_counts", [this.state.term, warehouse]),
            ]);
            if (this.alive && serial === this.listSerial) {
                this.state.counts = counts;
            }
            if (this.alive && serial === this.listSerial) {
                this.state.list = rows;
                this.state.highlighted = 0;
            }
        } catch (error) {
            if (this.alive && serial === this.listSerial) {
                this.showError(error, _t("Unable to search the deliveries."));
            }
        } finally {
            if (this.alive && serial === this.listSerial) {
                this.state.searching = false;
            }
        }
    }

    onSearchInput(ev) {
        this.state.term = ev.target.value;
        clearTimeout(this.timers.search);
        this.timers.search = setTimeout(() => this.search(), 200);
    }

    setMode(mode) {
        if (this.state.mode === mode) {
            return;
        }
        this.state.mode = mode;
        this.backToList();
        this.search();
    }

    setStatus(status) {
        this.state.status = status;
        this.search();
    }

    get statusChips() {
        return [
            { key: "all", label: _t("All") },
            { key: "ready", label: _t("Ready") },
            { key: "waiting", label: _t("Waiting for stock") },
            { key: "late", label: _t("Late") },
            { key: "today", label: _t("Today") },
        ];
    }

    onWarehouseChange(ev) {
        this.state.warehouseId = ev.target.value;
        this.search();
    }

    // ------------------------------------------------------------------ one delivery

    async open(card) {
        this.state.detailLoading = true;
        this.state.result = null;
        try {
            const detail = await this.rpc(this.state.mode === "return" ? "return_detail" : "delivery_detail", [card.id]);
            if (!this.alive) {
                return;
            }
            this.state.picking = detail;
            this.state.lines = detail.lines.map((line) => this.state.mode === "return"
                ? { move_id: line.move_id, qty: "", count: "" }
                : {
                    move_id: line.move_id,
                    location_id: String(line.location_id || this.bestLocation(line) || ""),
                    qty: this.inputNumber(line.ordered),
                    count: line.count ? this.inputNumber(line.count) : "",
                    form_id: line.form_id || (line.forms[0]?.id ?? false),
                    size: line.size || "",
                    lot: "", // "" = as reserved, a lot id, or "new" with lotName typed
                    lotName: "",
                });
        } catch (error) {
            this.showError(error, _t("Unable to open the delivery."));
        } finally {
            this.state.detailLoading = false;
        }
    }

    /** This warehouse's store that holds the whole quantity, else the one with the most. */
    bestLocation(line) {
        const own = line.locations.filter((l) => !l.other);
        return (own.find((l) => l.free >= line.ordered) || own[0])?.id || false;
    }

    backToList() {
        this.state.picking = null;
        this.state.lines = [];
        this.state.confirm = null;
        this.focusSearch();
    }

    lineInput(index) {
        return this.state.lines[index];
    }

    onLineInput(index, field, ev) {
        this.state.lines[index][field] = ev.target.value;
    }

    /** The lot this line will leave with, when the store chose or typed one. */
    lotLabel(line, index) {
        const input = this.state.lines[index];
        if (input.lot === "new") {
            return (input.lotName || "").trim();
        }
        return line.lot_options.find((lot) => String(lot.id) === String(input.lot))?.name || "";
    }

    /** Lot-tracked, nothing with a lot reserved, and no lot chosen or typed: Odoo would refuse it. */
    needsLot(line, index) {
        const qty = this.number(this.state.lines[index].qty) || 0;
        return line.tracked && line.lot_missing && qty > 0 && !this.lotLabel(line, index);
    }

    isLot(index, lot) {
        return String(lot.id) === String(this.state.lines[index].lot);
    }

    onFormChange(index, ev) {
        this.state.lines[index].form_id = Number(ev.target.value) || false;
    }

    isWarehouse(warehouse) {
        return String(warehouse.id) === this.state.warehouseId;
    }

    isLocation(index, location) {
        return String(location.id) === String(this.state.lines[index].location_id);
    }

    chosenLocation(line, index) {
        const id = Number(this.state.lines[index].location_id);
        return line.locations.find((l) => l.id === id) || null;
    }

    /** More than is free at the chosen store: shown in orange, Odoo would not find it there. */
    isShort(line, index) {
        const location = this.chosenLocation(line, index);
        const qty = this.number(this.state.lines[index].qty);
        return location && Number.isFinite(qty) && qty > location.free + 1e-6;
    }

    // ------------------------------------------------------------------ validate

    askValidate() {
        if (!this.state.picking || this.state.working) {
            return;
        }
        const returning = this.state.mode === "return";
        const rows = this.state.picking.lines.map((line, index) => {
            const input = this.state.lines[index];
            const qty = this.number(input.qty) || 0;
            const limit = returning ? line.returnable : line.ordered;
            return {
                key: line.move_id, product: line.product,
                size: returning ? line.size : (input.size || "").trim(),
                sizeChanged: !returning && (input.size || "").trim() !== (line.size || ""),
                formChanged: !returning && input.form_id && input.form_id !== line.form_id,
                limit, limitText: returning ? line.delivered_text : line.ordered_text,
                qty, count: this.number(input.count) || 0,
                form: returning ? line.form : (line.forms.find((f) => f.id === input.form_id)?.name || line.form),
                rest: Math.max(limit - qty, 0),
                other: !returning && this.chosenLocation(line, index)?.other,
                lot: returning ? "" : this.lotLabel(line, index),
            };
        });
        const noLot = returning ? null : this.state.picking.lines.find((line, index) => this.needsLot(line, index));
        if (noLot) {
            this.notification.add(_t("%s: choose the lot, or type the correct lot number (ask your administrator).", noLot.product),
                { type: "warning" });
            return;
        }
        if (!rows.some((row) => row.qty > 0)) {
            this.notification.add(returning ? _t("Type the kg that came back on at least one line.")
                : _t("Type how much leaves on at least one line."), { type: "warning" });
            return;
        }
        if (returning && rows.some((row) => row.qty > row.limit + 1e-6)) {
            this.notification.add(_t("More than was delivered cannot come back."), { type: "warning" });
            return;
        }
        this.state.confirm = {
            rows,
            short: !returning && rows.some((row) => row.rest > 1e-6),
            backorder: true,
            charges: returning || !this.state.picking.can_charge ? [] : [
                { kind: "labour", name: _t("Labour Charge"), amount: "" },
                { kind: "transport", name: _t("Transport Charge"), amount: "" },
            ],
        };
    }

    addCharge() {
        this.state.confirm.charges.push({ kind: "other", name: "", amount: "" });
    }

    removeCharge(index) {
        this.state.confirm.charges.splice(index, 1);
    }

    get chargesTotal() {
        return (this.state.confirm?.charges || []).reduce((sum, c) => sum + (this.number(c.amount) || 0), 0);
    }

    formatMoney(value) {
        const currency = this.state.picking?.currency;
        const amount = Number(value || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
        if (!currency) {
            return amount;
        }
        return currency.position === "before" ? `${currency.symbol} ${amount}` : `${amount} ${currency.symbol}`;
    }

    closeConfirm() {
        this.state.confirm = null;
    }

    async confirmValidate() {
        const confirm = this.state.confirm;
        if (!confirm || this.state.working) {
            return;
        }
        this.state.working = true;
        const picking = this.state.picking;
        try {
            if (this.state.mode === "return") {
                const lines = this.state.lines.map((l) => ({ move_id: l.move_id, qty: this.number(l.qty) || 0, count_qty: this.number(l.count) || 0 }));
                const done = await this.rpc("validate_return", [picking.card.id, lines]);
                this.state.result = { kind: "return", from: picking.card.name, ...done };
                this.notification.add(_t("Return %s received.", done.name), { type: "success" });
            } else {
                const lines = this.state.lines.map((l) => ({
                    move_id: l.move_id, location_id: Number(l.location_id) || false, qty: this.number(l.qty) || 0,
                    count_qty: this.number(l.count) || 0, form_id: l.form_id || false, size: (l.size || "").trim(),
                    lot_id: l.lot && l.lot !== "new" ? Number(l.lot) : false,
                    lot_name: l.lot === "new" ? (l.lotName || "").trim() : "",
                }));
                const charges = (confirm.charges || [])
                    .map((c) => ({ kind: c.kind, name: (c.name || "").trim(), amount: this.number(c.amount) || 0 }))
                    .filter((c) => c.amount > 0);
                const done = await this.rpc("validate_delivery", [picking.card.id, lines, confirm.backorder, false, charges]);
                this.state.result = { kind: "deliver", customer: picking.customer.name, ...done };
                this.notification.add(_t("%s delivered.", done.pickings.map((p) => p.name).join(", ") || picking.card.name),
                    { type: "success" });
                if (done.charges.length) {
                    this.notification.add(_t("%s charge(s) added to %s.", done.charges.length, picking.customer.order),
                        { type: "success" });
                }
            }
            this.backToList();
            await this.search();
        } catch (error) {
            this.showError(error, _t("Unable to validate."));
        } finally {
            this.state.working = false;
        }
    }

    async documentAction(kind, id) {
        try {
            const action = await this.rpc("document_action", [kind, id]);
            await this.action.doAction(action);
        } catch (error) {
            this.showError(error, _t("Unable to open the document."));
        }
    }

    // ------------------------------------------------------------------ keyboard

    onRootKeydown(ev) {
        if (this.state.confirm) {
            if (ev.key === "Escape") {
                ev.preventDefault();
                this.closeConfirm();
            } else if (ev.key === "Enter" && ev.target.type !== "checkbox" && ev.target.type !== "radio") {
                ev.preventDefault();
                this.confirmValidate();
            }
            return;
        }
        if (this.state.picking) {
            if (ev.key === "Escape") {
                ev.preventDefault();
                this.backToList();
            } else if (ev.ctrlKey && ev.key === "Enter") {
                ev.preventDefault();
                this.askValidate();
            }
            return;
        }
        const count = this.state.list.length;
        if (!count || !["ArrowUp", "ArrowDown", "Enter"].includes(ev.key)) {
            return;
        }
        ev.preventDefault();
        if (ev.key === "ArrowUp") {
            this.state.highlighted = (this.state.highlighted - 1 + count) % count;
        } else if (ev.key === "ArrowDown") {
            this.state.highlighted = (this.state.highlighted + 1) % count;
        } else {
            this.open(this.state.list[this.state.highlighted]);
        }
    }

    // ------------------------------------------------------------------ helpers

    number(value) {
        return Number(String(value ?? "").replace(/,/g, ""));
    }

    inputNumber(value) {
        return value === null || value === undefined ? "" : String(Math.round(value * 1000) / 1000);
    }

    formatNumber(value) {
        return Number(value || 0).toLocaleString(undefined, { maximumFractionDigits: 2 });
    }

    get currentStep() {
        if (this.state.result && !this.state.picking) {
            return 4;
        }
        if (this.state.confirm) {
            return 3;
        }
        return this.state.picking ? 2 : 1;
    }

    get totalGiving() {
        return this.state.lines.reduce((sum, line) => sum + (this.number(line.qty) || 0), 0);
    }
}

registry.category("actions").add("metal_quick_delivery", QuickDelivery);
