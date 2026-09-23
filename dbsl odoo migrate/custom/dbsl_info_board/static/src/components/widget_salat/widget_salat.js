/** @odoo-module **/
import { Component, useState, onWillStart, onWillDestroy, useRef, onMounted } from "@odoo/owl";

export class WidgetSalat extends Component {
    static template = "dbsl_info_board.WidgetSalat";
    static props = {
        salatTimes: { type: [Object, Boolean], optional: true },
    };

    setup() {
        this.state = useState({
            countdown: "00:00:00",
        });
        this.salatContainer = useRef("salatContainer");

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
        const slider = this.salatContainer.el;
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

    get upcomingPrayer() {
        const t = this.props.salatTimes;
        if (!t) return null;

        // Use backend determined upcoming, but we might want to recalc locally for reliability
        // Backend returns 'upcoming' key
        return t.upcoming;
    }

    isUpcoming(key) {
        return key === this.upcomingPrayer;
    }

    updateCountdown() {
        const t = this.props.salatTimes;
        if (!t || !t.upcoming) return;

        const prayerKey = t.upcoming;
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
