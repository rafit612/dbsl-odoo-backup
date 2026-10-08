import { browser } from "@web/core/browser/browser";
import { loadBundle } from "@web/core/assets";

/**
 * Thin wrapper around SIP.js (loaded on demand from dotbd_voip.assets_sip).
 * It knows nothing about Odoo records: the voip service drives it and gets
 * told about registration and call-state changes through callbacks.
 */
export class SipUserAgent {
    /**
     * @param {Object} callbacks
     * @param {(state: string, error?: string) => void} callbacks.onRegistration
     * @param {(invitation: Object) => void} callbacks.onInvite
     * @param {(session: Object, state: string) => void} callbacks.onSessionState
     */
    constructor(callbacks, devices = null) {
        this.callbacks = callbacks;
        this.devices = devices;
        this.ua = null;
        this.registerer = null;
        // One <audio> element per call leg, so a conference plays both.
        this.remoteAudios = new Map();
        this.conference = null;
        this.recorder = null;
        this.recordChunks = [];
    }

    /** Set localStorage "dotbd_voip.debug" to log all SIP traffic (support). */
    get debug() {
        try {
            return Boolean(browser.localStorage.getItem("dotbd_voip.debug"));
        } catch {
            return false;
        }
    }

    get SIP() {
        return browser.SIP || window.SIP;
    }

    /**
     * Connect to the PBX. Only one Odoo tab registers (so an incoming call
     * rings once); the others connect without registering and can still
     * place calls.
     */
    async start(config, { register = true } = {}) {
        await loadBundle("dotbd_voip.assets_sip");
        const SIP = this.SIP;
        const { provider, username, secret } = config;
        const uri = SIP.UserAgent.makeURI(`sip:${username}@${provider.pbxDomain}`);
        if (!uri) {
            throw new Error(`Invalid SIP address sip:${username}@${provider.pbxDomain}`);
        }
        this.ua = new SIP.UserAgent({
            uri,
            authorizationUsername: username,
            authorizationPassword: secret,
            transportOptions: { server: provider.wsServer, traceSip: this.debug },
            sessionDescriptionHandlerFactoryOptions: {
                peerConnectionConfiguration: { iceServers: provider.iceServers || [] },
            },
            logLevel: this.debug ? "debug" : "error",
            userAgentString: "Odoo Community VoIP (SIP.js)",
            delegate: {
                onInvite: (invitation) => this.callbacks.onInvite(invitation),
                onDisconnect: (error) => {
                    if (error) {
                        this.callbacks.onRegistration("error", error.message);
                        this._reconnect();
                    }
                },
            },
        });
        this.callbacks.onRegistration("connecting");
        await this.ua.start();
        if (register) {
            await this.register();
        } else {
            this.callbacks.onRegistration("standby");
        }
    }

    async register() {
        const SIP = this.SIP;
        if (!this.ua) {
            return;
        }
        if (!this.registerer) {
            this.registerer = new SIP.Registerer(this.ua, { expires: 300 });
            this.registerer.stateChange.addListener((state) => {
                if (state === SIP.RegistererState.Registered) {
                    this.callbacks.onRegistration("registered");
                } else if (state === SIP.RegistererState.Unregistered) {
                    this.callbacks.onRegistration(this.ua ? "standby" : "unregistered");
                }
            });
        }
        await this.registerer.register({
            requestDelegate: {
                onReject: (response) => {
                    const { statusCode, reasonPhrase } = response.message;
                    this.callbacks.onRegistration("error", `${statusCode} ${reasonPhrase}`);
                },
            },
        });
    }

    async unregister() {
        try {
            await this.registerer?.unregister();
        } catch {
            // The PBX drops the binding when it expires anyway.
        }
    }

    _reconnect(attempt = 1) {
        if (!this.ua || attempt > 10) {
            return;
        }
        browser.setTimeout(async () => {
            try {
                await this.ua.reconnect();
                if (this.registerer) {
                    await this.registerer.register();
                }
            } catch {
                this._reconnect(attempt + 1);
            }
        }, Math.min(30000, 2000 * attempt));
    }

