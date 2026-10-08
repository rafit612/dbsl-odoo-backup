import { Component, useRef, useState } from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

const SPEEDS = [0.75, 1, 1.25, 1.5, 2];

/** Player for a call recording (a many2one to ir.attachment). */
export class DotbdVoipAudioField extends Component {
    static template = "dotbd_voip.AudioField";
    static props = { ...standardFieldProps };

    setup() {
        this.audio = useRef("audio");
        this.state = useState({ speed: 1 });
        this.speeds = SPEEDS;
        this.labels = { back: _t("Back 5 seconds"), forward: _t("Forward 5 seconds") };
    }

    get attachmentId() {
        const value = this.props.record.data[this.props.name];
        return value?.id || (Array.isArray(value) ? value[0] : false);
    }

    get src() {
        return `/web/content/${this.attachmentId}`;
    }

    get downloadUrl() {
        return `/web/content/${this.attachmentId}?download=true`;
    }

    setSpeed(speed) {
        this.state.speed = Number(speed);
        if (this.audio.el) {
            this.audio.el.playbackRate = this.state.speed;
        }
    }

    skip(seconds) {
        const el = this.audio.el;
        if (el) {
            el.currentTime = Math.max(0, el.currentTime + seconds);
        }
    }

    /** Same keys as Odoo 20's call debrief: K play/pause, J back, L forward. */
    onKeydown(ev) {
        const el = this.audio.el;
        if (!el) {
            return;
        }
        const key = ev.key.toLowerCase();
        if (key === "k") {
            el.paused ? el.play() : el.pause();
        } else if (key === "j") {
            this.skip(-5);
        } else if (key === "l") {
            this.skip(5);
        } else {
            return;
        }
        ev.preventDefault();
    }
}

registry.category("fields").add("dotbd_voip_audio", {
    component: DotbdVoipAudioField,
    displayName: _t("Call recording player"),
    supportedTypes: ["many2one"],
});
