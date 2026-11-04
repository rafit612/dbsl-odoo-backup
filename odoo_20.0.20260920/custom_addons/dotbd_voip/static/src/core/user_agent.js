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
        this.remoteAudioTrackListeners = new Map();
        this.conference = null;
        this.recorder = null;
        this.recordChunks = [];
        this.liveTranscriber = null;
        this.liveAssistant = null;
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
        // SIP.js refuses a REGISTER while another one (or an un-REGISTER) waits
        // for its answer. That happens when several tabs reconnect at once and
        // the main tab moves: wait for the pending answer, then send ours.
        const registerer = this.registerer;
        if (registerer.waiting) {
            await new Promise((resolve) => registerer.waitingChange.addListener(resolve, { once: true }));
            if (!this.ua || this.registerer !== registerer) {
                return;
            }
        }
        try {
            await registerer.register({
                requestDelegate: {
                    onReject: (response) => {
                        const { statusCode, reasonPhrase } = response.message;
                        this.callbacks.onRegistration("error", `${statusCode} ${reasonPhrase}`);
                    },
                },
            });
        } catch (error) {
            if (registerer.waiting) {
                return; // another register() call won the race; its REGISTER is on the wire
            }
            throw error;
        }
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
                    await this.register();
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
        const handler = session.sessionDescriptionHandler;
        const peer = handler?.peerConnection;
        if (!peer) {
            return;
        }
        // Keep SIP.js's stream live. A carrier can add or replace its audio
        // track after the initial answer; a one-time receiver snapshot then
        // leaves the browser playing an empty/old stream.
        const stream = handler.remoteMediaStream || new MediaStream(
            peer.getReceivers().map((receiver) => receiver.track).filter(Boolean)
        );
        let audio = this.remoteAudios.get(session);
        if (!audio) {
            audio = document.createElement("audio");
            audio.autoplay = true;
            audio.classList.add("d-none", "o_dotbd_voip_remote_audio");
            document.body.appendChild(audio);
            this.remoteAudios.set(session, audio);
        }
        const oldListener = this.remoteAudioTrackListeners.get(session);
        if (oldListener && oldListener.stream !== stream) {
            oldListener.stream.removeEventListener("addtrack", oldListener.listener);
            this.remoteAudioTrackListeners.delete(session);
        }
        if (handler.remoteMediaStream && !this.remoteAudioTrackListeners.has(session)) {
            const listener = () => this._playRemoteAudio(audio);
            stream.addEventListener("addtrack", listener);
            this.remoteAudioTrackListeners.set(session, { stream, listener });
        }
        audio.srcObject = stream;
        this._playRemoteAudio(audio);
    }

    async _playRemoteAudio(audio) {
        await this.devices?.applyOutput(audio);
        try {
            await audio.play();
        } catch (error) {
            this.callbacks.onAudioError?.(error);
        }
    }

    _detachRemoteAudio(session) {
        const audio = this.remoteAudios.get(session);
        if (audio) {
            const trackListener = this.remoteAudioTrackListeners.get(session);
            if (trackListener) {
                trackListener.stream.removeEventListener("addtrack", trackListener.listener);
            }
            audio.pause();
            audio.srcObject = null;
            audio.remove();
            this.remoteAudios.delete(session);
            this.remoteAudioTrackListeners.delete(session);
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

    /** Mix the local and remote call audio into one WebAudio stream. */
    _captureCallAudio(session) {
        const peer = session.sessionDescriptionHandler?.peerConnection;
        if (!peer || !window.MediaRecorder) {
            return null;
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
        return { context, stream: destination.stream, destination };
    }

    /** Let Gemini hear the caller and send its generated speech into the SIP call. */
    async startGeminiLiveAssistant(session, token, model, config, onTurns, onStopped, onToolCall, onUsage) {
        if (this.liveAssistant || !window.WebSocket) {
            return false;
        }
        const peer = session.sessionDescriptionHandler?.peerConnection;
        const remoteTrack = peer?.getReceivers().find((receiver) => receiver.track?.kind === "audio")?.track;
        const sender = peer?.getSenders().find((item) => item.track?.kind === "audio");
        if (!peer || !remoteTrack || !sender?.track) {
            return false;
        }
        const AudioContext = browser.AudioContext || browser.webkitAudioContext;
        if (!AudioContext) {
            return false;
        }
        const context = new AudioContext();
        await context.resume();
        const socket = new WebSocket(
            `wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContentConstrained?access_token=${encodeURIComponent(token)}`
        );
        const audioDestination = context.createMediaStreamDestination();
        const source = context.createMediaStreamSource(new MediaStream([remoteTrack]));
        const processor = context.createScriptProcessor(4096, 1, 1);
        const silentOutput = context.createGain();
        silentOutput.gain.value = 0;
        source.connect(processor);
        processor.connect(silentOutput);
        silentOutput.connect(context.destination);

        const state = {
            context, socket, audioDestination, sender, originalTrack: sender.track,
            processor, source, silentOutput, outputSources: new Set(), nextOutputTime: 0,
            inputText: "", outputText: "", ready: false, stopped: false, onTurns,
            transcriptSaving: Promise.resolve(),
            onStopped,
            // Live sessions run in the browser, so Odoo only learns their
            // token use from what Gemini reports here, once per turn.
            usage: { prompt: 0, response: 0, total: 0 }, model, onUsage,
        };
        if (this.recorder && this.recordContext && this.recordDestination) {
            state.recordingSource = this.recordContext.createMediaStreamSource(audioDestination.stream);
            state.recordingSource.connect(this.recordDestination);
        }
        this.liveAssistant = state;
        const appendText = (previous, next) => {
            if (!next) return previous;
            if (next.startsWith(previous)) return next;
            if (previous.endsWith(next)) return previous;
            const maxOverlap = Math.min(previous.length, next.length, 256);
            for (let overlap = maxOverlap; overlap > 0; overlap--) {
                if (previous.endsWith(next.slice(0, overlap))) {
                    return previous + next.slice(overlap);
                }
            }
            return `${previous}${/\s$/.test(previous) || /^\s/.test(next) ? "" : " "}${next}`;
        };
        const sendPcm = (input) => {
            if (!state.ready || socket.readyState !== WebSocket.OPEN) return;
            const ratio = context.sampleRate / 16000;
            const count = Math.floor(input.length / ratio);
            if (!count) return;
            const pcm = new Int16Array(count);
            for (let i = 0; i < count; i++) {
                const sample = Math.max(-1, Math.min(1, input[Math.floor(i * ratio)]));
                pcm[i] = sample < 0 ? sample * 32768 : sample * 32767;
            }
            const bytes = new Uint8Array(pcm.buffer);
            let binary = "";
            for (let offset = 0; offset < bytes.length; offset += 0x8000) {
                binary += String.fromCharCode(...bytes.subarray(offset, offset + 0x8000));
            }
            socket.send(JSON.stringify({ realtimeInput: { audio: {
                data: btoa(binary), mimeType: "audio/pcm;rate=16000",
            } } }));
        };
        processor.onaudioprocess = (event) => sendPcm(event.inputBuffer.getChannelData(0));

        const stopOutput = () => {
            for (const output of state.outputSources) {
                try { output.stop(); } catch { /* Already finished. */ }
            }
            state.outputSources.clear();
            state.nextOutputTime = context.currentTime;
        };
        const playPcm = (encoded) => {
            const binary = atob(encoded);
            const view = new DataView(new ArrayBuffer(binary.length));
            for (let i = 0; i < binary.length; i++) view.setUint8(i, binary.charCodeAt(i));
            const samples = new Float32Array(Math.floor(binary.length / 2));
            for (let i = 0; i < samples.length; i++) samples[i] = view.getInt16(i * 2, true) / 32768;
            if (!samples.length) return;
            const buffer = context.createBuffer(1, samples.length, 24000);
            buffer.copyToChannel(samples, 0);
            const output = context.createBufferSource();
            output.buffer = buffer;
            output.connect(audioDestination);
            output.connect(context.destination);
            output.onended = () => state.outputSources.delete(output);
            state.outputSources.add(output);
            const when = Math.max(context.currentTime + 0.02, state.nextOutputTime);
            output.start(when);
            state.nextOutputTime = when + buffer.duration;
        };
        const flushTranscript = () => {
            const turns = [];
            if (state.inputText.trim()) turns.push({ speaker: "Customer", text: state.inputText.trim() });
            if (state.outputText.trim()) turns.push({ speaker: "AI", text: state.outputText.trim() });
            if (turns.length) {
                state.transcriptSaving = state.transcriptSaving
                    .then(() => state.onTurns?.(turns))
                    .catch(() => {});
            }
            state.inputText = "";
            state.outputText = "";
        };
        state.flushTranscript = flushTranscript;
        const readyPromise = new Promise((resolve, reject) => {
            const timeout = browser.setTimeout(() => reject(new Error("Gemini Live connection timed out.")), 12000);
            socket.onopen = () => socket.send(JSON.stringify({ setup: {
                model: `models/${model.replace(/^models\//, "")}`,
                generationConfig: { responseModalities: ["AUDIO"] },
                systemInstruction: config.systemInstruction,
                sessionResumption: config.sessionResumption,
                inputAudioTranscription: config.inputAudioTranscription,
                outputAudioTranscription: config.outputAudioTranscription,
                tools: config.tools,
            } }));
            socket.onmessage = (event) => {
                let message;
                try { message = JSON.parse(event.data); } catch { return; }
                const usage = message.usageMetadata;
                if (usage) {
                    state.usage.prompt += Number(usage.promptTokenCount) || 0;
                    state.usage.response += Number(usage.responseTokenCount || usage.candidatesTokenCount) || 0;
                    state.usage.total += Number(usage.totalTokenCount) || 0;
                }
                if (message.setupComplete) {
                    browser.clearTimeout(timeout);
                    state.ready = true;
                    socket.send(JSON.stringify({ clientContent: {
                        turns: [{ role: "user", parts: [{ text: "The caller has just connected. Give a brief welcome now in the caller's language, identify yourself as the AI support assistant, and say that you are learning every day." }] }],
                        turnComplete: true,
                    } }));
                    sender.replaceTrack(audioDestination.stream.getAudioTracks()[0])
                        .then(() => resolve(true), reject);
                    return;
                }
                if (message.toolCall?.functionCalls?.length) {
                    void (async () => {
                        // The order tool verifies the saved caller read-back and
                        // confirmation, so persist their latest transcript first.
                        state.flushTranscript?.();
                        await state.transcriptSaving;
                        const functionResponses = [];
                        for (const functionCall of message.toolCall.functionCalls) {
                            let result;
                            try {
                                result = await onToolCall?.(functionCall.name, functionCall.args || {});
                            } catch (error) {
                                result = { error: error?.message || "This Odoo lookup could not be completed." };
                            }
                            functionResponses.push({
                                id: functionCall.id,
                                name: functionCall.name,
                                response: { result: result || {} },
                            });
                        }
                        if (socket.readyState === WebSocket.OPEN) {
                            socket.send(JSON.stringify({ toolResponse: { functionResponses } }));
                        }
                    })();
                    return;
                }
                const content = message.serverContent;
                if (!content) return;
                if (content.interrupted) stopOutput();
                if (content.inputTranscription?.text) {
                    state.inputText = appendText(state.inputText, content.inputTranscription.text);
                }
                if (content.outputTranscription?.text) {
                    state.outputText = appendText(state.outputText, content.outputTranscription.text);
                }
                for (const part of content.modelTurn?.parts || []) {
                    const audio = part.inlineData;
                    if (audio?.mimeType?.startsWith("audio/pcm") && audio.data) playPcm(audio.data);
                }
                if (content.turnComplete) flushTranscript();
            };
            socket.onerror = () => {
                browser.clearTimeout(timeout);
                reject(new Error("Could not connect to Gemini Live."));
            };
            socket.onclose = () => {
                browser.clearTimeout(timeout);
                if (!state.stopped) this.stopGeminiLiveAssistant(true);
            };
        });
        try {
            return await readyPromise;
        } catch (error) {
            this.stopGeminiLiveAssistant();
            throw error;
        }
    }

    stopGeminiLiveAssistant(notify = false) {
        const state = this.liveAssistant;
        this.liveAssistant = null;
        if (!state) return;
        state.stopped = true;
        if (notify) state.onStopped?.();
        state.ready = false;
        state.flushTranscript?.();
        if (state.sender && state.originalTrack?.readyState === "live") {
            state.sender.replaceTrack(state.originalTrack).catch(() => {});
        }
        for (const output of state.outputSources) {
            try { output.stop(); } catch { /* Already finished. */ }
        }
        state.socket.onclose = null;
        state.socket.close();
        if (state.usage.total || state.usage.prompt || state.usage.response) {
            Promise.resolve(state.onUsage?.({ ...state.usage, model: state.model })).catch(() => {});
        }
        // Release the audio graph: browsers allow only a few AudioContexts per page.
        state.processor.disconnect();
        state.source.disconnect();
        state.silentOutput.disconnect();
        state.recordingSource?.disconnect();
        state.context.close().catch(() => {});
        return state.transcriptSaving;
    }

    /** Record both directions of the call into one audio track. */
    startRecording(session) {
        const capture = this._captureCallAudio(session);
        if (!capture) {
            return false;
        }
        this.recordChunks = [];
        this.recordContext = capture.context;
        this.recordDestination = capture.destination;
        this.recorder = new MediaRecorder(capture.stream);
        this.recorder.ondataavailable = (event) => event.data.size && this.recordChunks.push(event.data);
        this.recorder.start(1000);
        return true;
    }

    /** Send finalized short call-audio segments to Odoo for live transcription. */
    startLiveTranscription(session, onSegment, segmentMs = 10000) {
        if (this.liveTranscriber) {
            return false;
        }
        const capture = this._captureCallAudio(session);
        if (!capture) {
            return false;
        }
        const state = {
            ...capture, onSegment, segmentMs, recorder: null, timer: null,
            chunks: [], pending: Promise.resolve(), stopped: false, closed: false,
            resolveStop: null, stopPromise: null,
        };
        const close = () => {
            if (state.closed) {
                return;
            }
            state.closed = true;
            state.context.close().catch(() => {});
            if (this.liveTranscriber === state) {
                this.liveTranscriber = null;
            }
            state.resolveStop?.();
        };
        const finishCurrent = () => state.pending.then(close, close);
        const startSegment = () => {
            if (state.stopped) {
                close();
                return;
            }
            state.chunks = [];
            const recorder = new MediaRecorder(state.stream);
            state.recorder = recorder;
            recorder.ondataavailable = (event) => event.data.size && state.chunks.push(event.data);
            recorder.onstop = () => {
                const segment = new Blob(state.chunks, { type: recorder.mimeType || "audio/webm" });
                state.chunks = [];
                if (segment.size) {
                    state.pending = state.pending.then(() => state.onSegment(segment)).catch(() => {});
                }
                state.pending.then(() => {
                    if (state.stopped) {
                        close();
                    } else {
                        state.timer = browser.setTimeout(startSegment, 0);
                    }
                });
            };
            recorder.start();
            state.timer = browser.setTimeout(() => {
                if (recorder.state === "recording") {
                    recorder.stop();
                }
            }, state.segmentMs);
        };
        state.stop = () => {
            if (state.stopPromise) {
                return state.stopPromise;
            }
            state.stopped = true;
            browser.clearTimeout(state.timer);
            state.stopPromise = new Promise((resolve) => {
                state.resolveStop = resolve;
                if (state.recorder?.state === "recording") {
                    state.recorder.stop();
                } else {
                    finishCurrent();
                }
            });
            return state.stopPromise;
        };
        this.liveTranscriber = state;
        try {
            startSegment();
        } catch {
            state.stopped = true;
            close();
            return false;
        }
        return true;
    }

    stopLiveTranscription() {
        return this.liveTranscriber?.stop() || Promise.resolve();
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
                this.recordContext = null;
                this.recordDestination = null;
                const blob = new Blob(this.recordChunks, { type: recorder.mimeType || "audio/webm" });
                this.recordChunks = [];
                resolve(blob.size ? blob : null);
            };
            recorder.stop();
        });
    }
}