    async stop() {
        try {
            await this.registerer?.unregister();
            await this.ua?.stop();
        } catch {
            // The page is going away anyway.
        }
        this.ua = null;
        this.registerer = null;
    }

    _mediaOptions() {
        const audio = this.devices ? this.devices.audioConstraints() : true;
        return { constraints: { audio, video: false } };
    }

    _watch(session) {
        const SIP = this.SIP;
        session.stateChange.addListener((state) => {
            if (state === SIP.SessionState.Established) {
                this._attachRemoteAudio(session);
                this.callbacks.onSessionState(session, "established");
            } else if (state === SIP.SessionState.Terminated) {
                this._detachRemoteAudio(session);
                this.callbacks.onSessionState(session, "terminated");
            }
        });
    }

    invite(number, pbxDomain) {
        const SIP = this.SIP;
        const target = SIP.UserAgent.makeURI(`sip:${number}@${pbxDomain}`);
        if (!target) {
            throw new Error(`Invalid number: ${number}`);
        }
        const inviter = new SIP.Inviter(this.ua, target, {
            sessionDescriptionHandlerOptions: this._mediaOptions(),
        });
        this._watch(inviter);
        inviter
            .invite({
                requestDelegate: {
                    onReject: (response) => {
                        this.callbacks.onSessionState(inviter, "rejected", response.message.statusCode);
                    },
                    onProgress: (response) => {
                        if ([180, 183].includes(response.message.statusCode)) {
                            this.callbacks.onSessionState(inviter, "ringing");
                        }
                    },
                },
            })
            .catch((error) => this.callbacks.onSessionState(inviter, "failed", error.message));
        return inviter;
    }

    watchInvitation(invitation) {
        this._watch(invitation);
    }

    accept(invitation) {
        return invitation.accept({ sessionDescriptionHandlerOptions: this._mediaOptions() });
    }

    reject(invitation) {
        return invitation.reject();
    }

    hangup(session) {
        const SIP = this.SIP;
        switch (session.state) {
            case SIP.SessionState.Initial:
            case SIP.SessionState.Establishing:
                return session instanceof SIP.Inviter ? session.cancel() : session.reject();
            case SIP.SessionState.Established:
                return session.bye();
        }
    }

    /** Every speaker element in use (device settings apply to all). */
    get audioElements() {
        return [...this.remoteAudios.values()];
    }

    setMuted(session, muted) {
        if (this.conference) {
            for (const track of this.conference.micTracks) {
                track.enabled = !muted;
            }
            return;
        }
        const peer = session.sessionDescriptionHandler?.peerConnection;
        for (const sender of peer?.getSenders() || []) {
            if (sender.track) {
                sender.track.enabled = !muted;
            }
        }
    }

    async setHold(session, hold) {
        session.sessionDescriptionHandlerOptionsReInvite = { hold };
        await session.invite();
    }

    sendDtmf(session, tone) {
        // In-band RFC 4733 tones only when the audio sender can carry them
        // (not negotiated, or after some re-INVITEs, it cannot).
        const peer = session.sessionDescriptionHandler?.peerConnection;
        const dtmf = peer?.getSenders().find((sender) => sender.track?.kind === "audio")?.dtmf;
        if (dtmf?.canInsertDTMF && session.sessionDescriptionHandler.sendDtmf(tone)) {
            return;
        }
        // Otherwise SIP INFO, which every common PBX accepts.
        session.info({
            requestOptions: {
                body: {
                    contentDisposition: "render",
                    contentType: "application/dtmf-relay",
                    content: `Signal=${tone}\r\nDuration=160`,
                },
            },
        });
    }

    /** Attended transfer: connect `session`'s caller to the consulted party. */
    attendedTransfer(session, consultSession) {
        return session.refer(consultSession);
    }

    transfer(session, number, pbxDomain) {
        const target = this.SIP.UserAgent.makeURI(`sip:${number}@${pbxDomain}`);
        return session.refer(target);
    }

