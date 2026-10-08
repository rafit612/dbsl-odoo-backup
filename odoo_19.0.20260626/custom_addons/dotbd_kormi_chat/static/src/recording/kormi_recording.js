/** @odoo-module **/
/**
 * Meeting recording in Odoo web (kormiDotHRM Chat & Calls).
 *
 * People with the "Record meetings" right get a Record button in the call
 * bar. The browser records what the call looks and sounds like: every
 * participant's audio mixed together (their own microphone included) and the
 * call's video drawn onto a canvas — a shared screen large with cameras beside
 * it, or a grid of cameras and avatars. It uploads 10-second chunks while
 * recording; stopping (or leaving the call) finishes the file on the server.
 *
 * Everyone in the call — in Odoo web and in the app — sees a red REC badge
 * while a recording runs.
 *
 * One file for Odoo 18, 19 and 20: the call-bar registry and the RTC store
 * changed shape between them, so both are read defensively below.
 */
import * as owl from "@odoo/owl";
import * as callActions from "@mail/discuss/call/common/call_actions";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";

const API = "/kormi/api/v1/chat";
const CHUNK_MS = 10000;
const FPS = 15;
const W = 1280;
const H = 720;

// Owl 2 (Odoo 18/19) has reactive(); Odoo 20's Owl does not export it. A
// plain object is enough there: the call bar re-reads it on every render.
const makeReactive = owl.reactive || ((value) => value);

const state = makeReactive({
    canRecord: false,
    active: null, // {channelId, recordingId, by, mine}
    busy: false,
});

// ── Reading Odoo's call state, whichever version ───────────────────────────

function unwrap(result) {
    // Our routes answer {success, data}; rpc() hands back that object.
    if (result && typeof result === "object" && "success" in result) {
        if (!result.success) {
            throw new Error(result.message || result.error || "refused");
        }
        return result.data;
    }
    return result;
}

function ctxOf(arg) {
    const rtc = arg?.rtc || arg?.store?.rtc || arg?.component?.rtc;
    const channel =
        arg?.channel || arg?.thread || rtc?.state?.channel || rtc?.channel || null;
    return { rtc, channel };
}

function sessionsOf(channel) {
    const list = channel?.rtc_session_ids || channel?.rtcSessions;
    return list ? [...list] : [];
}

function nameOf(session) {
    const member = session?.channel_member_id || session?.channelMember;
    return (
        member?.persona?.name ||
        member?.partner_id?.name ||
        member?.guest_id?.name ||
        session?.name ||
        ""
    );
}

function localTracks(rtc) {
    const s = rtc?.state || {};
    return {
        audio: s.audioTrack || rtc?.audioTrack || null,
        camera: s.cameraTrack || rtc?.cameraTrack || null,
        screen: s.screenTrack || rtc?.screenTrack || null,
    };
}

function selfSession(rtc) {
    return rtc?.selfSession || rtc?.localSession || rtc?.state?.selfSession || null;
}

function inCall(rtc, channel) {
    if (!rtc || !channel) {
        return false;
    }
    if (typeof channel.isSelfInCall === "boolean") {
        return channel.isSelfInCall;
    }
    const me = selfSession(rtc);
    return Boolean(me && sessionsOf(channel).some((s) => s === me || s.id === me.id));
}

// ── The recorder ────────────────────────────────────────────────────────────

class Recorder {
    constructor(rtc, channel, recordingId) {
        this.rtc = rtc;
        this.channel = channel;
        this.recordingId = recordingId;
        this.seq = 0;
        this.uploads = Promise.resolve();
        this.videos = new Map(); // MediaStreamTrack id -> <video>
        this.audioIds = new Set();
    }

