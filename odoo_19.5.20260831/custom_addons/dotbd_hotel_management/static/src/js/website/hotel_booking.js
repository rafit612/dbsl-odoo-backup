import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";

const WEEKDAY_LABELS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTH_LABELS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
];

function toIso(dateObj) {
    const y = dateObj.getFullYear();
    const m = String(dateObj.getMonth() + 1).padStart(2, "0");
    const d = String(dateObj.getDate()).padStart(2, "0");
    return `${y}-${m}-${d}`;
}

/**
 * Small conveniences on the booking pages, plus a colour-coded availability
 * calendar in place of the bare native date picker.
 *
 * Deliberately light on validation: availability, pricing and the final
 * decision are all made server side, because a guest with a stale page or a
 * poked-about form must not be able to talk the site into a price or a room
 * that is not real. The calendar is a convenience for picking a date faster
 * and seeing at a glance what is bookable — the actual search still goes
 * through the normal server-validated form submit.
 */
export class HotelSearchForm extends Interaction {
    static selector = ".o_hotel_search";

    dynamicContent = {
        "input[name='date_from']": { "t-on-change": this.onArrivalChange },
        "input[name='date_to']": { "t-on-change": this.onDepartureChange },
    };

    setup() {
        this.arrivalEl = this.el.querySelector("input[name='date_from']");
        this.departureEl = this.el.querySelector("input[name='date_to']");
        this.propertyEl = this.el.querySelector("input[name='property_id']");
        this.roomTypeEl = this.el.querySelector(".o_hotel_calendar_room_type_id");

        this.popupEl = null;
        this.activeEl = null;
        this.calendarMonth = null;
        this.focusFirstCellOnRender = false;
        this.monthCache = new Map();
        this.currency = "";

        this.onDocumentClick = this.onDocumentClick.bind(this);
        this.onDocumentKeydown = this.onDocumentKeydown.bind(this);
        this.onWindowReflow = () => this.positionPopup();
    }

    start() {
        this.syncMinimums();
        for (const el of [this.arrivalEl, this.departureEl]) {
            if (!el) {
                continue;
            }
            // Progressive enhancement: without JS this stays a plain native
            // date input. With JS, it becomes read-only and driven entirely
            // by the calendar popup below, so there is one obviously correct
            // way to pick a date instead of the popup and the native OS
            // picker fighting each other. Read-only does not mean
            // unreachable: the field is still in the tab order, and Enter or
            // Space opens the popup exactly like a click does — a keyboard
            // user must never lose a control a mouse user has.
            el.type = "text";
            el.readOnly = true;
            el.placeholder = "Select date";
            el.classList.add("o_hotel_date_input_active");
            this.addListener(el, "click", () => this.openCalendar(el));
            this.addListener(el, "keydown", (ev) => {
                if (ev.key === "Enter" || ev.key === " ") {
                    ev.preventDefault();
                    this.focusFirstCellOnRender = true;
                    this.openCalendar(el);
                }
            });
        }
        this.addListener(document, "click", this.onDocumentClick);
        this.addListener(document, "keydown", this.onDocumentKeydown);
        this.addListener(window, "resize", this.onWindowReflow);
        this.addListener(window, "scroll", this.onWindowReflow, { capture: true });
    }

    /** A stay is at least one night, so departure must be after arrival. */
    syncMinimums() {
        if (!this.arrivalEl || !this.departureEl || !this.arrivalEl.value) {
            return;
        }
        const next = new Date(`${this.arrivalEl.value}T00:00:00`);
        next.setDate(next.getDate() + 1);
        const min = toIso(next);
        this.departureEl.min = min;
        if (this.departureEl.value && this.departureEl.value <= this.arrivalEl.value) {
            this.departureEl.value = min;
        }
    }

    onArrivalChange() {
        this.syncMinimums();
    }

    onDepartureChange() {
        this.syncMinimums();
    }

    // ------------------------------------------------------------------
    // Calendar popup
    // ------------------------------------------------------------------
    onDocumentClick(ev) {
        if (!this.popupEl) {
            return;
        }
        if (
            this.popupEl.contains(ev.target)
            || ev.target === this.arrivalEl
            || ev.target === this.departureEl
        ) {
            return;
        }
        this.closeCalendar();
    }

