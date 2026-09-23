/** @odoo-module **/
import { Component, proxy, onWillStart, onWillDestroy, onMounted, signal } from "@odoo/owl";

export class WidgetSalat extends Component {
    static template = "dbsl_info_board.WidgetSalat";
    static props = {
        salatTimes: { type: [Object, Boolean], optional: true },
    };

    setup() {
        this.state = proxy({
            countdown: "00:00:00",
        });
        this.salatContainer = signal.ref();

        this.updateCountdown = this.updateCountdown.bind(this);
        let intervalId;

        onWillStart(() => {
            this.updateCountdown();
            intervalId = setInterval(this.updateCountdown, 1000);
        });

        onWillDestroy(() => {
            clearInterval(intervalId);
        });

        onMounted(() => {
            this.attachDragEvents();
        });
    }

    attachDragEvents() {
        const slider = this.salatContainer();
        if (!slider) return;

        let isDown = false;
        let startX;
        let scrollLeft;

        slider.addEventListener('mousedown', (e) => {
            isDown = true;
            slider.classList.add('active');
            startX = e.pageX - slider.offsetLeft;
            scrollLeft = slider.scrollLeft;
        });

        slider.addEventListener('mouseleave', () => {
            isDown = false;
            slider.classList.remove('active');
        });

        slider.addEventListener('mouseup', () => {
            isDown = false;
            slider.classList.remove('active');
        });

        slider.addEventListener('mousemove', (e) => {
            if (!isDown) return;
            e.preventDefault();
            const x = e.pageX - slider.offsetLeft;
            const walk = (x - startX) * 2; // Scroll-fast
            slider.scrollLeft = scrollLeft - walk;
        });
    }

    get prayers() {
        const t = this.props.salatTimes;
        if (!t) return [];
        return [
            { key: 'fajr', name: 'Fajr', time: t.fajr_str, val: t.fajr },
            { key: 'sunrise', name: 'Sunrise', time: t.sunrise_str, val: t.sunrise },
            { key: 'dhuhr', name: 'Dhuhr', time: t.dhuhr_str, val: t.dhuhr },
            { key: 'asr', name: 'Asr', time: t.asr_str, val: t.asr },
            { key: 'maghrib', name: 'Maghrib', time: t.maghrib_str, val: t.maghrib },
            { key: 'isha', name: 'Isha', time: t.isha_str, val: t.isha },
        ];
    }

    /** The hero card is tinted by time of day, as in the concept. */
    get heroModifier() {
        return `is-${this.upcomingPrayer || "isha"}`;
    }

    get upcomingName() {
        return this.prayers.find((p) => p.key === this.upcomingPrayer)?.name || "";
    }

    get upcomingTime() {
        return this.prayers.find((p) => p.key === this.upcomingPrayer)?.time || "";
    }

    /** "1 hr & 33 min" rather than a bare 01:33:07. */
    get countdownHuman() {
        const [h, m] = this.state.countdown.split(":").map(Number);
        if (!h && !m) {
            return "less than a minute";
        }
        const parts = [];
        if (h) {
            parts.push(`${h} hr`);
        }
        if (m) {
            parts.push(`${m} min`);
        }
        return parts.join(" & ");
    }

    /**
     * How far we are between the previous prayer and the next one, 0-100.
     * The ring is a reading of the countdown, not decoration: it fills as
     * the waqt runs out.
     */
    get progressPct() {
        const t = this.props.salatTimes;
        const list = this.prayers;
        const upcoming = this.upcomingPrayer;
        if (!t || !upcoming || !list.length) {
            return 0;
        }
        const idx = list.findIndex((p) => p.key === upcoming);
        if (idx === -1) {
            return 0;
        }
        const nextVal = list[idx].val;
        // Before Fajr the previous prayer is yesterday's Isha, so wrap round
        // and shift it a day back.
        const prev = idx === 0 ? list[list.length - 1] : list[idx - 1];
        const prevVal = idx === 0 ? prev.val - 24 : prev.val;

        let nowVal = this.nowValue;
        if (nowVal > nextVal) {
            nowVal -= 24;   // past midnight, still waiting for Fajr
        }
        const span = nextVal - prevVal;
        if (span <= 0) {
            return 0;
        }
        const pct = ((nowVal - prevVal) / span) * 100;
        return Math.min(100, Math.max(0, Math.round(pct)));
    }

    get todayLabel() {
        return new Date().toLocaleDateString(undefined, {
            weekday: "long", day: "numeric", month: "short", year: "numeric",
        });
    }

    /** Now, as a decimal hour, the way the prayer times are given. */
    get nowValue() {
        const now = new Date();
        return now.getHours() + now.getMinutes() / 60 + now.getSeconds() / 3600;
    }

    get upcomingPrayer() {
        const t = this.props.salatTimes;
        if (!t) return null;
        // The server only knows which waqt was next when the page was built.
        // Leave the dashboard open past one and that answer goes stale, so work
        // it out again on every tick; after Isha the next one is tomorrow Fajr.
        const list = this.prayers.filter((p) => typeof p.val === "number");
        if (!list.length) return t.upcoming || null;
        return (list.find((p) => p.val > this.nowValue) || list[0]).key;
    }

    isUpcoming(key) {
        return key === this.upcomingPrayer;
    }

    updateCountdown() {
        const t = this.props.salatTimes;
        const prayerKey = this.upcomingPrayer;
        if (!t || !prayerKey) return;

        const prayerVal = t[prayerKey]; // float time like 14.75

        const now = new Date();
        const target = new Date();

        let hours = Math.floor(prayerVal);
        let minutes = Math.round((prayerVal - hours) * 60);
        if (minutes === 60) {
            minutes = 0;
            hours += 1;
        }

        target.setHours(hours, minutes, 0, 0);

        // If target is in past (e.g. next prayer is tomorrow Fajr), add 1 day
        if (target < now) {
            target.setDate(target.getDate() + 1);
        }

        const diff = target - now;

        if (diff <= 0) {
            this.state.countdown = "00:00:00";
            return;
        }

        const h = Math.floor((diff % (1000 * 60 * 60 * 24)) / (1000 * 60 * 60));
        const m = Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60));
        const s = Math.floor((diff % (1000 * 60)) / 1000);

        this.state.countdown = `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
    }
}