    start() {
        this.canvas = document.createElement("canvas");
        this.canvas.width = W;
        this.canvas.height = H;
        this.g = this.canvas.getContext("2d");
        this.ac = new AudioContext();
        this.dest = this.ac.createMediaStreamDestination();
        // A silent source keeps the audio track alive while nobody speaks.
        const silent = this.ac.createConstantSource();
        silent.offset.value = 0;
        silent.connect(this.dest);
        silent.start();
        this._syncAudio();
        this._draw();
        const stream = new MediaStream([
            ...this.canvas.captureStream(FPS).getVideoTracks(),
            ...this.dest.stream.getAudioTracks(),
        ]);
        const types = [
            "video/webm;codecs=vp9,opus",
            "video/webm;codecs=vp8,opus",
            "video/webm",
        ];
        this.mimeType = types.find((t) => MediaRecorder.isTypeSupported(t)) || "";
        this.mr = new MediaRecorder(stream, {
            mimeType: this.mimeType || undefined,
            videoBitsPerSecond: 900000,
            audioBitsPerSecond: 64000,
        });
        this.mr.ondataavailable = (e) => e.data && e.data.size && this._upload(e.data);
        this.mr.start(CHUNK_MS);
        // Timers in a worker keep ticking when the tab is in the background
        // (the page's own are slowed to once a minute there).
        const src = `let t=setInterval(()=>postMessage(0),${Math.round(1000 / FPS)});`;
        this.worker = new Worker(URL.createObjectURL(new Blob([src], { type: "text/javascript" })));
        this.worker.onmessage = () => this._tick();
    }

    async stop() {
        const done = new Promise((resolve) => {
            this.mr.onstop = resolve;
        });
        try {
            this.mr.stop();
        } catch {
            // already stopped
        }
        await done;
        this.worker?.terminate();
        await this.uploads;
        for (const v of this.videos.values()) {
            v.srcObject = null;
        }
        this.videos.clear();
        await this.ac.close().catch(() => {});
        return unwrap(
            await rpc(`${API}/recording/stop`, {
                recording_id: this.recordingId,
                mimetype: this.mimeType,
            })
        );
    }

    _upload(blob) {
        const seq = this.seq++;
        this.uploads = this.uploads.then(async () => {
            for (let attempt = 0; attempt < 3; attempt++) {
                const form = new FormData();
                form.append("recording_id", String(this.recordingId));
                form.append("seq", String(seq));
                form.append("file", blob, `chunk-${seq}.webm`);
                try {
                    const r = await fetch(`${API}/recording/chunk`, { method: "POST", body: form });
                    if (r.ok) {
                        return;
                    }
                } catch {
                    // network: retry
                }
                await new Promise((res) => setTimeout(res, 1500 * (attempt + 1)));
            }
            console.warn("kormi recording: chunk", seq, "was not uploaded");
        });
    }

    _tick() {
        if (this._n === undefined) {
            this._n = 0;
        }
        if (this._n++ % FPS === 0) {
            this._syncAudio();
        }
        this._draw();
    }

    _syncAudio() {
        const tracks = [];
        const mine = localTracks(this.rtc).audio;
        if (mine) {
            tracks.push(mine);
        }
        for (const s of sessionsOf(this.channel)) {
            for (const t of s.audioStream?.getAudioTracks?.() || []) {
                tracks.push(t);
            }
        }
        for (const t of tracks) {
            if (this.audioIds.has(t.id) || t.readyState === "ended") {
                continue;
            }
            this.audioIds.add(t.id);
            this.ac.createMediaStreamSource(new MediaStream([t])).connect(this.dest);
        }
    }

    _video(track) {
        let v = this.videos.get(track.id);
        if (!v) {
            v = document.createElement("video");
            v.muted = true;
            v.playsInline = true;
            v.srcObject = new MediaStream([track]);
            v.play().catch(() => {});
            this.videos.set(track.id, v);
        }
        return v;
    }

    _tiles() {
        const me = selfSession(this.rtc);
        const local = localTracks(this.rtc);
        const tiles = [];
        let screen = null;
        for (const s of sessionsOf(this.channel)) {
            const isMe = me && (s === me || s.id === me.id);
            const streams = s.videoStreams;
            const cam = isMe
                ? local.camera
                : streams?.get?.("camera")?.getVideoTracks?.()[0];
            const scr = isMe
                ? local.screen
                : streams?.get?.("screen")?.getVideoTracks?.()[0];
            const name = nameOf(s) || (isMe ? _t("You") : "");
            if (scr && scr.readyState !== "ended" && !screen) {
                screen = { name, track: scr };
            }
            tiles.push({
                name,
                track: cam && cam.readyState !== "ended" && cam.enabled !== false ? cam : null,
            });
        }
        return { screen, tiles };
    }