    onDocumentKeydown(ev) {
        if (ev.key === "Escape") {
            this.closeCalendar();
        }
    }

    openCalendar(inputEl) {
        this.activeEl = inputEl;
        const base = inputEl.value
            ? new Date(`${inputEl.value}T00:00:00`)
            : new Date();
        this.calendarMonth = new Date(base.getFullYear(), base.getMonth(), 1);
        this.renderCalendar();
    }

    closeCalendar() {
        if (this.popupEl) {
            this.popupEl.remove();
            this.popupEl = null;
        }
        this.activeEl = null;
    }

    changeMonth(delta) {
        this.calendarMonth = new Date(
            this.calendarMonth.getFullYear(),
            this.calendarMonth.getMonth() + delta,
            1,
        );
        this.renderCalendar();
    }

    async renderCalendar() {
        const monthKey = toIso(this.calendarMonth).slice(0, 7);
        if (!this.monthCache.has(monthKey)) {
            this.monthCache.set(monthKey, this.fetchMonth(monthKey));
        }
        this.buildSkeleton();
        this.positionPopup();
        const data = await this.monthCache.get(monthKey);
        // The popup may have been closed, or the user may have moved to
        // another month, while the request was in flight.
        if (!this.popupEl || toIso(this.calendarMonth).slice(0, 7) !== monthKey) {
            return;
        }
        this.fillGrid(data);
    }

    async fetchMonth(monthKey) {
        try {
            const data = await rpc("/hotel/availability/calendar", {
                property_id: this.propertyEl ? this.propertyEl.value : null,
                month: `${monthKey}-01`,
                room_type_id: this.roomTypeEl ? this.roomTypeEl.value : null,
            });
            this.currency = data.currency || this.currency;
            const byDate = {};
            for (const day of data.days || []) {
                byDate[day.date] = day;
            }
            return byDate;
        } catch {
            return {};
        }
    }