    _attachRemoteAudio(session) {
        const peer = session.sessionDescriptionHandler?.peerConnection;
        if (!peer) {
            return;
        }
        const stream = new MediaStream();
        for (const receiver of peer.getReceivers()) {
            if (receiver.track) {
                stream.addTrack(receiver.track);
            }
        }
        let audio = this.remoteAudios.get(session);
        if (!audio) {
            audio = document.createElement("audio");
            audio.autoplay = true;
            audio.classList.add("d-none", "o_dotbd_voip_remote_audio");
            document.body.appendChild(audio);
            this.remoteAudios.set(session, audio);
        }
        audio.srcObject = stream;
        this.devices?.applyOutput(audio);
        audio.play().catch(() => {});
    }

    _detachRemoteAudio(session) {
        const audio = this.remoteAudios.get(session);
        if (audio) {
            audio.srcObject = null;
            audio.remove();
            this.remoteAudios.delete(session);
        }
        if (this.conference?.sessions.includes(session)) {
            this.stopConference();
        }
    }

    /**
     * Three-way call in the browser: each party hears the user and the
     * other party. Each leg's outgoing audio becomes (its microphone + the
     * other leg's incoming audio), mixed with WebAudio.
     */
    startConference(first, second) {
        const AudioContext = browser.AudioContext || browser.webkitAudioContext;
        const context = new AudioContext();
        const legs = [first, second].map((session) => {
            const peer = session.sessionDescriptionHandler.peerConnection;
            const sender = peer.getSenders().find((s) => s.track?.kind === "audio");
            const incoming = peer.getReceivers().find((r) => r.track?.kind === "audio")?.track;
            return { session, sender, mic: sender?.track, incoming };
        });
        for (const [index, leg] of legs.entries()) {
            const other = legs[1 - index];
            if (!leg.sender || !leg.mic) {
                continue;
            }
            const mix = context.createMediaStreamDestination();
            context.createMediaStreamSource(new MediaStream([leg.mic])).connect(mix);
            if (other.incoming) {
                context.createMediaStreamSource(new MediaStream([other.incoming])).connect(mix);
            }
            leg.sender.replaceTrack(mix.stream.getAudioTracks()[0]);
        }
        this.conference = {
            context,
            legs,
            sessions: [first, second],
            micTracks: legs.map((leg) => leg.mic).filter(Boolean),
        };
    }

    stopConference() {
        const conference = this.conference;
        this.conference = null;
        if (!conference) {
            return;
        }
        for (const leg of conference.legs) {
            if (leg.sender && leg.mic && leg.session.state !== "Terminated") {
                leg.sender.replaceTrack(leg.mic).catch(() => {});
            }
        }
        conference.context.close().catch(() => {});
    }

    /** Record both directions of the call into one audio track. */
    startRecording(session) {
        const peer = session.sessionDescriptionHandler?.peerConnection;
        if (!peer || !window.MediaRecorder) {
            return false;
        }
        const AudioContext = browser.AudioContext || browser.webkitAudioContext;
        const context = new AudioContext();
        const destination = context.createMediaStreamDestination();
        const tracks = [
            ...peer.getSenders().map((sender) => sender.track),
            ...peer.getReceivers().map((receiver) => receiver.track),
        ].filter((track) => track && track.kind === "audio");
        for (const track of tracks) {
            context.createMediaStreamSource(new MediaStream([track])).connect(destination);
        }
        this.recordChunks = [];
        this.recordContext = context;
        this.recorder = new MediaRecorder(destination.stream);
        this.recorder.ondataavailable = (event) => event.data.size && this.recordChunks.push(event.data);
        this.recorder.start(1000);
        return true;
    }

    /** @returns {Promise<Blob|null>} */
    stopRecording() {
        const recorder = this.recorder;
        this.recorder = null;
        if (!recorder || recorder.state === "inactive") {
            return Promise.resolve(null);
        }
        return new Promise((resolve) => {
            recorder.onstop = () => {
                this.recordContext?.close();
                const blob = new Blob(this.recordChunks, { type: recorder.mimeType || "audio/webm" });
                this.recordChunks = [];
                resolve(blob.size ? blob : null);
            };
            recorder.stop();
        });
    }
}