    _draw() {
        const g = this.g;
        g.fillStyle = "#111418";
        g.fillRect(0, 0, W, H);
        const { screen, tiles } = this._tiles();
        if (screen) {
            this._drawTrack(screen.track, 0, 0, W - 260, H, true);
            this._label(`${screen.name} — ${_t("screen")}`, 12, H - 40);
            const h = Math.min(160, H / Math.max(tiles.length, 1));
            tiles.slice(0, Math.floor(H / h)).forEach((t, i) =>
                this._tile(t, W - 250, i * h + 5, 245, h - 10)
            );
        } else {
            const n = Math.max(tiles.length, 1);
            const cols = Math.ceil(Math.sqrt(n));
            const rows = Math.ceil(n / cols);
            const tw = W / cols;
            const th = H / rows;
            tiles.forEach((t, i) =>
                this._tile(t, (i % cols) * tw + 4, Math.floor(i / cols) * th + 4, tw - 8, th - 8)
            );
        }
        g.fillStyle = "#ef4444";
        g.beginPath();
        g.arc(24, 24, 8, 0, Math.PI * 2);
        g.fill();
    }

    _tile(t, x, y, w, h) {
        const g = this.g;
        g.fillStyle = "#1f2530";
        g.fillRect(x, y, w, h);
        if (t.track) {
            this._drawTrack(t.track, x, y, w, h, false);
        } else {
            const r = Math.min(w, h) / 5;
            g.fillStyle = "#475569";
            g.beginPath();
            g.arc(x + w / 2, y + h / 2, r, 0, Math.PI * 2);
            g.fill();
            g.fillStyle = "#fff";
            g.font = `bold ${Math.round(r * 0.8)}px sans-serif`;
            g.textAlign = "center";
            g.textBaseline = "middle";
            const initials = (t.name || "?")
                .split(/\s+/)
                .map((p) => p[0])
                .slice(0, 2)
                .join("")
                .toUpperCase();
            g.fillText(initials, x + w / 2, y + h / 2);
            g.textAlign = "start";
            g.textBaseline = "alphabetic";
        }
        this._label(t.name, x + 8, y + h - 34);
    }

    _drawTrack(track, x, y, w, h, contain) {
        const v = this._video(track);
        const vw = v.videoWidth;
        const vh = v.videoHeight;
        if (!vw || !vh) {
            return;
        }
        const scale = contain ? Math.min(w / vw, h / vh) : Math.max(w / vw, h / vh);
        const dw = vw * scale;
        const dh = vh * scale;
        this.g.save();
        this.g.beginPath();
        this.g.rect(x, y, w, h);
        this.g.clip();
        this.g.drawImage(v, x + (w - dw) / 2, y + (h - dh) / 2, dw, dh);
        this.g.restore();
    }

    _label(text, x, y) {
        if (!text) {
            return;
        }
        const g = this.g;
        g.font = "16px sans-serif";
        const w = g.measureText(text).width + 16;
        g.fillStyle = "rgba(0,0,0,0.55)";
        g.fillRect(x, y, w, 26);
        g.fillStyle = "#fff";
        g.fillText(text, x + 8, y + 18);
    }
}

let recorder = null;
let notify = () => {};

async function startRecording(ctx) {
    const { rtc, channel } = ctx;
    if (!rtc || !channel || state.busy) {
        return;
    }
    state.busy = true;
    try {
        const data = unwrap(await rpc(`${API}/recording/start`, { channel_id: channel.id }));
        recorder = new Recorder(rtc, channel, data.recording_id);
        recorder.start();
        state.active = { channelId: channel.id, recordingId: data.recording_id, mine: true };
        notify(_t("Recording started. Everyone in the call can see it."), "warning");
    } catch (e) {
        recorder = null;
        notify(e.message || _t("Could not start recording."), "danger");
    } finally {
        state.busy = false;
    }
}

async function stopRecording() {
    if (!recorder || state.busy) {
        return;
    }
    state.busy = true;
    const r = recorder;
    recorder = null;
    try {
        await r.stop();
        notify(_t("Recording saved to Discuss › Meeting Recordings."), "success");
    } catch (e) {
        notify(e.message || _t("The recording could not be saved."), "danger");
    } finally {
        state.active = null;
        state.busy = false;
    }
}

