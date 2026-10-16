import { Component, onMounted, onWillStart, onWillUnmount, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

const EMPTY_LINE = () => ({
    product: null,
    location: null,
    lotChoice: [],
    size: "",
    countQty: "",
    formId: false,
    qty: "",
    rate: "",
    pricing: null, // the customer's last price, the product price, the cost check
});

export class QuickQuote extends Component {
    static template = "dotbd_metal_trade.QuickQuote";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.customerRef = useRef("customer");
        this.itemRef = useRef("item");
        this.countRef = useRef("count");
        this.qtyRef = useRef("qty");
        this.rateRef = useRef("rate");
        this.sizeRef = useRef("size");
        this.promptRef = useRef("prompt");
        this.newNameRef = useRef("newName");
        this.newPhoneRef = useRef("newPhone");
        this.newStreetRef = useRef("newStreet");
        this.state = useState({
            boot: null,
            loading: true,
            customer: null,
            customerTerm: "",
            customers: [],
            items: [],
            itemTerm: "",
            locations: [],
            lots: [],
            hasMore: false,
            inStockOnly: true,
            panel: "customer",
            highlighted: 0,
            activeField: "customer",
            searching: false,
            locationsLoading: false,
            edit: EMPTY_LINE(),
            lines: [],
            note: "",
            errors: {customer: "", lines: "", editing: ""},
            saving: false,
            result: null,
            prompt: null, // "did the customer want more?" before saving
            newCustomer: null, // the "add new customer" form, when the customer is not in the list
            config: null, // the variant picker of a product with several variants (grade, surface, size...)
        });
        this.timers = {};
        this.serial = {customers: 0, items: 0, locations: 0, price: 0};
        this.alive = true;

        onWillStart(async () => {
            try {
                const [boot] = await Promise.all([
                    this.rpc("bootstrap"),
                    this.searchCustomers(),
                ]);
                this.state.boot = boot;
            } catch (error) {
                this.showError(error, _t("Unable to open Quick Quotation."));
            } finally {
                this.state.loading = false;
            }
        });
        onMounted(() => this.focus("customer"));
        onWillUnmount(() => {
            this.alive = false;
            Object.values(this.timers).forEach(clearTimeout);
        });
    }

    rpc(method, args = []) {
        return this.orm.call("metal.quick.quote", method, args);
    }

    showError(error, fallback) {
        const message = error.data?.message || error.message || fallback;
        this.notification.add(message, {type: "danger"});
        return message;
    }

    focus(name) {
        clearTimeout(this.timers.focus);
        this.timers.focus = setTimeout(() => {
            const refs = {
                customer: this.customerRef,
                item: this.itemRef,
                count: this.countRef,
                qty: this.qtyRef,
                rate: this.rateRef,
                size: this.sizeRef,
                newName: this.newNameRef,
                newPhone: this.newPhoneRef,
                newStreet: this.newStreetRef,
            };
            // a box that has just been asked for (the new customer form) may not be drawn yet: try again shortly
            const tryFocus = (left) => {
                const el = refs[name]?.el;
                if (el) {
                    el.focus();
                    el.select?.();
                } else if (left) {
                    this.timers.focus = setTimeout(() => tryFocus(left - 1), 30);
                }
            };
            tryFocus(10);
        });
    }

    debounce(key, callback) {
        clearTimeout(this.timers[key]);
        this.timers[key] = setTimeout(callback, 200);
    }

    async searchCustomers() {
        const serial = ++this.serial.customers;
        this.state.searching = true;
        try {
            const rows = await this.rpc("search_customers", [this.state.customerTerm]);
            if (this.alive && serial === this.serial.customers) {
                this.state.customers = rows;
                this.state.highlighted = 0;
            }
        } catch (error) {
            if (this.alive && serial === this.serial.customers) {
                this.showError(error, _t("Unable to search customers."));
            }
        } finally {
            if (this.alive && serial === this.serial.customers) {
                this.state.searching = false;
            }
        }
    }

    onCustomerInput(ev) {
        this.state.newCustomer = null;
        this.state.customerTerm = ev.target.value;
        this.state.customer = null;
        this.state.result = null;
        this.state.panel = "customer";
        this.state.activeField = "customer";
        this.state.errors.customer = "";
        ++this.serial.customers;
        this.debounce("customers", () => this.searchCustomers());
    }

    onCustomerFocus() {
        this.state.panel = "customer";
        this.state.activeField = "customer";
        this.state.highlighted = 0;
        if (!this.state.customers.length) {
            this.searchCustomers();
        }
    }

    chooseCustomer(customer) {
        this.state.newCustomer = null;
        ++this.serial.customers;
        clearTimeout(this.timers.customers);
        this.state.customer = customer;
        this.state.customerTerm = customer.name;
        this.state.customers = [];
        this.state.errors.customer = "";
        this.state.panel = "items";
        this.searchItems();
        this.focus("item");
    }

    changeCustomer() {
        this.state.customer = null;
        this.state.customerTerm = "";
        this.state.result = null;
        this.state.panel = "customer";
        this.searchCustomers();
        this.focus("customer");
    }

    /** The customer is not in the list: what was typed becomes the name, or the mobile when it is a number. */
    openNewCustomer() {
        const term = this.state.customerTerm.trim();
        const isPhone = /^[+\d][\d\s-]{4,}$/.test(term);
        this.state.newCustomer = {name: isPhone ? "" : term, phone: isPhone ? term : "", street: "", error: "", saving: false};
        this.state.panel = "customer";
        this.state.activeField = "newCustomer";
        this.focus(isPhone ? "newName" : (term ? "newPhone" : "newName"));
    }

    closeNewCustomer() {
        this.state.newCustomer = null;
        this.state.activeField = "customer";
        this.focus("customer");
    }

    onNewCustomerKeydown(field, ev) {
        if (ev.key === "Escape") {
            ev.preventDefault();
            ev.stopPropagation();
            this.closeNewCustomer();
        } else if (ev.key === "Enter") {
            ev.preventDefault();
            ev.stopPropagation(); // the panel list must not take the same Enter
            const next = {newName: "newPhone", newPhone: "newStreet"}[field];
            if (next && !ev.ctrlKey) {
                this.focus(next);
            } else {
                this.saveNewCustomer();
            }
        }
    }

    async saveNewCustomer() {
        const form = this.state.newCustomer;
        if (!form || form.saving) {
            return;
        }
        if (!form.name.trim()) {
            form.error = _t("Type the customer's name.");
            this.focus("newName");
            return;
        }
        form.saving = true;
        form.error = "";
        try {
            const customer = await this.rpc("create_customer", [form.name, form.phone, form.street]);
            if (!this.alive) {
                return;
            }
            this.notification.add(_t("Customer %s added.", customer.name), {type: "success"});
            this.chooseCustomer(customer);
        } catch (error) {
            if (this.alive && this.state.newCustomer === form) {
                form.error = error.data?.message || error.message || _t("Unable to add the customer.");
            }
        } finally {
            form.saving = false;
        }
    }

    async searchItems() {
        const serial = ++this.serial.items;
        this.state.searching = true;
        try {
            const data = await this.rpc("search_items", [this.state.itemTerm, this.state.inStockOnly, 40]);
            if (this.alive && serial === this.serial.items) {
                this.state.items = data.items;
                this.state.hasMore = data.has_more;
                this.state.highlighted = 0;
            }
        } catch (error) {
            if (this.alive && serial === this.serial.items) {
                this.showError(error, _t("Unable to search stock items."));
            }
        } finally {
            if (this.alive && serial === this.serial.items) {
                this.state.searching = false;
            }
        }
    }

    onItemInput(ev) {
        this.state.config = null;
        this.state.itemTerm = ev.target.value;
        this.state.edit = EMPTY_LINE();
        this.state.panel = "items";
        this.state.activeField = "item";
        this.state.errors.editing = "";
        ++this.serial.items;
        this.debounce("items", () => this.searchItems());
    }

    onItemFocus() {
        this.state.panel = "items";
        this.state.activeField = "item";
        this.state.highlighted = 0;
        if (!this.state.items.length) {
            this.searchItems();
        }
    }

    toggleInStock(ev) {
        this.state.inStockOnly = ev.target.checked;
        this.searchItems();
        this.focus("item");
    }

    async chooseItem(item) {
        if (item.variant_count > 1) {
            return this.openConfigurator(item);
        }
        this.state.config = null;
        ++this.serial.items;
        clearTimeout(this.timers.items);
        this.state.edit = {...EMPTY_LINE(), product: item, rate: this.inputNumber(item.price)};
        this.state.itemTerm = item.name;
        this.state.panel = "locations";
        this.state.activeField = "location";
        this.state.locations = [];
        this.state.highlighted = 0;
        this.state.locationsLoading = true;
        const serial = ++this.serial.locations;
        try {
            const data = await this.rpc("item_locations", [item.id, this.state.customer?.id || false]);
            if (this.alive && serial === this.serial.locations) {
                this.state.edit.product = {...item, ...data.product, forms: data.forms || []};
                this.state.edit.pricing = data.pricing || null;
                // customer-wise price: the rate starts at what this customer paid last time, unless already typed
                if (data.pricing?.use_last && this.state.edit.rate === this.inputNumber(item.price)) {
                    this.state.edit.rate = this.inputNumber(data.pricing.last_price);
                }
                this.checkPrice();
                this.state.locations = data.locations;
                this.state.lots = (data.lots || []).map((lot) => ({...lot, qty: ""}));
                this.state.edit.formId = data.forms?.length ? data.forms[0].id : false;
            }
        } catch (error) {
            if (this.alive && serial === this.serial.locations) {
                this.showError(error, _t("Unable to load item locations."));
                this.clearEditing();
            }
        } finally {
            if (this.alive && serial === this.serial.locations) {
                this.state.locationsLoading = false;
            }
        }
    }

    /** "Configure your product": one row per attribute, ← → change the value, ↑ ↓ change the attribute. */
    async openConfigurator(item) {
        ++this.serial.items;
        clearTimeout(this.timers.items);
        const serial = ++this.serial.locations;
        this.state.itemTerm = item.name;
        this.state.panel = "configure";
        this.state.activeField = "configure";
        this.state.config = {loading: true, name: item.name, attributes: [], fixed: [], variants: [], choice: {}, row: 0};
        try {
            const data = await this.rpc("item_variants", [item.template_id]);
            if (!this.alive || serial !== this.serial.locations) {
                return;
            }
            // start on the best stocked variant among those the search found
            const start = data.variants.find((v) => v.id === item.id) || data.variants[0];
            const choice = {};
            for (const attribute of data.attributes) {
                choice[attribute.id] = attribute.values.find((value) => start?.values.includes(value.id))?.id
                    || attribute.values[0].id;
            }
            this.state.config = {...data, name: data.template.name, choice, row: 0, loading: false};
        } catch (error) {
            if (this.alive && serial === this.serial.locations) {
                this.showError(error, _t("Unable to load the variants."));
                this.closeConfigurator();
            }
        }
    }

    closeConfigurator() {
        this.state.config = null;
        this.state.panel = "items";
        this.state.activeField = "item";
        this.state.highlighted = 0;
        this.focus("item");
    }

    variantFor(choice) {
        const config = this.state.config;
        return config?.variants.find((v) => config.attributes.every((a) => v.values.includes(choice[a.id]))) || null;
    }

    get configVariant() {
        return this.state.config ? this.variantFor(this.state.config.choice) : null;
    }

    /** The variant a value would give with the other choices kept; null when no such variant is made. */
    valueVariant(attribute, value) {
        return this.variantFor({...this.state.config.choice, [attribute.id]: value.id});
    }

    pickValue(attribute, value, rowIndex = null) {
        const config = this.state.config;
        if (rowIndex !== null) {
            config.row = rowIndex;
        }
        // a combination that is not made stays chosen and shows as such, like the product configurator
        config.choice = {...config.choice, [attribute.id]: value.id};
    }

    onConfigureKey(ev) {
        const config = this.state.config;
        if (!config || config.loading) {
            return;
        }
        const attributes = config.attributes;
        if (ev.key === "ArrowUp" || ev.key === "ArrowDown") {
            ev.preventDefault();
            if (attributes.length) {
                config.row = (config.row + (ev.key === "ArrowUp" ? -1 : 1) + attributes.length) % attributes.length;
            }
        } else if ((ev.key === "ArrowLeft" || ev.key === "ArrowRight") && attributes.length) {
            ev.preventDefault();
            const attribute = attributes[config.row];
            const index = attribute.values.findIndex((v) => v.id === config.choice[attribute.id]);
            const next = (index + (ev.key === "ArrowLeft" ? -1 : 1) + attribute.values.length) % attribute.values.length;
            this.pickValue(attribute, attribute.values[next]);
        } else if (ev.key === "Enter") {
            ev.preventDefault();
            this.confirmVariant();
        }
    }

    confirmVariant() {
        const variant = this.configVariant;
        if (!variant) {
            this.notification.add(_t("This combination is not made. Choose other values."), {type: "warning"});
            return;
        }
        this.chooseItem(variant);
    }

    chooseLocation(location) {
        if (this.chosenLots.length) {
            this.clearLotChoice();
        }
        this.state.edit.location = location || null;
        // the form most stocked at that location, else the product's first form
        if (location?.count_uom_id) {
            this.state.edit.formId = location.count_uom_id;
        }
        this.state.panel = "summary";
        this.state.activeField = "size";
        this.state.errors.editing = "";
        this.focus("size");
    }

    showLocations() {
        this.state.panel = "locations";
        this.state.activeField = "location";
        const selected = this.state.locations.findIndex((location) => location.id === this.state.edit.location?.id);
        this.state.highlighted = selected >= 0 ? selected : 0;
    }

    onLotInput(lot, ev) {
        lot.qty = ev.target.value;
        this.state.errors.editing = "";
    }

    setLotAll(lot, ev) {
        lot.qty = this.inputNumber(lot.free);
        ev.currentTarget.previousElementSibling?.focus();
    }

    onLotKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            ev.stopPropagation();
            if (this.hasLotSelection) {
                this.useChosenLots();
            }
        } else if (ev.key === "Tab") {
            const inputs = [...ev.currentTarget.closest(".o_qq_lots").querySelectorAll(".o_qq_lot_qty")];
            if (inputs.length < 2) {
                return;
            }
            const index = inputs.indexOf(ev.currentTarget);
            const next = (index + (ev.shiftKey ? -1 : 1) + inputs.length) % inputs.length;
            ev.preventDefault();
            inputs[next]?.focus();
            inputs[next]?.select();
        } else if (ev.key === "Escape") {
            ev.preventDefault();
            ev.stopPropagation();
            const locationIndex = this.state.locations.findIndex(
                (location) => location.id === ev.currentTarget.closest(".o_qq_lot_row")?.dataset.locationId * 1
            );
            this.state.highlighted = locationIndex >= 0 ? locationIndex : 0;
            this.state.activeField = "location";
            const rows = ev.currentTarget.closest(".o_qq_panel_rows").querySelectorAll(".o_qq_location_row");
            (rows[this.state.highlighted] || ev.currentTarget.closest(".o_qq_panel_rows").querySelector(".o_qq_no_location"))?.focus();
        } else if (ev.key === "ArrowUp" || ev.key === "ArrowDown") {
            ev.stopPropagation();
        }
    }

    useChosenLots() {
        const lotChoice = this.state.lots
            .map((lot) => {
                const {qty, ...lotData} = lot;
                return {lot: lotData, qty: this.number(qty)};
            })
            .filter((choice) => Number.isFinite(choice.qty) && choice.qty > 0);
        if (!lotChoice.length) {
            return;
        }
        const locationIds = new Set(lotChoice.map((choice) => choice.lot.location_id));
        this.state.edit.lotChoice = lotChoice;
        this.state.edit.qty = this.inputNumber(lotChoice.reduce((sum, choice) => sum + choice.qty, 0));
        this.checkPrice();
        if (locationIds.size === 1) {
            const locationId = lotChoice[0].lot.location_id;
            this.state.edit.location = this.locationForLots(locationId, lotChoice);
            if (this.state.edit.location.count_uom_id) {
                this.state.edit.formId = this.state.edit.location.count_uom_id;
            }
        } else {
            this.state.edit.location = null;
        }
        this.state.panel = "summary";
        this.state.activeField = "size";
        this.state.errors.editing = "";
        this.focus("size");
    }

    clearLotChoice() {
        this.state.edit.lotChoice = [];
        for (const lot of this.state.lots) {
            lot.qty = "";
        }
    }

    locationForLots(locationId, choices) {
        const known = this.state.locations.find((location) => location.id === locationId);
        if (known) {
            return {...known};
        }
        const first = choices[0].lot;
        const free = choices.reduce((sum, choice) => sum + choice.lot.free, 0);
        return {
            id: locationId,
            name: first.location,
            warehouse: first.warehouse,
            free,
            free_text: this.formatNumber(free),
        };
    }

    onEditInput(field, ev) {
        this.state.edit[field] = ev.target.value;
        this.state.errors.editing = "";
        if (field === "rate") {
            this.debounce("price", () => this.checkPrice());
        }
    }

    /** Ask the server whether the rate is below cost (the chosen coils' own cost when there are some). */
    async checkPrice(target = null) {
        const edit = target || this.state.edit;
        const product = edit.product;
        const rate = this.number(edit.rate);
        if (!product || String(edit.rate ?? "").trim() === "" || !Number.isFinite(rate)) {
            return;
        }
        const lots = (target ? target.lots || [] : edit.lotChoice || []).map((choice) => ({lot_id: choice.lot.id, qty: choice.qty}));
        const serial = target ? 0 : ++this.serial.price;
        try {
            const pricing = await this.rpc("price_check", [product.id, this.state.customer?.id || false, rate, lots]);
            if (!this.alive) {
                return;
            }
            if (target) {
                target.pricing = pricing;
            } else if (serial === this.serial.price && this.state.edit.product?.id === product.id) {
                this.state.edit.pricing = pricing;
            }
        } catch {
            // only a hint: the quotation is checked again when it is saved
        }
    }

    onFieldFocus(field) {
        this.state.activeField = field;
        this.state.panel = "summary";
    }

    onFieldKeydown(field, ev) {
        if (ev.key === "Enter" && !ev.ctrlKey && !ev.metaKey) {
            ev.preventDefault();
            ev.stopPropagation(); // handled here: the panel list must not take the same Enter
            if (field === "size") {
                this.focus("count");
            } else if (field === "count") {
                this.suggestWeight();
                this.focus("qty");
            } else if (field === "qty") {
                this.focus("rate");
            } else if (field === "rate") {
                this.commitLine();
            }
        }
    }

    onItemKeydown(ev) {
        if (ev.key === "Backspace" && !this.state.itemTerm && this.state.lines.length) {
            ev.preventDefault();
            this.editPreviousLine();
        }
    }

    onRootKeydown(ev) {
        if (this.state.prompt) {
            // the question is open: Enter answers it, Esc goes back to the lines
            if (ev.key === "Escape") {
                ev.preventDefault();
                this.closePrompt();
            } else if (ev.key === "Enter" || (ev.ctrlKey && ev.key.toLowerCase() === "s")) {
                ev.preventDefault();
                this.answerPrompt();
            }
            return;
        }
        if (ev.ctrlKey && ev.key.toLowerCase() === "s") {
            ev.preventDefault();
            this.save(false);
            return;
        }
        if (ev.ctrlKey && ev.key === "Enter") {
            ev.preventDefault();
            if (this.state.boot?.can_confirm) {
                this.save(true);
            }
            return;
        }
        if (ev.ctrlKey && ev.key === "Delete") {
            ev.preventDefault();
            this.clearEditing();
            return;
        }
        if (ev.key === "Escape") {
            ev.preventDefault();
            this.goBack();
            return;
        }
        if (this.state.panel === "configure") {
            this.onConfigureKey(ev);
            return;
        }
        const count = this.panelRowCount;
        if (!count || !["ArrowUp", "ArrowDown", "Enter"].includes(ev.key)) {
            return;
        }
        ev.preventDefault();
        if (ev.key === "ArrowUp") {
            this.state.highlighted = (this.state.highlighted - 1 + count) % count;
        } else if (ev.key === "ArrowDown") {
            this.state.highlighted = (this.state.highlighted + 1) % count;
        } else {
            this.chooseHighlighted();
        }
    }

    get panelRowCount() {
        if (this.state.panel === "customer") {
            // the last row is "Add new customer"
            return this.state.newCustomer || this.state.searching ? 0 : this.state.customers.length + 1;
        }
        if (this.state.panel === "items") {
            return this.state.items.length;
        }
        if (this.state.panel === "locations" && !this.state.locationsLoading) {
            return this.state.locations.length + 1;
        }
        return 0;
    }

    chooseHighlighted() {
        const index = this.state.highlighted;
        if (this.state.panel === "customer") {
            const customer = this.state.customers[index];
            if (customer) {
                this.chooseCustomer(customer);
            } else {
                this.openNewCustomer();
            }
        } else if (this.state.panel === "items") {
            const item = this.state.items[index];
            if (item) {
                this.chooseItem(item);
            }
        } else if (this.state.panel === "locations") {
            this.chooseLocation(this.state.locations[index] || null);
        }
    }

    goBack() {
        if (this.state.activeField === "rate") {
            this.state.activeField = "qty";
            this.focus("qty");
        } else if (this.state.activeField === "qty") {
            this.state.activeField = "count";
            this.focus("count");
        } else if (this.state.activeField === "count") {
            this.state.activeField = "size";
            this.focus("size");
        } else if (this.state.activeField === "size") {
            this.state.panel = "locations";
            this.state.activeField = "location";
            this.state.highlighted = 0;
        } else if (this.state.activeField === "configure") {
            this.closeConfigurator();
        } else if (this.state.activeField === "location") {
            this.clearEditing();
        } else if (this.state.activeField === "item") {
            this.clearEditing();
        }
    }

    commitLine() {
        const qty = this.number(this.state.edit.qty);
        const rate = this.number(this.state.edit.rate);
        const countQty = this.optionalNumber(this.state.edit.countQty);
        if (!this.state.edit.product) {
            this.state.errors.editing = _t("Choose a stock item.");
            this.focus("item");
            return;
        }
        if (!Number.isFinite(qty) || qty <= 0) {
            this.state.errors.editing = _t("Enter a quantity greater than zero.");
            this.focus("qty");
            return;
        }
        if (!Number.isFinite(rate) || rate < 0) {
            this.state.errors.editing = _t("Enter a valid rate.");
            this.focus("rate");
            return;
        }
        if (countQty !== null && (!Number.isFinite(countQty) || countQty < 0)) {
            this.state.errors.editing = _t("Enter a valid count.");
            this.focus("count");
            return;
        }
        const lotChoice = this.state.edit.lotChoice || [];
        const groups = lotChoice.length ? this.groupLotsByLocation(lotChoice) : [{
            location: this.state.edit.location ? {...this.state.edit.location} : null,
            lots: null,
            qty,
        }];
        const lotTotal = lotChoice.reduce((sum, choice) => sum + choice.qty, 0);
        const baseKey = `${Date.now()}-${this.state.lines.length}`;
        for (const [index, group] of groups.entries()) {
            const lineQty = groups.length === 1 ? qty : group.qty;
            const lineCount = countQty === null || !lotChoice.length
                ? null
                : Math.round(countQty * (group.qty / lotTotal) * 100) / 100;
            this.state.lines.push({
                key: `${baseKey}-${index}`,
                product: {...this.state.edit.product},
                location: group.location,
                lots: group.lots,
                size: (this.state.edit.size || "").trim(),
                countQty: lotChoice.length ? lineCount : countQty,
                formId: countQty !== null ? this.state.edit.formId : false,
                formName: countQty !== null ? this.formName(this.state.edit.formId) : "",
                qty: lineQty,
                rate,
                amount: lineQty * rate,
                pricing: this.state.edit.pricing ? {...this.state.edit.pricing} : null,
            });
            this.checkPrice(this.state.lines[this.state.lines.length - 1]);
        }
        this.state.errors.lines = "";
        this.clearEditing();
    }

    groupLotsByLocation(lotChoice) {
        const grouped = new Map();
        for (const choice of lotChoice) {
            const locationId = choice.lot.location_id;
            if (!grouped.has(locationId)) {
                grouped.set(locationId, []);
            }
            grouped.get(locationId).push({lot: {...choice.lot}, qty: choice.qty});
        }
        return [...grouped.entries()].map(([locationId, lots]) => ({
            location: this.locationForLots(locationId, lots),
            lots,
            qty: lots.reduce((sum, choice) => sum + choice.qty, 0),
        }));
    }

    async editPreviousLine() {
        const line = this.state.lines.pop();
        if (!line) {
            return;
        }
        this.state.edit = {
            product: {...line.product},
            location: line.location ? {...line.location} : null,
            lotChoice: line.lots ? line.lots.map((choice) => ({lot: {...choice.lot}, qty: choice.qty})) : [],
            size: line.size || "",
            countQty: line.countQty === null ? "" : this.inputNumber(line.countQty),
            formId: line.formId || false,
            qty: this.inputNumber(line.qty),
            rate: this.inputNumber(line.rate),
            pricing: line.pricing || null,
        };
        this.state.itemTerm = line.product.name;
        this.state.panel = "summary";
        this.state.activeField = "item";
        const serial = ++this.serial.locations;
        try {
            const data = await this.rpc("item_locations", [line.product.id, this.state.customer?.id || false]);
            if (this.alive && serial === this.serial.locations) {
                this.state.locations = data.locations;
                this.state.edit.pricing = data.pricing || null;
                this.checkPrice();
                const chosen = new Map((line.lots || []).map((choice) => [
                    `${choice.lot.id}-${choice.lot.location_id}`,
                    choice.qty,
                ]));
                this.state.lots = (data.lots || []).map((lot) => ({
                    ...lot,
                    qty: chosen.has(`${lot.id}-${lot.location_id}`)
                        ? this.inputNumber(chosen.get(`${lot.id}-${lot.location_id}`))
                        : "",
                }));
            }
        } catch (error) {
            this.showError(error, _t("Unable to refresh item locations."));
        }
        this.focus("item");
    }

    deleteLine(key) {
        if (!this.state.saving) {
            this.state.lines = this.state.lines.filter((line) => line.key !== key);
        }
    }

    clearEditing() {
        ++this.serial.locations;
        this.state.config = null;
        this.state.edit = EMPTY_LINE();
        this.state.itemTerm = "";
        this.state.locations = [];
        this.state.lots = [];
        this.state.panel = "items";
        this.state.activeField = "item";
        this.state.highlighted = 0;
        this.state.errors.editing = "";
        this.searchItems();
        this.focus("item");
    }

    clearAll() {
        ++this.serial.customers;
        ++this.serial.items;
        ++this.serial.locations;
        clearTimeout(this.timers.customers);
        clearTimeout(this.timers.items);
        this.state.customer = null;
        this.state.customerTerm = "";
        this.state.customers = [];
        this.state.items = [];
        this.state.locations = [];
        this.state.lots = [];
        this.state.itemTerm = "";
        this.state.edit = EMPTY_LINE();
        this.state.lines = [];
        this.state.note = "";
        this.state.result = null;
        this.state.errors = {customer: "", lines: "", editing: ""};
        this.state.panel = "customer";
        this.state.activeField = "customer";
        this.state.highlighted = 0;
        this.searchCustomers();
        this.focus("customer");
    }

    validateForSave() {
        this.state.errors.customer = this.state.customer ? "" : _t("Choose a customer before saving.");
        this.state.errors.lines = this.state.lines.length ? "" : _t("Add at least one item with a positive quantity.");
        return !this.state.errors.customer && !this.state.errors.lines;
    }

    /** A line still being typed (item and kg given) counts: add it before saving. */
    commitPendingLine() {
        const edit = this.state.edit;
        if (edit.product && this.number(edit.qty) > 0) {
            this.commitLine();
        }
    }

    /** Save asks first whether the customer wanted more than what is quoted. */
    save(confirm, decision = "full_demand") {
        if (this.state.saving || this.state.prompt || (confirm && !this.state.boot?.can_confirm)) {
            return;
        }
        this.commitPendingLine();
        if (!this.validateForSave()) {
            // say it loudly and put the cursor where the missing thing is
            this.notification.add(this.state.errors.customer || this.state.errors.lines, {type: "warning"});
            if (this.state.errors.customer) {
                this.state.panel = "customer";
                this.state.activeField = "customer";
                this.focus("customer");
            } else {
                this.focus("item");
            }
            return;
        }
        if (decision === "cancelled") {
            return this.doSave(false, "cancelled", {});
        }
        this.state.prompt = {
            confirm,
            rows: this.state.lines.map((line) => ({
                key: line.key,
                name: line.product.name,
                code: line.product.code,
                location: this.lineLocationName(line),
                qty: line.qty,
                free: line.location ? line.location.free : null,
                asked: "",
            })),
        };
        setTimeout(() => this.promptRef.el?.querySelector("input")?.focus());
    }

    closePrompt() {
        this.state.prompt = null;
        this.focus("item");
    }

    onPromptInput(row, ev) {
        row.asked = ev.target.value;
    }

    /** Empty boxes mean "no, that was all": save as typed. A bigger number is kept as demand. */
    answerPrompt(skip = false) {
        const prompt = this.state.prompt;
        if (!prompt) {
            return;
        }
        const asked = {};
        if (!skip) {
            for (const row of prompt.rows) {
                const wanted = this.number(row.asked);
                if (Number.isFinite(wanted) && wanted > row.qty) {
                    asked[row.key] = wanted;
                }
            }
        }
        this.state.prompt = null;
        return this.doSave(prompt.confirm, "full_demand", asked);
    }

    async doSave(confirm, decision, asked) {
        this.state.saving = true;
        try {
            const lines = this.state.lines.map((line) => ({
                product_id: line.product.id,
                location_id: line.location?.id || false,
                asked: asked[line.key] || false,
                qty: line.qty,
                price: line.rate,
                size: line.size || false,
                count_qty: line.countQty === null ? false : line.countQty,
                count_uom_id: line.countQty === null ? false : line.formId || false,
                lots: line.lots ? line.lots.map((choice) => ({lot_id: choice.lot.id, qty: choice.qty})) : [],
            }));
            const result = await this.rpc("create_quotation", [
                this.state.customer.id,
                lines,
                this.state.note,
                confirm,
                decision,
            ]);
            this.state.result = result;
            let message = _t("Demand recorded in %s.", result.query_name);
            if (result.id) {
                message = result.state === "sale"
                    ? _t("Sales order %s confirmed for %s.", result.name, result.amount_text)
                    : _t("Quotation %s saved for %s.", result.name, result.amount_text);
            }
            this.notification.add(message, {type: "success"});
        } catch (error) {
            this.showError(error, _t("Unable to save the quotation."));
        } finally {
            this.state.saving = false;
        }
    }

    openResult() {
        if (!this.state.result) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "sale.order",
            res_id: this.state.result.id,
            views: [[false, "form"]],
        });
    }

    /** Print, e-mail or SMS the saved quotation with Odoo's own windows. */
    async documentAction(kind) {
        if (!this.state.result?.id) {
            return;
        }
        try {
            const action = await this.rpc("document_action", [this.state.result.id, kind]);
            await this.action.doAction(action);
        } catch (error) {
            this.showError(error, _t("Unable to open it."));
        }
    }

    openQuery() {
        if (this.state.result?.query_id) {
            this.action.doAction({
                type: "ir.actions.act_window",
                res_model: "metal.order.query",
                res_id: this.state.result.query_id,
                views: [[false, "form"]],
            });
        }
    }

    newQuotation() {
        this.clearAll();
    }

    number(value) {
        return Number(String(value ?? "").replace(/,/g, ""));
    }

    optionalNumber(value) {
        return String(value ?? "").trim() === "" ? null : this.number(value);
    }

    inputNumber(value) {
        return value === null || value === undefined ? "" : String(value);
    }

    formatNumber(value, digits = 2) {
        return Number(value || 0).toLocaleString(undefined, {
            minimumFractionDigits: 0,
            maximumFractionDigits: digits,
        });
    }

    formatMoney(value) {
        const currency = this.state.boot?.currency;
        if (!currency) {
            return this.formatNumber(value, 2);
        }
        const amount = Number(value || 0).toLocaleString(undefined, {
            minimumFractionDigits: currency.digits,
            maximumFractionDigits: currency.digits,
        });
        return currency.position === "before" ? `${currency.symbol} ${amount}` : `${amount} ${currency.symbol}`;
    }

    /** The line being typed counts in the totals as soon as it has an item and kg. */
    get pendingQty() {
        const qty = this.number(this.state.edit.qty);
        return this.state.edit.product && Number.isFinite(qty) && qty > 0 ? qty : 0;
    }

    get totalQty() {
        return this.state.lines.reduce((sum, line) => sum + line.qty, 0) + this.pendingQty;
    }

    get totalAmount() {
        return this.state.lines.reduce((sum, line) => sum + line.amount, 0) + (this.pendingQty ? this.editAmount : 0);
    }

    get editStarted() {
        return Boolean(this.state.edit.product || this.state.itemTerm);
    }

    /** The mouse way of pressing Enter on the rate: add the typed line, or go to the item box of a new one. */
    addLine() {
        if (this.state.edit.product) {
            this.commitLine();
        } else {
            this.focus("item");
        }
    }

    get editAmount() {
        const qty = this.number(this.state.edit.qty);
        const rate = this.number(this.state.edit.rate);
        return Number.isFinite(qty) && Number.isFinite(rate) ? qty * rate : 0;
    }

    isShort(line) {
        return Boolean(line.location && line.qty > line.location.free);
    }

    lineLocationName(line) {
        return line.location?.name || _t("Warehouse decides");
    }

    lotQtyLabel(lot) {
        return _t("kg from %s", lot.name);
    }

    isLotLocationActive(lot) {
        return this.state.locations[this.state.highlighted]?.id === lot.location_id;
    }

    get chosenLots() {
        return this.state.edit.lotChoice || [];
    }

    get hasLotSelection() {
        return this.state.lots.some((lot) => {
            const qty = this.number(lot.qty);
            return Number.isFinite(qty) && qty > 0;
        });
    }

    get pendingLotQty() {
        return this.state.lots.reduce((sum, lot) => {
            const qty = this.number(lot.qty);
            return sum + (Number.isFinite(qty) && qty > 0 ? qty : 0);
        }, 0);
    }

    get pendingLotCount() {
        return this.state.lots.filter((lot) => {
            const qty = this.number(lot.qty);
            return Number.isFinite(qty) && qty > 0;
        }).length;
    }

    get lotChoiceTotal() {
        return this.chosenLots.reduce((sum, choice) => sum + choice.qty, 0);
    }

    get lotChoiceLocationCount() {
        return new Set(this.chosenLots.map((choice) => choice.lot.location_id)).size;
    }

    get lotChoiceLabel() {
        return _t("%s lots · %s kg", this.chosenLots.length, this.formatNumber(this.lotChoiceTotal));
    }

    get lotChoicePlaceLabel() {
        return this.lotChoiceLocationCount > 1
            ? _t("%s lots in %s places", this.chosenLots.length, this.lotChoiceLocationCount)
            : this.state.edit.location?.name || _t("Warehouse decides");
    }

    get lotQtyMismatch() {
        const qty = this.number(this.state.edit.qty);
        return Boolean(this.chosenLots.length && Number.isFinite(qty) && qty > 0 &&
            Math.abs(qty - this.lotChoiceTotal) > 0.000001);
    }

    get lotCoverageText() {
        return _t(
            "Lots cover %s of %s kg",
            this.formatNumber(this.lotChoiceTotal),
            this.formatNumber(this.number(this.state.edit.qty))
        );
    }

    get selectedLocationLabel() {
        return this.chosenLots.length ? this.lotChoicePlaceLabel : this.state.edit.location?.name || _t("Warehouse decides");
    }

    get selectedFreeText() {
        return this.state.edit.location?.free_text || "—";
    }

    get selectedCounts() {
        return this.state.edit.location?.counts || _t("No count available");
    }

    get countUnit() {
        return this.formName(this.state.edit.formId);
    }

    get forms() {
        return this.state.edit.product?.forms || [];
    }

    formName(formId) {
        return this.forms.find((form) => form.id === formId)?.name || "";
    }

    onFormChange(ev) {
        this.state.edit.formId = parseInt(ev.target.value) || false;
        this.focus("count");
    }

    /** 20 pieces of a 5 kg form: offer 100 kg when the weight is still empty. */
    suggestWeight() {
        const count = this.optionalNumber(this.state.edit.countQty);
        const form = this.forms.find((f) => f.id === this.state.edit.formId);
        if (count && form?.weight && !this.state.edit.qty) {
            this.state.edit.qty = this.inputNumber(Math.round(count * form.weight * 100) / 100);
        }
    }

    get itemPanelCount() {
        return this.state.items.length;
    }

    get currentStep() {
        if (this.state.saving || this.state.result) {
            return 5;
        }
        if (!this.state.customer || this.state.panel === "customer") {
            return 1;
        }
        if (this.state.panel === "items") {
            return 2;
        }
        if (this.state.panel === "locations") {
            return 3;
        }
        return ["size", "count", "qty", "rate"].includes(this.state.activeField) ? 4 : 2;
    }

    /** Phone layout: where the list sits (under the customer box or under the item line) and whether one is open. */
    get phoneClass() {
        const list = ["customer", "items", "locations", "configure"].includes(this.state.panel);
        return {
            o_qq_list_open: list,
            o_qq_list_at_customer: this.state.panel === "customer",
        };
    }

    /** On a phone, the box being typed in goes to the top so its list shows below it, above the keyboard. */
    onFocusIn(ev) {
        if (window.innerWidth >= 768 || !ev.target.matches("input, select, textarea")) {
            return;
        }
        if (ev.target.closest(".o_qq_prompt, .o_qq_panel")) {
            return;
        }
        clearTimeout(this.timers.scroll);
        this.timers.scroll = setTimeout(() => ev.target.scrollIntoView({block: "start", behavior: "smooth"}), 150);
    }

    get contextKeyboardHint() {
        if (this.state.panel === "configure") {
            return _t("↑ ↓ attribute · ← → value · Enter choose · Esc back");
        }
        if (["customer", "items", "locations"].includes(this.state.panel)) {
            return _t("↑ ↓ move · Enter choose");
        }
        return _t("Enter next · Esc back");
    }

    get locationPanelTitle() {
        return this.state.edit.product ? _t("Locations of %s", this.state.edit.product.name) : _t("Locations");
    }
}

registry.category("actions").add("metal_quick_quote", QuickQuote);
