/** @odoo-module **/
import { Component, proxy } from "@odoo/owl";
import { user } from "@web/core/user";

/** Month calendar in the frosted-glass concept: big date card + month grid. */
export class WidgetCalendar extends Component {
    static template = "dbsl_info_board.WidgetCalendar";
    static props = {
        calendars: { type: Object, optional: true },
        settings: { type: Object, optional: true },
        // { "2026-10-19": { kind: "holiday"|"mandatory", name: "..." } }
        marks: { type: Object, optional: true },
    };

    setup() {
        const today = new Date();
        this.state = proxy({
            // The grid can be paged; the big card always shows today.
            year: today.getFullYear(),
            month: today.getMonth(),
            // Day under the cursor; the big card previews it, and falls
            // back to today when the pointer leaves the grid.
            hovered: null,
        });
    }

    get locale() {
        return user.context.lang ? user.context.lang.replace("_", "-") : "en-US";
    }

    get today() {
        return new Date();
    }

    /** The day the big card is showing: hovered day, else today. */
    get focusDay() {
        const h = this.state.hovered;
        if (h) {
            return { date: new Date(h.year, h.month, h.day), markName: h.markName, isToday: h.isToday };
        }
        const t = this.today;
        const iso = `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, "0")}-`
            + `${String(t.getDate()).padStart(2, "0")}`;
        return { date: t, markName: (this.props.marks || {})[iso]?.name || "", isToday: true };
    }

    get focusDayNumber() {
        return this.focusDay.date.getDate();
    }

    get focusMonthName() {
        return this.focusDay.date.toLocaleDateString(this.locale, { month: "long" });
    }

    get focusYear() {
        return this.focusDay.date.getFullYear();
    }

    get focusWeekday() {
        return this.focusDay.date.toLocaleDateString(this.locale, { weekday: "long" });
    }

    get focusMarkName() {
        return this.focusDay.markName;
    }

    get isPreviewing() {
        return !!this.state.hovered;
    }

    onHoverDay(day, week) {
        // The grid spills into the neighbouring months, so carry the real
        // month of the cell rather than the one on screen.
        const [y, m, d] = day.key.split("-").map(Number);
        this.state.hovered = {
            year: y, month: m - 1, day: d,
            markName: day.markName, isToday: day.isToday,
        };
    }

    onLeaveGrid() {
        this.state.hovered = null;
    }

    get monthName() {
        return new Date(this.state.year, this.state.month, 1)
            .toLocaleDateString(this.locale, { month: "long" });
    }

    get todayDay() {
        return this.today.getDate();
    }

    get todayMonthName() {
        return this.today.toLocaleDateString(this.locale, { month: "long" });
    }

    get todayYear() {
        return this.today.getFullYear();
    }

    get todayWeekday() {
        return this.today.toLocaleDateString(this.locale, { weekday: "long" });
    }

    get hijriDate() {
        return this.props.calendars?.hijri?.formatted || "";
    }

    get showHijri() {
        return this.props.settings?.show_hijri_calendar && this.props.calendars?.hijri;
    }

    get weekdayLetters() {
        // Sunday-first, matching the concept.
        return ["S", "M", "T", "W", "T", "F", "S"];
    }

    /**
     * Six rows of seven days, padded with the tail of the previous month
     * and the head of the next one so the grid is always rectangular.
     */
    get weeks() {
        const { year, month } = this.state;
        const first = new Date(year, month, 1);
        const start = new Date(year, month, 1 - first.getDay());
        const today = this.today;
        const isSameDay = (a, b) =>
            a.getFullYear() === b.getFullYear() &&
            a.getMonth() === b.getMonth() &&
            a.getDate() === b.getDate();

        const weeks = [];
        const cursor = new Date(start);
        for (let w = 0; w < 6; w++) {
            const days = [];
            for (let d = 0; d < 7; d++) {
                // Local ISO date: toISOString() would shift the day for
                // anyone east of UTC, which is exactly where this is used.
                const iso = `${cursor.getFullYear()}-`
                    + `${String(cursor.getMonth() + 1).padStart(2, "0")}-`
                    + `${String(cursor.getDate()).padStart(2, "0")}`;
                const mark = (this.props.marks || {})[iso];
                days.push({
                    key: iso,
                    day: cursor.getDate(),
                    inMonth: cursor.getMonth() === month,
                    isToday: isSameDay(cursor, today),
                    markKind: mark?.kind || false,
                    markName: mark?.name || "",
                });
                cursor.setDate(cursor.getDate() + 1);
            }
            weeks.push({ key: days[0].key, days });
        }
        return weeks;
    }

    /** Marked days of the month on screen, for the legend underneath. */
    get monthMarks() {
        const seen = new Map();
        for (const week of this.weeks) {
            for (const day of week.days) {
                if (day.inMonth && day.markKind && !seen.has(day.markName)) {
                    seen.set(day.markName, { ...day });
                }
            }
        }
        return [...seen.values()];
    }

    shiftMonth(delta) {
        const d = new Date(this.state.year, this.state.month + delta, 1);
        this.state.year = d.getFullYear();
        this.state.month = d.getMonth();
    }

    goToday() {
        const today = this.today;
        this.state.year = today.getFullYear();
        this.state.month = today.getMonth();
    }
}