function toggle(arg) {
    return recorder ? stopRecording() : startRecording(ctxOf(arg));
}

// ── The call-bar button, per version ───────────────────────────────────────

const isRecording = () => Boolean(recorder);
const label = () => (recorder ? _t("Stop recording") : _t("Record meeting"));

if (callActions.registerCallAction) {
    const odoo20 = callActions.CALL_ICON_MUTED === "mic_off";
    const def = {
        condition: (arg) => {
            const { rtc, channel } = ctxOf(arg);
            return state.canRecord && inCall(rtc, channel);
        },
        name: () => label(),
        isActive: () => isRecording(),
        icon: odoo20 ? "radio_button_checked" : "fa fa-circle",
        onSelected: (arg) => toggle(arg),
        sequence: 60,
        sequenceGroup: 200,
    };
    // Read at run time: this module does not exist on 18, and a static
    // import of a missing module would break the whole web client there.
    const tags = globalThis.odoo?.loader?.modules?.get("@mail/core/common/action")?.ACTION_TAGS;
    if (odoo20 && tags) {
        def.tags = ({ action }) => [action.isActive ? tags.DANGER : undefined];
    }
    callActions.registerCallAction("kormi-record", def);
} else if (callActions.callActionsRegistry) {
    // Odoo 18
    callActions.callActionsRegistry.add("kormi-record", {
        condition: (component) =>
            state.canRecord && Boolean(component.rtc?.state?.channel && component.rtc.selfSession),
        name: () => label(),
        isActive: () => isRecording(),
        icon: "fa-circle",
        activeClass: "text-danger",
        select: (component) => toggle(component),
        sequence: 65,
    });
}

// ── REC badge for everyone in the call, and housekeeping ───────────────────

function badge(show, text) {
    let el = document.querySelector(".o-kormi-rec-badge");
    if (!show) {
        el?.remove();
        return;
    }
    if (!el) {
        el = document.createElement("div");
        el.className = "o-kormi-rec-badge";
        document.body.appendChild(el);
    }
    el.textContent = text;
}

registry.category("services").add("kormi_recording", {
    dependencies: ["bus_service", "notification"],
    start(env, { bus_service, notification }) {
        notify = (message, type) => notification.add(message, { type });
        rpc(`${API}/recordings`, {})
            .then((r) => {
                state.canRecord = Boolean(unwrap(r)?.can_record);
            })
            .catch(() => {});
        let watched = null;
        const rtcNow = () => env.services["mail.store"]?.rtc || env.services["discuss.rtc"];
        bus_service.subscribe("kormi.call/recording", (payload) => {
            const rtc = rtcNow();
            const channel = rtc?.state?.channel || rtc?.channel;
            if (!channel || channel.id !== payload.channel_id) {
                return;
            }
            state.active = payload.on
                ? { channelId: payload.channel_id, recordingId: payload.recording_id, by: payload.by,
                    mine: Boolean(recorder) }
                : null;
        });
        setInterval(async () => {
            const rtc = rtcNow();
            const channel = rtc?.state?.channel || rtc?.channel;
            const here = channel && inCall(rtc, channel) ? channel.id : null;
            // Left the call while recording: finish the file.
            if (recorder && recorder.channel.id !== here) {
                stopRecording();
            }
            if (here !== watched) {
                watched = here;
                state.active = null;
                if (here) {
                    try {
                        const s = unwrap(await rpc(`${API}/recording/status`, { channel_id: here }));
                        state.canRecord = Boolean(s.can_record);
                        if (s.recording) {
                            state.active = { channelId: here, recordingId: s.recording.id,
                                             by: s.recording.by, mine: s.recording.mine };
                        }
                    } catch {
                        // not an app conversation
                    }
                }
            }
            const a = state.active;
            badge(Boolean(here && a && a.channelId === here),
                  a?.mine || recorder ? _t("REC · You are recording")
                                      : _t("REC · %s is recording", a?.by || ""));
        }, 1500);
        return state;
    },
});
