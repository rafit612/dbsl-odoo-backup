import { Component, onMounted, onWillStart, onWillUnmount, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";

export class QuickInvoice extends Component {
    static template = "dotbd_metal_trade.QuickInvoice";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.dialog = useService("dialog");
        this.customerRef = useRef("customer");
        this.amountRef = useRef("amount");
        this.allocationRef = useRef("allocation");
        this.state = useState({
            boot: null,
            loading: true,
            customer: null,
            customerTerm: "",
            customers: [],
            pending: [], // orders delivered and not invoiced yet, shown before a customer is chosen
            highlighted: 0,
            searching: false,
            overview: null,
            overviewLoading: false,
            basis: "delivered",
            creatingInvoice: false,
            invoiceResult: null,
            payment: {
                amount: "",
                journalId: false,
                date: "",
                memo: "",
                // cheque / mobile wallet details, asked when the chosen journal is one
                mt_cheque_number: "",
                mt_cheque_date: "",
                mt_cheque_bank: "",
                mt_wallet_mobile: "",
                mt_wallet_sender: "",
                mt_wallet_txn: "",
            },
            allocation: null,
            chargePrompt: null, // labour / transport asked before invoicing an order that has none
            proposing: false,
            paying: false,
            paymentResult: null,
        });
        this.timers = {};
        this.customerSerial = 0;
        this.overviewSerial = 0;
        this.alive = true;

        onWillStart(async () => {
            try {
                const boot = await this.rpc("bootstrap");
                this.state.boot = boot;
                this.state.payment.date = boot.today;
                this.state.payment.journalId = boot.journals[0]?.id || false;
                await Promise.all([this.searchCustomers(), this.loadPending()]);
            } catch (error) {
                this.showError(error, _t("Unable to open Quick Invoice."));
            } finally {
                this.state.loading = false;
            }
        });
        onMounted(() => this.focusCustomer());
        onWillUnmount(() => {
            this.alive = false;
            Object.values(this.timers).forEach(clearTimeout);
        });
    }

    rpc(method, args = []) {
        return this.orm.call("metal.quick.invoice", method, args);
    }

    showError(error, fallback) {
        const message = error.data?.message || error.message || fallback;
        this.notification.add(message, { type: "danger" });
        return message;
    }

    focusCustomer() {
        clearTimeout(this.timers.focus);
        this.timers.focus = setTimeout(() => {
            this.customerRef.el?.focus();
            this.customerRef.el?.select?.();
        });
    }

    focusAmount() {
        clearTimeout(this.timers.focus);
        this.timers.focus = setTimeout(() => {
            this.amountRef.el?.focus();
            this.amountRef.el?.select?.();
        });
    }

    debounce(key, callback) {
        clearTimeout(this.timers[key]);
        this.timers[key] = setTimeout(callback, 200);
    }

    async searchCustomers() {
        const serial = ++this.customerSerial;
        this.state.searching = true;
        try {
            const customers = await this.rpc("search_customers", [this.state.customerTerm]);
            if (this.alive && serial === this.customerSerial) {
                this.state.customers = customers;
                this.state.highlighted = 0;
            }
        } catch (error) {
            if (this.alive && serial === this.customerSerial) {
                this.showError(error, _t("Unable to search customers."));
            }
        } finally {
            if (this.alive && serial === this.customerSerial) {
                this.state.searching = false;
            }
        }
    }

    async loadPending() {
        try {
            const pending = await this.rpc("pending_orders", [30]);
            if (this.alive) {
                this.state.pending = pending;
            }
        } catch (error) {
            if (this.alive) {
                this.showError(error, _t("Unable to load the orders waiting for an invoice."));
            }
        }
    }

    /** On a phone, the box being typed in goes to the top so the customer list shows below it, above the keyboard. */
    onFocusIn(ev) {
        if (window.innerWidth >= 768 || !ev.target.matches("#qi_customer")) {
            return;
        }
        clearTimeout(this.timers.scroll);
        this.timers.scroll = setTimeout(() => ev.target.scrollIntoView({block: "start", behavior: "smooth"}), 150);
    }

    onCustomerInput(ev) {
        this.state.customerTerm = ev.target.value;
        this.state.customers = [];
        ++this.customerSerial;
        this.debounce("customers", () => this.searchCustomers());
    }

    onCustomerFocus() {
        this.state.highlighted = 0;
        if (!this.state.customers.length) {
            this.searchCustomers();
        }
    }

    async chooseCustomer(customer) {
        ++this.customerSerial;
        clearTimeout(this.timers.customers);
        this.state.customer = customer;
        this.state.customerTerm = customer.name;
        this.state.customers = [];
        this.state.invoiceResult = null;
        this.state.paymentResult = null;
        this.state.allocation = null;
        await this.loadOverview();
        this.focusAmount();
    }

    changeCustomer() {
        ++this.overviewSerial;
        this.state.customer = null;
        this.state.customerTerm = "";
        this.state.customers = [];
        this.state.overview = null;
        this.state.invoiceResult = null;
        this.state.paymentResult = null;
        this.state.allocation = null;
        this.resetPayment();
        this.searchCustomers();
        this.loadPending();
        this.focusCustomer();
    }

    async loadOverview() {
        if (!this.state.customer) {
            return;
        }
        const partnerId = this.state.customer.id;
        const serial = ++this.overviewSerial;
        this.state.overviewLoading = true;
        try {
            const overview = await this.rpc("customer_overview", [partnerId]);
            if (this.alive && serial === this.overviewSerial && this.state.customer?.id === partnerId) {
                this.state.overview = overview;
                this.state.customer = { ...this.state.customer, ...overview.partner };
            }
        } catch (error) {
            if (this.alive && serial === this.overviewSerial) {
                this.showError(error, _t("Unable to load the customer account."));
            }
        } finally {
            if (this.alive && serial === this.overviewSerial) {
                this.state.overviewLoading = false;
            }
        }
    }

    setBasis(basis) {
        this.state.basis = basis;
    }

    orderAmount(order) {
        return this.state.basis === "delivered" ? order.delivered_text : order.ordered_text;
    }

    /** Nothing to invoice on the chosen basis: no button, a plain note. */
    canInvoice(order) {
        return (this.state.basis === "delivered" ? order.delivered_amount : order.ordered_amount) > 0;
    }

    async createInvoice(order, charges = null, priceChecked = false) {
        if (this.state.creatingInvoice) {
            return;
        }
        const belowCost = (order.prices || []).filter((p) => p.below_cost);
        if (charges === null && !priceChecked && belowCost.length) {
            // sold under cost: the seller confirms before the invoice is made
            this.dialog.add(ConfirmationDialog, {
                title: _t("Below cost"),
                body: _t("%(order)s has prices below cost: %(lines)s. Invoice anyway?", {
                    order: order.name,
                    lines: belowCost.map((p) => `${p.product} at ${p.price_text}`).join(", "),
                }),
                confirmLabel: _t("Invoice anyway"),
                cancelLabel: _t("Cancel"),
                confirm: () => this.createInvoice(order, null, true),
                cancel: () => {},
            });
            return;
        }
        if (charges === null && !order.has_charges && this.state.boot.can_charge) {
            // no labour / transport on the order yet: ask before the invoice is made
            this.state.chargePrompt = {
                order,
                rows: [
                    { kind: "labour", name: _t("Labour Charge"), amount: "" },
                    { kind: "transport", name: _t("Transport Charge"), amount: "" },
                ],
            };
            return;
        }
        this.state.creatingInvoice = order.id;
        try {
            const result = await this.rpc("create_invoice", [order.id, this.state.basis, charges || []]);
            this.state.invoiceResult = result;
            this.notification.add(_t("Invoice %s posted for %s", result.name, result.amount_text), { type: "success" });
            await this.loadOverview();
            if (result.advance_available > 0) {
                this.askUseAdvance(result);
            } else if (result.in_payment_text) {
                this.notification.add(_t("%s of this customer is in payment: it can be used once accounting recognises it.",
                    result.in_payment_text), { type: "info" });
            }
        } catch (error) {
            this.showError(error, _t("Unable to create the invoice."));
        } finally {
            this.state.creatingInvoice = false;
        }
    }

    invoiceFromPrompt(withCharges) {
        const prompt = this.state.chargePrompt;
        const charges = withCharges ? prompt.rows
            .map((c) => ({ kind: c.kind, name: (c.name || "").trim(), amount: this.number(c.amount) || 0 }))
            .filter((c) => c.amount > 0) : [];
        this.state.chargePrompt = null;
        return this.createInvoice(prompt.order, charges);
    }

    /** The customer paid in advance: use it on the invoice just made? */
    askUseAdvance(invoice) {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Use the advance?"),
            body: _t("This customer has an advance of %(amount)s. Use it to pay %(invoice)s?",
                { amount: invoice.advance_text, invoice: invoice.name }),
            confirmLabel: _t("Yes, use it"),
            cancelLabel: _t("Not now"),
            confirm: async () => {
                try {
                    const done = await this.rpc("apply_advance", [invoice.id]);
                    this.notification.add(_t("%s of the advance used on %s; still due on it: %s.",
                        done.used_text, invoice.name, done.residual_text), { type: "success" });
                    await this.loadOverview();
                } catch (error) {
                    this.showError(error, _t("Unable to use the advance."));
                }
            },
            cancel: () => {},
        });
    }

    async recognisePayment(payment) {
        try {
            await this.rpc("recognise_payment", [payment.id]);
            this.notification.add(_t("%s recognised: it now counts.", payment.name), { type: "success" });
            await this.loadOverview();
        } catch (error) {
            this.showError(error, _t("Unable to recognise the payment."));
        }
    }

    onPaymentField(field, ev) {
        this.state.payment[field] = ev.target.value;
    }

    get paymentKind() {
        return this.state.boot?.journals.find((j) => j.id === this.state.payment.journalId)?.kind || "cash";
    }

    /** What the chosen kind of payment asks for; sent with the payment and shown on the invoice. */
    get paymentDetails() {
        const p = this.state.payment;
        const fields = this.paymentKind === "cheque" ? ["mt_cheque_number", "mt_cheque_date", "mt_cheque_bank"]
            : this.paymentKind === "wallet" ? ["mt_wallet_mobile", "mt_wallet_sender", "mt_wallet_txn"] : [];
        return Object.fromEntries(fields.filter((f) => p[f]).map((f) => [f, p[f]]));
    }

    onJournalChange(ev) {
        this.state.payment.journalId = Number(ev.target.value) || false;
    }

    async takePayment() {
        const amount = this.number(this.state.payment.amount);
        if (!this.state.customer || this.state.proposing || this.state.paying) {
            return;
        }
        if (!Number.isFinite(amount) || amount <= 0) {
            this.notification.add(_t("Type the amount the customer pays."), { type: "warning" });
            this.focusAmount();
            return;
        }
        if (!this.state.payment.journalId) {
            this.notification.add(_t("Choose where the payment was received."), { type: "warning" });
            return;
        }
        this.state.proposing = true;
        try {
            const proposal = await this.rpc("propose_allocation", [this.state.customer.id, amount]);
            this.state.allocation = {
                amount,
                rows: proposal.rows.map((row) => ({ ...row, amountInput: this.inputNumber(row.amount) })),
            };
            setTimeout(() => this.allocationRef.el?.querySelector("input")?.focus());
        } catch (error) {
            this.showError(error, _t("Unable to prepare the payment."));
        } finally {
            this.state.proposing = false;
        }
    }

    onAllocationInput(row, ev) {
        row.amountInput = ev.target.value;
    }

    closeAllocation() {
        if (!this.state.paying) {
            this.state.allocation = null;
            this.focusAmount();
        }
    }

    async oldestFirst() {
        if (!this.state.allocation || this.state.proposing) {
            return;
        }
        this.state.proposing = true;
        try {
            const proposal = await this.rpc("propose_allocation", [
                this.state.customer.id,
                this.state.allocation.amount,
            ]);
            this.state.allocation.rows = proposal.rows.map((row) => ({
                ...row,
                amountInput: this.inputNumber(row.amount),
            }));
        } catch (error) {
            this.showError(error, _t("Unable to reset the allocation."));
        } finally {
            this.state.proposing = false;
        }
    }

    async confirmPayment() {
        if (!this.state.allocation || this.allocationOver || this.state.paying) {
            return;
        }
        const note = (this.state.allocation.discountNote || "").trim();
        const allocations = this.state.allocation.rows
            .map((row) => ({
                invoice_id: row.invoice_id, amount: this.number(row.amountInput) || 0,
                discount: this.number(row.discountInput) || 0, discount_note: note,
            }))
            .filter((row) => row.amount > 0 || row.discount > 0);
        this.state.paying = true;
        try {
            const result = await this.rpc("register_payment", [
                this.state.customer.id,
                this.state.allocation.amount,
                this.state.payment.journalId,
                allocations,
                this.state.payment.date,
                this.state.payment.memo,
                this.paymentDetails,
            ]);
            this.state.paymentResult = result;
            this.state.allocation = null;
            this.notification.add(_t("Payment of %s taken.", result.paid_text), { type: "success" });
            await this.loadOverview();
        } catch (error) {
            this.showError(error, _t("Unable to register the payment."));
        } finally {
            this.state.paying = false;
        }
    }

    resetPayment() {
        this.state.payment.amount = "";
        this.state.payment.memo = "";
        for (const field of ["mt_cheque_number", "mt_cheque_date", "mt_cheque_bank", "mt_wallet_mobile", "mt_wallet_sender", "mt_wallet_txn"]) {
            this.state.payment[field] = "";
        }
        if (this.state.boot) {
            this.state.payment.date = this.state.boot.today;
            this.state.payment.journalId = this.state.boot.journals[0]?.id || false;
        }
    }

    newPayment() {
        this.state.paymentResult = null;
        this.resetPayment();
        this.focusAmount();
    }

    async documentAction(kind, ids) {
        try {
            const action = await this.rpc("document_action", [kind, ids]);
            await this.action.doAction(action);
        } catch (error) {
            this.showError(error, _t("Unable to open the document."));
        }
    }

    onRootKeydown(ev) {
        if (this.state.chargePrompt) {
            if (ev.key === "Escape") {
                ev.preventDefault();
                this.state.chargePrompt = null;
            }
            return;
        }
        if (this.state.allocation) {
            if (ev.key === "Escape") {
                ev.preventDefault();
                this.closeAllocation();
            } else if (ev.key === "Enter" && !ev.ctrlKey && !ev.metaKey) {
                ev.preventDefault();
                this.confirmPayment();
            }
            return;
        }
        if (ev.ctrlKey && ev.key === "Enter") {
            ev.preventDefault();
            this.takePayment();
            return;
        }
        if (ev.key === "Escape" && this.state.customer) {
            ev.preventDefault();
            this.changeCustomer();
            return;
        }
        if (this.state.customer || !this.state.customers.length || !["ArrowUp", "ArrowDown", "Enter"].includes(ev.key)) {
            return;
        }
        ev.preventDefault();
        if (ev.key === "ArrowUp") {
            this.state.highlighted = (this.state.highlighted - 1 + this.state.customers.length) % this.state.customers.length;
        } else if (ev.key === "ArrowDown") {
            this.state.highlighted = (this.state.highlighted + 1) % this.state.customers.length;
        } else {
            const customer = this.state.customers[this.state.highlighted];
            if (customer) {
                this.chooseCustomer(customer);
            }
        }
    }

    number(value) {
        return Number(String(value ?? "").replace(/,/g, ""));
    }

    inputNumber(value) {
        return value === null || value === undefined ? "" : String(value);
    }

    formatMoney(value) {
        const currency = this.state.boot?.currency;
        const amount = Number(value || 0).toLocaleString(undefined, {
            minimumFractionDigits: currency?.digits ?? 2,
            maximumFractionDigits: currency?.digits ?? 2,
        });
        if (!currency) {
            return amount;
        }
        return currency.position === "before" ? `${currency.symbol} ${amount}` : `${amount} ${currency.symbol}`;
    }

    get allocationShared() {
        return (this.state.allocation?.rows || []).reduce((total, row) => {
            const amount = this.number(row.amountInput);
            return total + (Number.isFinite(amount) && amount > 0 ? amount : 0);
        }, 0);
    }

    get allocationDiscount() {
        return (this.state.allocation?.rows || []).reduce((total, row) => {
            const discount = this.number(row.discountInput);
            return total + (Number.isFinite(discount) && discount > 0 ? discount : 0);
        }, 0);
    }

    get allocationAdvance() {
        return (this.state.allocation?.amount || 0) - this.allocationShared;
    }

    get allocationOver() {
        const precision = 10 ** (this.state.boot?.currency?.digits ?? 2);
        return Math.round(this.allocationShared * precision) > Math.round((this.state.allocation?.amount || 0) * precision);
    }

    allocationAria(row) {
        return _t("Pay on %s", row.name);
    }
}

registry.category("actions").add("metal_quick_invoice", QuickInvoice);