    buildSkeleton() {
        if (this.popupEl) {
            this.popupEl.remove();
        }
        const popup = document.createElement("div");
        popup.className = "o_hotel_calendar_popup card shadow-sm";
        // Plain HTML, not QWeb: a self-closing "<i .../>" does not close the
        // element here — the HTML parser nests everything that follows
        // inside it, which silently collapses the whole popup into one
        // icon-sized box (found the hard way; see AGENTS.md). Every element
        // below needs its own explicit closing tag.
        // Icons: this build of Odoo has no FontAwesome at all (0 "fa-"
        // usages anywhere in core, 965 files use "oi" instead) — "fa-*"
        // classes compile to nothing and silently render empty. The oi font
        // is a ligature font: the glyph IS the icon's name, written as
        // attr(data-icon), so misspelling the name is the same failure mode
        // all over again. "chevron_backward"/"chevron_forward" are Odoo's
        // own names for this pair, confirmed against core usage.
        popup.innerHTML = `
            <div class="o_hotel_calendar_header d-flex align-items-center justify-content-between p-2">
                <button type="button" class="btn btn-sm btn-link o_hotel_cal_prev" aria-label="Previous month">
                    <i class="oi" data-icon="chevron_backward"></i>
                </button>
                <div class="d-flex gap-1 o_hotel_cal_title">
                    <select class="form-select form-select-sm o_hotel_cal_month_select" aria-label="Month"></select>
                    <select class="form-select form-select-sm o_hotel_cal_year_select" aria-label="Year"></select>
                </div>
                <button type="button" class="btn btn-sm btn-link o_hotel_cal_next" aria-label="Next month">
                    <i class="oi" data-icon="chevron_forward"></i>
                </button>
            </div>
            <div class="o_hotel_cal_subtitle px-2 pb-1 small text-muted"></div>
            <div class="o_hotel_calendar_legend d-flex flex-wrap gap-2 px-2 pb-2 small text-muted">
                <span><i class="o_hotel_cal_swatch available"></i> Available</span>
                <span><i class="o_hotel_cal_swatch limited"></i> Limited</span>
                <span><i class="o_hotel_cal_swatch booked"></i> Booked</span>
                <span><i class="o_hotel_cal_swatch selected"></i> Selected</span>
            </div>
            <div class="o_hotel_calendar_grid px-2 pb-2"></div>
        `;

        // Direct month/year jump — a guest booking a stay months out should
        // not have to click "next month" a dozen times to get there.
        const monthSelect = popup.querySelector(".o_hotel_cal_month_select");
        MONTH_LABELS.forEach((label, i) => {
            const opt = document.createElement("option");
            opt.value = i;
            opt.textContent = label;
            monthSelect.appendChild(opt);
        });
        monthSelect.value = this.calendarMonth.getMonth();
        monthSelect.addEventListener("change", () => {
            this.calendarMonth = new Date(
                this.calendarMonth.getFullYear(), Number(monthSelect.value), 1,
            );
            this.renderCalendar();
        });

        const yearSelect = popup.querySelector(".o_hotel_cal_year_select");
        const currentYear = new Date().getFullYear();
        const shownYear = this.calendarMonth.getFullYear();
        // Always include a year or two back, not just forward — browsing
        // last month across a year boundary (December -> January) needs
        // the dropdown to have that earlier year in it, and whatever year
        // is currently on screen must always be one of the options even if
        // it is outside the usual window.
        const yearFrom = Math.min(currentYear - 2, shownYear);
        const yearTo = Math.max(currentYear + 3, shownYear);
        for (let y = yearFrom; y <= yearTo; y++) {
            const opt = document.createElement("option");
            opt.value = y;
            opt.textContent = String(y);
            yearSelect.appendChild(opt);
        }
        yearSelect.value = this.calendarMonth.getFullYear();
        yearSelect.addEventListener("change", () => {
            this.calendarMonth = new Date(
                Number(yearSelect.value), this.calendarMonth.getMonth(), 1,
            );
            this.renderCalendar();
        });

        // The popup stays open across two clicks (arrival, then departure)
        // with nothing else on screen changing, so it has to say out loud
        // which one a click will set next.
        popup.querySelector(".o_hotel_cal_subtitle").textContent =
            this.activeEl === this.departureEl
                ? "Pick your departure date"
                : "Pick your arrival date";
        popup.querySelector(".o_hotel_cal_prev")
            .addEventListener("click", () => this.changeMonth(-1));
        popup.querySelector(".o_hotel_cal_next")
            .addEventListener("click", () => this.changeMonth(1));

        const grid = popup.querySelector(".o_hotel_calendar_grid");
        const weekRow = document.createElement("div");
        weekRow.className = "o_hotel_cal_row o_hotel_cal_weekdays";
        for (const label of WEEKDAY_LABELS) {
            const cell = document.createElement("div");
            cell.className = "o_hotel_cal_cell o_hotel_cal_weekday text-muted small";
            cell.textContent = label;
            weekRow.appendChild(cell);
        }
        grid.appendChild(weekRow);

        this.insert(popup, document.body, "beforeend");
        this.popupEl = popup;
    }

    fillGrid(dayData) {
        const grid = this.popupEl.querySelector(".o_hotel_calendar_grid");
        const year = this.calendarMonth.getFullYear();
        const month = this.calendarMonth.getMonth();
        const firstWeekday = new Date(year, month, 1).getDay();
        const daysInMonth = new Date(year, month + 1, 0).getDate();
        const todayIso = toIso(new Date());
        const arrivalIso = this.arrivalEl && this.arrivalEl.value;
        const departureIso = this.departureEl && this.departureEl.value;

        let row = document.createElement("div");
        row.className = "o_hotel_cal_row";
        for (let i = 0; i < firstWeekday; i++) {
            row.appendChild(this.blankCell());
        }

        for (let day = 1; day <= daysInMonth; day++) {
            const dateObj = new Date(year, month, day);
            const iso = toIso(dateObj);
            row.appendChild(this.dayCell(iso, day, dayData[iso], todayIso, arrivalIso, departureIso));
            if ((firstWeekday + day) % 7 === 0 || day === daysInMonth) {
                grid.appendChild(row);
                if (day !== daysInMonth) {
                    row = document.createElement("div");
                    row.className = "o_hotel_cal_row";
                }
            }
        }
        const lastRowCells = grid.lastElementChild.children.length;
        for (let i = lastRowCells; i < 7; i++) {
            grid.lastElementChild.appendChild(this.blankCell());
        }

        if (this.focusFirstCellOnRender) {
            this.focusFirstCellOnRender = false;
            const firstCell = grid.querySelector('.o_hotel_cal_day[tabindex="0"]');
            firstCell?.focus();
        }
    }

