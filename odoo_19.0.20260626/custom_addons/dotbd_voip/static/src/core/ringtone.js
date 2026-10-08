import { browser } from "@web/core/browser/browser";

/**
 * Call tones synthesised with WebAudio, so no sound files ship with the
 * module. Patterns follow the common ITU cadences:
 * - ringback (caller hears): 425 Hz, 1 s on / 4 s off
 * - ringing (incoming call): 440 + 480 Hz, 2 s on / 4 s off
 */
const PATTERNS = {
    ringback: { frequencies: [425], on: 1000, off: 4000, gain: 0.08 },
    ringing: { frequencies: [440, 480], on: 2000, off: 4000, gain: 0.12 },
};

export class Ringtone {
    constructor(devices = null) {
        this.devices = devices;
        this.context = null;
        this.current = null;
        this.timer = null;
        this.nodes = [];
    }

    _context() {
        if (!this.context) {
            const AudioContext = browser.AudioContext || browser.webkitAudioContext;
            if (!AudioContext) {
                return null;
            }
            this.context = new AudioContext();
            const sink = this.devices?.choice.ringtone;
            if (sink && this.context.setSinkId) {
                this.context.setSinkId(sink).catch(() => {});
            }
        }
        if (this.context.state === "suspended") {
            this.context.resume().catch(() => {});
        }
        return this.context;
    }

    play(name) {
        if (this.current === name) {
            return;
        }
        this.stop();
        const pattern = PATTERNS[name];
        const context = this._context();
        if (!pattern || !context) {
            return;
        }
        this.current = name;
        const burst = () => {
            this._stopNodes();
            const gain = context.createGain();
            gain.gain.value = pattern.gain;
            gain.connect(context.destination);
            this.nodes.push(gain);
            for (const frequency of pattern.frequencies) {
                const oscillator = context.createOscillator();
                oscillator.frequency.value = frequency;
                oscillator.connect(gain);
                oscillator.start();
                oscillator.stop(context.currentTime + pattern.on / 1000);
                this.nodes.push(oscillator);
            }
            this.timer = browser.setTimeout(burst, pattern.on + pattern.off);
        };
        burst();
    }

    _stopNodes() {
        for (const node of this.nodes) {
            try {
                node.stop?.();
                node.disconnect();
            } catch {
                // Already stopped.
            }
        }
        this.nodes = [];
    }

    stop() {
        browser.clearTimeout(this.timer);
        this.timer = null;
        this._stopNodes();
        this.current = null;
    }
}