    blankCell() {
        const cell = document.createElement("div");
        cell.className = "o_hotel_cal_cell";
        return cell;
    }

    dayCell(iso, dayNumber, info, todayIso, arrivalIso, departureIso) {
        const cell = document.createElement("div");
        cell.className = "o_hotel_cal_cell o_hotel_cal_day";

        const isPast = iso < todayIso;
        const isSelectedArrival = iso === arrivalIso;
        const isSelectedDeparture = iso === departureIso;
        const isInRange = arrivalIso && departureIso
            && iso > arrivalIso && iso < departureIso;
        const isAvailable = info && info.available > 0;
        // Three tiers, not just free/taken: a day with a couple of rooms
        // left reads very differently from one with the whole property
        // free, and a guest deciding between two dates wants to see that.
        const availabilityClass = !info || !info.total
            ? null
            : info.available <= 0
                ? "booked"
                : info.available >= info.total
                    ? "available"
                    : "limited";

        if (isPast) {
            cell.classList.add("past");
        } else if (isSelectedArrival || isSelectedDeparture) {
            cell.classList.add("selected");
        } else if (isInRange) {
            cell.classList.add("in-range");
        } else if (availabilityClass) {
            cell.classList.add(availabilityClass);
        }

        const numberEl = document.createElement("div");
        numberEl.className = "o_hotel_cal_daynum";
        numberEl.textContent = String(dayNumber);
        cell.appendChild(numberEl);

        const clickable = !isPast && (isAvailable || isSelectedArrival || isSelectedDeparture);
        if (clickable) {
            // A mouse click and a keyboard activation must reach the exact
            // same code path — a <div> is invisible to Tab and to a screen
            // reader without these three attributes, so without them this
            // control simply does not exist for that user.
            cell.tabIndex = 0;
            cell.setAttribute("role", "button");
            cell.setAttribute(
                "aria-label",
                `${iso}, ${availabilityClass === "limited" ? `${info.available} of ${info.total} rooms left` : "available"}`,
            );
            cell.addEventListener("click", () => this.selectDay(iso));
            cell.addEventListener("keydown", (ev) => {
                if (ev.key === "Enter" || ev.key === " ") {
                    ev.preventDefault();
                    this.selectDay(iso);
                }
            });
        } else if (!isPast && info && !isAvailable) {
            cell.setAttribute("title", "Not available");
            cell.setAttribute("aria-label", `${iso}, not available`);
        }
        return cell;
    }

    selectDay(iso) {
        const pickingArrival = this.activeEl === this.arrivalEl
            || !this.arrivalEl.value
            || (this.activeEl === this.departureEl && iso <= this.arrivalEl.value);

        if (pickingArrival) {
            this.arrivalEl.value = iso;
            this.arrivalEl.dispatchEvent(new Event("change", { bubbles: true }));
            this.departureEl.value = "";
            this.activeEl = this.departureEl;
            this.renderCalendar();
        } else {
            this.departureEl.value = iso;
            this.departureEl.dispatchEvent(new Event("change", { bubbles: true }));
            this.closeCalendar();
        }
    }

    positionPopup() {
        if (!this.popupEl || !this.activeEl) {
            return;
        }
        const rect = this.activeEl.getBoundingClientRect();
        const popupWidth = this.popupEl.offsetWidth || 280;
        let left = rect.left + window.scrollX;
        if (left + popupWidth > window.scrollX + document.documentElement.clientWidth) {
            left = Math.max(
                window.scrollX + 8,
                rect.right + window.scrollX - popupWidth,
            );
        }
        this.popupEl.style.position = "absolute";
        this.popupEl.style.top = `${rect.bottom + window.scrollY + 4}px`;
        this.popupEl.style.left = `${left}px`;
        this.popupEl.style.zIndex = 1060;
    }
}

registry
    .category("public.interactions")
    .add("dotbd_hotel_management.hotel_search_form", HotelSearchForm);
