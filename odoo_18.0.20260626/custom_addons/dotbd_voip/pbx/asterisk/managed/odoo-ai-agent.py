#!/usr/bin/env python3
"""AI phone agent: connects an Asterisk call to Gemini Live.

Asterisk hands the call to this program with AudioSocket (the dialplan Odoo
generates does ``AudioSocket(<session>,127.0.0.1:9092)``). For each call it

* asks Odoo for the prepared Gemini Live session (one-use token, model,
  instructions and tools),
* streams the caller's audio to Gemini and Gemini's voice back to the caller,
* runs the tools Gemini calls (callback request, message to staff, transfer to
  a person, hang up) through Odoo,
* saves the transcript in Odoo and tells Odoo when the call ends.

Standard library only (Python 3.8+), so it runs with any system Python.
odoo-fetch.sh starts it when Odoo's configuration asks for the AI agent.
The Odoo address and token come from odoo-link.conf next to this file.

AudioSocket frames: 1 byte kind, 2 bytes big-endian length, payload.
Kinds: 0x00 hang up, 0x01 call UUID, 0x10 audio (signed 16-bit, 8 kHz mono),
0xff error.
"""
import argparse
import array
import base64
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import os
import queue
import re
import socket
import socketserver
import ssl
import struct
import sys
import threading
import time
import urllib.parse
import urllib.request
import uuid
import wave
from pathlib import Path

GEMINI_URL = ('wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.'
              'GenerativeService.BidiGenerateContentConstrained?access_token=')
USER_AGENT = 'Odoo-dotbd_voip-ai-agent/20.0'
KIND_HANGUP, KIND_UUID, KIND_AUDIO, KIND_ERROR = 0x00, 0x01, 0x10, 0xFF
FRAME_BYTES = 320           # 20 ms of 8 kHz signed 16-bit mono
SILENCE = b'\x00' * FRAME_BYTES
JITTER_START_FRAMES = 12    # 240 ms held before a sentence starts playing
JITTER_REFILL_FRAMES = 10   # 200 ms collected again after the stream stalls
SEND_EVERY = 5              # frames of caller audio per message to Gemini (100 ms)
VOICE_RMS_THRESHOLD = 450   # 8 kHz PCM RMS of a voiced frame (cancels the idle timer)
BARGE_IN_FRAMES = 15        # 300 ms of steady voice before the caller may cut the AI off
IS_LITTLE = sys.byteorder == 'little'

log = logging.getLogger('odoo-ai-agent')


# ----------------------------------------------------------------------
# Audio: 8 kHz phone audio <-> Gemini (16 kHz in, 24 kHz out)
# ----------------------------------------------------------------------

def _samples(data):
    samples = array.array('h')
    samples.frombytes(data[:len(data) - len(data) % 2])
    if not IS_LITTLE:
        samples.byteswap()
    return samples


def _bytes(samples):
    if not IS_LITTLE:
        samples = array.array('h', samples)
        samples.byteswap()
    return samples.tobytes()


def upsample_8k_to_16k(data, state):
    """Linear interpolation; ``state`` keeps the last sample between chunks."""
    samples = _samples(data)
    out = array.array('h')
    previous = state.get('last', samples[0] if samples else 0)
    for sample in samples:
        out.append((previous + sample) // 2)
        out.append(sample)
        previous = sample
    state['last'] = previous
    return _bytes(out)


def _lowpass_taps(count=21, cutoff=3400.0, rate=24000.0):
    """Windowed-sinc low-pass (Hamming), unity gain: keeps speech, removes what
    would alias when 24 kHz audio is cut down to the 8 kHz phone line."""
    import math
    middle = (count - 1) / 2.0
    taps = []
    for n in range(count):
        x = n - middle
        ideal = 2 * cutoff / rate if x == 0 else math.sin(2 * math.pi * cutoff / rate * x) / (math.pi * x)
        taps.append(ideal * (0.54 - 0.46 * math.cos(2 * math.pi * n / (count - 1))))
    total = sum(taps)
    return [tap / total for tap in taps]


LOWPASS = _lowpass_taps()


def downsample_24k_to_8k(data, state):
    """Low-pass, then keep every third sample.

    Averaging three samples (the old way) lets high sounds fold back into the
    voice band: "s" and "sh" turn harsh and the speech sounds unclear.
    """
    samples = state.get('rest', array.array('h')) + _samples(data)
    taps, width = LOWPASS, len(LOWPASS)
    out = array.array('h')
    position = 0
    last = len(samples) - width
    while position <= last:
        value = 0.0
        for index in range(width):
            value += samples[position + index] * taps[index]
        out.append(max(-32768, min(32767, int(value))))
        position += 3
    state['rest'] = samples[position:]
    return _bytes(out)


# ----------------------------------------------------------------------
# Minimal WebSocket client (RFC 6455), enough for Gemini Live
# ----------------------------------------------------------------------

class WebSocket:
    def __init__(self, url, timeout=15):
        parts = urllib.parse.urlsplit(url)
        host, port = parts.hostname, parts.port or (443 if parts.scheme == 'wss' else 80)
        raw = socket.create_connection((host, port), timeout=timeout)
        self.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=host) \
            if parts.scheme == 'wss' else raw
        self.lock = threading.Lock()
        key = base64.b64encode(os.urandom(16)).decode()
        path = parts.path + ('?' + parts.query if parts.query else '')
        self.sock.sendall((f'GET {path} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\n'
                           f'Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n'
                           f'Sec-WebSocket-Version: 13\r\nUser-Agent: {USER_AGENT}\r\n\r\n').encode())
        response = b''
        while b'\r\n\r\n' not in response:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError('WebSocket handshake closed')
            response += chunk
        head, self.buffer = response.split(b'\r\n\r\n', 1)
        if b' 101 ' not in head.split(b'\r\n', 1)[0]:
            raise ConnectionError('WebSocket handshake refused: ' + head.split(b'\r\n', 1)[0].decode(errors='replace'))
        self.sock.settimeout(None)

    def _read(self, count):
        while len(self.buffer) < count:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError('WebSocket closed')
            self.buffer += chunk
        data, self.buffer = self.buffer[:count], self.buffer[count:]
        return data

    def _send_frame(self, opcode, payload):
        header = bytearray([0x80 | opcode])
        length = len(payload)
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header += bytes([0x80 | 126]) + struct.pack('!H', length)
        else:
            header += bytes([0x80 | 127]) + struct.pack('!Q', length)
        mask = os.urandom(4)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        with self.lock:
            self.sock.sendall(bytes(header) + mask + masked)

    def send_json(self, payload):
        self._send_frame(0x1, json.dumps(payload).encode())

    def recv_json(self):
        """Next complete text/binary message as JSON, or None when closed."""
        message = b''
        while True:
            first, second = self._read(2)
            opcode, final = first & 0x0F, first & 0x80
            length = second & 0x7F
            if length == 126:
                length = struct.unpack('!H', self._read(2))[0]
            elif length == 127:
                length = struct.unpack('!Q', self._read(8))[0]
            mask = self._read(4) if second & 0x80 else None
            payload = self._read(length)
            if mask:
                payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
            if opcode == 0x8:
                # Keep Gemini's close code and reason for the log (e.g. why setup failed).
                code = struct.unpack('!H', payload[:2])[0] if len(payload) >= 2 else 0
                self.close_reason = f'{code} {payload[2:].decode("utf-8", "replace")}'.strip()
                return None
            if opcode == 0x9:
                self._send_frame(0xA, payload)
                continue
            if opcode == 0xA:
                continue
            message += payload
            if final:
                return json.loads(message.decode('utf-8'))

    def close(self):
        try:
            self._send_frame(0x8, b'')
        except OSError:
            pass
        # Shut down before closing: a thread still blocked in recv() on this
        # socket must wake up with an error, not read from whatever new socket
        # the system hands the same file descriptor to (e.g. the next HTTP
        # request to Odoo, whose reply it would swallow).
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass


# ----------------------------------------------------------------------
# Odoo
# ----------------------------------------------------------------------

class Odoo:
    def __init__(self, link_file):
        link = open(link_file, encoding='utf-8').readline().strip()
        parts = urllib.parse.urlsplit(link)
        self.base = urllib.parse.urlunsplit(parts._replace(path=parts.path.rsplit('/', 1)[0], query=''))
        self.query = parts.query

    def step(self, session_id, step, payload=None):
        url = f'{self.base}/ai-agent/{session_id}/{step}' + (f'?{self.query}' if self.query else '')
        request = urllib.request.Request(
            url, data=json.dumps(payload or {}).encode(), method='POST',
            headers={'Content-Type': 'application/json', 'User-Agent': USER_AGENT})
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode('utf-8') or '{}')


def _append_text(previous, new):
    if not new:
        return previous
    if new.startswith(previous):
        return new
    if previous.endswith(new):
        return previous
    joiner = '' if previous.endswith(' ') or new.startswith(' ') or not previous else ' '
    return previous + joiner + new


# ----------------------------------------------------------------------
# One call
# ----------------------------------------------------------------------

class Call:
    def __init__(self, conn, odoo, hold_audio=None):
        self.usage = {'prompt': 0, 'response': 0, 'total': 0}
        self.usage_model = ''
        self.conn, self.odoo = conn, odoo
        self.hold_frames = self._read_hold_audio(hold_audio)
        self.hold_index = 0
        self.session_id = None
        self.end_status = 'incomplete'
        self.end_reason = 'caller_disconnected'
        self.gemini = None
        self.out = queue.Queue()
        self.out_tail = b''         # audio bytes short of one frame, kept for the next chunk
        self.decision_reply_spoken = False
        self.final_queued = False
        self.play_stalls = 0        # times the assistant's audio ran dry mid-sentence
        self.play_late_max = 0.0    # worst lateness of a 20 ms frame, seconds
        self.caller_frames = self.caller_voice_frames = 0   # for the end-of-call audio check
        self.closing = threading.Event()   # stop everything
        self.hangup_after_audio = threading.Event()
        # Once an outbound yes/no decision is accepted, never send more caller
        # audio to Gemini. Keep the socket open only long enough to play the
        # decision acknowledgement/goodbye.
        self.outbound_decision_recorded = threading.Event()
        self.input_text, self.output_text = '', ''
        # Gemini may treat clientContent timeout instructions as caller speech.
        # Preserve the Odoo-selected opening language across the whole call.
        self.session_language = 'auto'
        self.caller_language = 'auto'
        self.terminal_closing = ''
        self.up_state, self.down_state = {}, {}
        self.write_lock = threading.Lock()
        self.threads = []
        self.gemini_ready = threading.Event()
        self.ai_audio_started = threading.Event()
        self.idle_lock = threading.Lock()
        self.idle_timer = None
        self.idle_generation = 0
        self.idle_stage = 0
        self.assistant_output_active = threading.Event()
        self.assistant_turn_complete = threading.Event()
        self.assistant_turn_complete.set()
        # Set while Odoo runs a tool: caller audio is held back and the hold
        # loop plays until the answer audio starts.
        self.tool_processing = threading.Event()
        self.output_state_lock = threading.Lock()
        # Some lines (and Asterisk Local channels) send no RTP while the caller
        # is silent; Gemini then never hears the end of speech and never
        # answers. The gap filler sends silence after 120 ms without audio.
        self.input_lock = threading.Lock()
        # While the AI speaks (interruptions allowed), caller audio is held
        # until 300 ms of steady voice: a cough or a car horn never cuts it off.
        self.barge_in_frames = deque(maxlen=BARGE_IN_FRAMES)
        self.barge_in_streak = 0
        self.barge_in_open = False
        # After a transfer tool the caller must first hear "your call is being
        # forwarded"; the tool turn itself completes before that reply.
        self.transfer_reply_pending = False
        self.transfer_reply_spoken = False
        # Gemini Live connections last about 10 minutes; the session continues on
        # a new connection with the latest resumption handle (same token).
        self.resume_handle = None
        self.live_session = None
        self.reconnecting = threading.Event()
        self.last_caller_frame = time.monotonic()
        self.input_suppress_until = 0.0
        self.voice_frame_streak = 0
        self.voice_activity_latched = False
        self.allow_interruptions = False
        self.outbound_confirmation = False

    @staticmethod
    def _read_hold_audio(path):
        """Load the prepared 8 kHz mono PCM hold loop, if configured."""
        if not path:
            return []
        try:
            with wave.open(path, 'rb') as audio:
                if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) != (1, 2, 8000):
                    log.warning('Hold audio must be 8 kHz, mono, 16-bit PCM: %s', path)
                    return []
                data = audio.readframes(audio.getnframes())
            return [data[i:i + FRAME_BYTES].ljust(FRAME_BYTES, b'\x00')
                    for i in range(0, len(data), FRAME_BYTES)]
        except (OSError, wave.Error):
            log.warning('Could not load hold audio %s', path, exc_info=True)
            return []

    # -- AudioSocket --------------------------------------------------
    def read_frame(self):
        header = self._read_exact(3)
        kind, length = header[0], struct.unpack('!H', header[1:])[0]
        return kind, self._read_exact(length) if length else b''

    def _read_exact(self, count):
        data = b''
        while len(data) < count:
            chunk = self.conn.recv(count - len(data))
            if not chunk:
                raise ConnectionError('Asterisk closed the call')
            data += chunk
        return data

    def write_frame(self, kind, payload=b''):
        with self.write_lock:
            self.conn.sendall(bytes([kind]) + struct.pack('!H', len(payload)) + payload)

    # -- flow ---------------------------------------------------------
    def run(self):
        kind, payload = self.read_frame()
        if kind != KIND_UUID or len(payload) != 16:
            log.warning('Call did not start with a UUID frame')
            return
        self.session_id = str(uuid.UUID(bytes=payload))
        log.info('Call %s: connected', self.session_id)
        # Asterisk's AudioSocket needs outbound audio while Gemini starts. Play
        # the configured hold loop until Gemini sends its first audio frame.
        self.threads = [threading.Thread(target=self.play_to_caller, daemon=True, name='player'),
                        threading.Thread(target=self.caller_to_gemini, daemon=True, name='caller'),
                        threading.Thread(target=self.fill_silent_gaps, daemon=True, name='gapfill')]
        for thread in self.threads:
            thread.start()
        try:
            session = self.odoo.step(self.session_id, 'session')
            if not session.get('token'):
                log.warning('Call %s: Odoo had no AI session', self.session_id)
                self.end_reason = 'provider_session_unavailable'
                return
            self.session_language = self._normalise_language(session.get('session_language'))
            self.outbound_confirmation = bool(session.get('outbound_confirmation'))
            if self.session_language != 'auto':
                self.caller_language = self.session_language
            for attempt in range(3):
                try:
                    self.connect_gemini(session)
                    break
                except (ConnectionError, OSError, ValueError) as error:
                    log.warning('Call %s: Live setup failed for %s (%s)',
                                self.session_id, session.get('model'), type(error).__name__)
                    if self.gemini:
                        self.gemini.close()
                        self.gemini = None
                    if attempt == 2:
                        raise
                    session = self.odoo.step(self.session_id, 'session_retry')
                    if not session.get('token'):
                        raise ConnectionError('No eligible Live model remains') from error
            self.allow_interruptions = bool(session.get('allow_interruptions', False))
            self.terminal_closing = str(session.get('terminal_closing') or '').strip()
            self.gemini_ready.set()
            reader = threading.Thread(target=self.gemini_to_caller, daemon=True, name='gemini')
            self.threads.append(reader)
            reader.start()
            self.closing.wait()
        except Exception as error:  # noqa: BLE001 - one bad call must not stop the agent
            self.end_reason = f'ai_bridge_error:{type(error).__name__}'
            log.exception('Call %s failed', self.session_id)
        finally:
            self.finish()

    def connect_gemini(self, session, resume_handle=None):
        self.live_session = session
        self.gemini = WebSocket(GEMINI_URL + urllib.parse.quote(session['token'], safe=''))
        self.gemini.sock.settimeout(12)
        config = session.get('config') or {}
        setup = {
            'model': 'models/' + session['model'].removeprefix('models/'),
            'generationConfig': {'responseModalities': ['AUDIO']},
            'systemInstruction': config.get('systemInstruction'),
            'tools': config.get('tools'),
        }
        for key in ('sessionResumption', 'inputAudioTranscription', 'outputAudioTranscription',
                    'realtimeInputConfig', 'contextWindowCompression'):
            if key in config:
                setup[key] = config[key]
        if resume_handle:
            setup['sessionResumption'] = {'handle': resume_handle}
        self.gemini.send_json({'setup': {k: v for k, v in setup.items() if v is not None}})
        while True:
            message = self.gemini.recv_json()
            if message is None:
                raise ConnectionError('Gemini closed during setup: %s'
                                      % (getattr(self.gemini, 'close_reason', '') or 'no reason given'))
            if message.get('error'):
                raise ConnectionError('Gemini rejected Live setup')
            if 'setupComplete' in message:
                break
        self.gemini.sock.settimeout(None)
        if resume_handle:
            log.info('Call %s: Gemini session resumed on a new connection', self.session_id)
            return
        opening = session.get('opening') or 'The phone call is connected now. Speak first.'
        self.gemini.send_json({'clientContent': {
            'turns': [{'role': 'user', 'parts': [{'text': opening}]}], 'turnComplete': True}})
        log.info('Call %s: Gemini %s ready', self.session_id, session['model'])
        self.usage_model = session['model'].removeprefix('models/')

    def caller_to_gemini(self):
        pending = b''
        try:
            while not self.closing.is_set():
                kind, payload = self.read_frame()
                if kind == KIND_AUDIO:
                    self.last_caller_frame = time.monotonic()
                    self.caller_frames += 1
                    if not self.gemini_ready.is_set():
                        continue
                    if self._input_suppressed():
                        pending = b''
                        self.voice_frame_streak = 0
                        self.voice_activity_latched = False
                        continue
                    caller_voice = self._caller_voice_frame(payload)
                    self.caller_voice_frames += caller_voice
                    if self.allow_interruptions and self.assistant_output_active.is_set():
                        if not self.barge_in_open:
                            self.barge_in_frames.append(payload)
                            self.barge_in_streak = self.barge_in_streak + 1 if caller_voice else 0
                            if self.barge_in_streak < BARGE_IN_FRAMES:
                                continue
                            self.barge_in_open = True
                            payload = b''.join(self.barge_in_frames)
                            self.barge_in_frames.clear()
                    elif self.barge_in_open or self.barge_in_frames:
                        self.barge_in_open = False
                        self.barge_in_streak = 0
                        self.barge_in_frames.clear()
                    # Gemini's own activity detection decides when the caller
                    # spoke (tested on real calls: the manual activityStart/End
                    # mode left the caller unheard). Local energy only cancels
                    # the no-response timer.
                    if caller_voice and not self.voice_activity_latched:
                        self.voice_frame_streak += 1
                        if self.voice_frame_streak >= 3:
                            self.cancel_idle_timeout()
                            self.voice_activity_latched = True
                    elif not caller_voice:
                        self.voice_frame_streak = 0
                        self.voice_activity_latched = False
                    pending += payload
                    if len(pending) >= FRAME_BYTES * SEND_EVERY:
                        self._send_caller_audio(pending)
                        pending = b''
                elif kind in (KIND_HANGUP, KIND_ERROR):
                    log.info('Call %s: caller hung up', self.session_id)
                    self.end_reason = 'caller_disconnected' if kind == KIND_HANGUP else 'audio_transport_error'
                    break
        except (ConnectionError, OSError):
            pass
        self.closing.set()

    def _input_suppressed(self):
        with self.output_state_lock:
            return (self.outbound_decision_recorded.is_set()
                    or self.hangup_after_audio.is_set()
                    or (not self.allow_interruptions and
                        (self.assistant_output_active.is_set()
                         or self.tool_processing.is_set()
                         or time.monotonic() < self.input_suppress_until)))

    def _send_caller_audio(self, pending):
        if not pending or not self.gemini or self.reconnecting.is_set():
            return
        with self.input_lock:
            audio = upsample_8k_to_16k(pending, self.up_state)
            try:
                self.gemini.send_json({'realtimeInput': {'audio': {
                    'data': base64.b64encode(audio).decode(), 'mimeType': 'audio/pcm;rate=16000'}}})
            except (ConnectionError, OSError):
                if not self.resume_handle:
                    raise
                # The reader thread is moving the session to a new connection.

    def _reconnect_gemini(self, why):
        """Continue the same Live session on a new connection; False if it cannot."""
        if not self.resume_handle or not self.live_session:
            return False
        self.reconnecting.set()
        try:
            old = self.gemini
            for attempt in range(2):
                try:
                    with self.input_lock:
                        self.connect_gemini(self.live_session, resume_handle=self.resume_handle)
                    log.info('Call %s: reconnected to Gemini after %s', self.session_id, why)
                    try:
                        old.close()
                    except Exception:  # noqa: BLE001 - the old connection is already gone
                        pass
                    return True
                except Exception as error:  # noqa: BLE001 - try once more, then give up
                    log.warning('Call %s: Gemini reconnect %d failed: %r', self.session_id, attempt + 1, error)
                    time.sleep(0.5)
            return False
        finally:
            self.reconnecting.clear()

    def fill_silent_gaps(self):
        gap = SILENCE * SEND_EVERY
        while not self.closing.wait(0.1):
            if (self.gemini_ready.is_set() and self.gemini
                    and time.monotonic() - self.last_caller_frame > 0.12
                    and not self._input_suppressed()):
                try:
                    self._send_caller_audio(gap)
                except (ConnectionError, OSError, ValueError):
                    return

    def cancel_idle_timeout(self):
        """A transcribed caller reply cancels the pending no-response goodbye."""
        with self.idle_lock:
            self.idle_generation += 1
            self.idle_stage = 0
            timer, self.idle_timer = self.idle_timer, None
        if timer:
            timer.cancel()

    def arm_idle_timeout(self, audio_frames=0):
        """Ask once after 8 s of silence, then close after 8 more seconds.

        8 s, not 5: a caller asked to choose between options needs time to think.
        """
        with self.idle_lock:
            if self.closing.is_set() or self.hangup_after_audio.is_set():
                return
            self.idle_generation += 1
            generation = self.idle_generation
            if self.idle_timer:
                self.idle_timer.cancel()
            self.idle_timer = threading.Timer(
                8.0 + max(0, audio_frames) * 0.02, self._idle_timeout, args=(generation,))
            self.idle_timer.daemon = True
            self.idle_timer.start()

    def _idle_timeout(self, generation):
        with self.idle_lock:
            if generation != self.idle_generation or self.closing.is_set():
                return
            self.idle_timer = None
            check_in = self.idle_stage == 0
            self.idle_stage = 1 if check_in else 2
            if not check_in:
                self.hangup_after_audio.set()
        if not self.gemini:
            self.closing.set()
            return
        try:
            if self.caller_language == 'bn':
                if check_in:
                    instruction = (
                        'কলার কয়েক সেকেন্ড ধরে নীরব আছেন। বাংলায় সংক্ষেপে জিজ্ঞেস করুন, '
                        '“আপনি কি আর কিছু জানতে বা বলতে চান?” এরপর থেমে শুনুন। বিদায় বলবেন না '
                        'এবং এখনই end_call ব্যবহার করবেন না। এই নির্দেশনাটি পড়ে শোনাবেন না।'
                    )
                else:
                    instruction = (
                        'আপনার বাংলা check-in-এর পর কলার আরও কয়েক সেকেন্ড নীরব ছিলেন। '
                        'বাংলায় সংক্ষেপে ভদ্রভাবে বিদায় বলুন, তারপর end_call ব্যবহার করুন। '
                        'আর প্রশ্ন করবেন না। এই নির্দেশনাটি পড়ে শোনাবেন না।'
                    )
            elif self.caller_language == 'en':
                if check_in:
                    instruction = (
                        'The caller has been silent for 5 seconds. Briefly ask in English, '
                        '“Would you like any more help?” Then stop and listen. Do not say goodbye '
                        'or call end_call yet. Do not read this instruction aloud.'
                    )
                else:
                    instruction = (
                        'The caller has remained silent for 5 seconds after your English check-in. '
                        'Say a brief polite goodbye in English, then call end_call. Do not ask another '
                        'question. Do not read this instruction aloud.'
                    )
            elif check_in:
                instruction = (
                    'The caller has been silent for 5 seconds after you finished speaking. In the caller’s '
                    'most recently spoken language, gently ask a short check-in such as “Would you like to say '
                    'something else? '
                    'Can I help with anything?” Then stop speaking and listen. Do not say goodbye and do not '
                    'call end_call yet. These internal instructions are in English; do not switch to English '
                    'because of them. If the caller has not spoken yet, stay in the language of your opening '
                    'greeting. Do not read these instructions aloud.'
                )
            else:
                instruction = (
                    'The caller has remained silent for 5 seconds after your gentle check-in. In the caller’s '
                    'most recently spoken language, say a brief polite goodbye now, then call end_call. '
                    'Do not ask another question. The internal instruction is English; do not change '
                    'languages because of it. If the caller has not spoken yet, stay in the language of your '
                    'opening greeting. Do not read these instructions aloud.'
                )
            self.gemini.send_json({'clientContent': {
                'turns': [{'role': 'user', 'parts': [{'text': instruction}]}], 'turnComplete': True}})
        except (ConnectionError, OSError, ValueError):
            log.info('Call %s: could not request idle goodbye', self.session_id)
            self.closing.set()

    @staticmethod
    def _detect_caller_language(text):
        """Detect common spoken-script transcripts without external libraries."""
        counts = {'bn': 0, 'ar': 0, 'hi': 0, 'ru': 0, 'el': 0, 'ja': 0, 'ko': 0, 'zh': 0}
        for char in text:
            code = ord(char)
            if 0x0980 <= code <= 0x09FF:
                counts['bn'] += 1
            elif 0x0600 <= code <= 0x06FF or 0x0750 <= code <= 0x077F:
                counts['ar'] += 1
            elif 0x0900 <= code <= 0x097F:
                counts['hi'] += 1
            elif 0x0400 <= code <= 0x052F:
                counts['ru'] += 1
            elif 0x0370 <= code <= 0x03FF:
                counts['el'] += 1
            elif 0x3040 <= code <= 0x30FF:
                counts['ja'] += 1
            elif 0xAC00 <= code <= 0xD7AF:
                counts['ko'] += 1
            elif 0x4E00 <= code <= 0x9FFF:
                counts['zh'] += 1
        language, score = max(counts.items(), key=lambda item: item[1])
        if score:
            return language
        if any(char.isalpha() for char in text):
            return 'en'
        return None

    @staticmethod
    def _normalise_language(language):
        language = str(language or 'auto').strip().lower().replace('_', '-')
        if language in ('bn-bd', 'bn-in'):
            return 'bn'
        return language.split('-', 1)[0] if language and language != 'auto' else 'auto'

    @staticmethod
    def _explicit_language_switch(text):
        """Recognize an explicit Bangla/English language request, not script guesses."""
        text = (text or '').strip().lower()
        english_terms = ('english', 'ইংরেজি', 'ইংলিশ')
        switch_terms = ('speak', 'talk', 'switch', 'kotha bolo', 'kotha bolun',
                        'kotha bolben', 'bolo', 'bolun', 'বল', 'কথা বল', 'কথা বলেন',
                        'কথা বলুন', 'কথা বলো', 'বলো', 'বলুন')
        if any(term in text for term in english_terms) and any(term in text for term in switch_terms):
            return 'en'
        bangla_terms = ('bangla', 'বাংলা')
        if any(term in text for term in bangla_terms) and (
                any(term in text for term in switch_terms) or 'bangla te bolo' in text):
            return 'bn'
        return None

    @staticmethod
    def _is_explicit_hangup_request(text):
        """Match clear hang-up commands; avoid treating 'line is cutting' as a command."""
        text = ' '.join((text or '').lower().split())
        phrases = (
            'লাইন কেটে দাও', 'লাইন কেটে দিন', 'লাইনটা কেটে দাও', 'লাইনটা কেটে দিন',
            'কল কেটে দাও', 'কল কেটে দিন', 'কলটা কেটে দাও', 'কলটা কেটে দিন',
            'ফোন কেটে দাও', 'ফোন কেটে দিন', 'ফোনটা কেটে দাও', 'ফোনটা কেটে দিন',
            'ফোন রেখে দাও', 'ফোন রেখে দিন',
            'call kete dao', 'call kete din', 'call ta kete dao', 'call ta kete din',
            'line kete dao', 'line kete din', 'line ta kete dao', 'line ta kete din',
            'hang up', 'end the call', 'disconnect the call',
        )
        return any(phrase in text for phrase in phrases)

    def _finish_on_caller_request(self):
        """Ask Gemini for one short sign-off, then close AudioSocket for dialplan Hangup."""
        if self.hangup_after_audio.is_set() or not self.gemini:
            return
        self.flush_transcript()
        self.end_status = 'completed'
        self.end_reason = 'caller_requested_hangup'
        self.hangup_after_audio.set()
        if self.caller_language == 'bn':
            instruction = (
                'The caller explicitly asked to end the call. In natural Bengali, say only a brief polite '
                'goodbye, then finish the turn. Do not ask a follow-up question, translate into Hindi, '
                'or call any more tools. Do not read this instruction aloud.'
            )
        else:
            instruction = (
                'The caller explicitly asked to end the call. Say only a brief polite goodbye in the '
                'caller’s current language, then finish the turn. Do not ask a follow-up question or call '
                'any more tools. Do not read this instruction aloud.'
            )
        try:
            self.gemini.send_json({'clientContent': {
                'turns': [{'role': 'user', 'parts': [{'text': instruction}]}], 'turnComplete': True}})
        except (ConnectionError, OSError, ValueError):
            self.closing.set()

    def gemini_to_caller(self):
        try:
            while not self.closing.is_set():
                try:
                    message = self.gemini.recv_json()
                except (ConnectionError, OSError) as error:
                    # A dropped connection shows up as a read error, not only as
                    # a clean close: resume the session instead of ending the call.
                    if not self.closing.is_set() and self._reconnect_gemini(type(error).__name__):
                        continue
                    raise
                if message is None:
                    if not self.closing.is_set() and self._reconnect_gemini('connection ended'):
                        continue
                    if not self.closing.is_set():
                        self.end_reason = 'ai_provider_stream_ended'
                    break
                resumption = message.get('sessionResumptionUpdate') or {}
                if resumption.get('resumable') and resumption.get('newHandle'):
                    self.resume_handle = resumption['newHandle']
                if message.get('goAway'):
                    # Gemini warns before closing the ~10 minute connection.
                    if self._reconnect_gemini('GoAway'):
                        continue
                provider_error = message.get('error')
                if provider_error:
                    status = provider_error.get('status') or provider_error.get('code') or 'unknown'
                    self.end_reason = f'ai_provider_error:{str(status)[:80]}'
                    log.warning('Call %s: Gemini returned provider error %s', self.session_id, status)
                    break
                usage = message.get('usageMetadata')
                if isinstance(usage, dict):
                    # Each Live turn reports its own counts (the prompt re-sends
                    # the context), so the billed amount is the sum of turns.
                    self.usage['prompt'] += int(usage.get('promptTokenCount') or 0)
                    self.usage['response'] += int(usage.get('responseTokenCount')
                                                  or usage.get('candidatesTokenCount') or 0)
                    self.usage['total'] += int(usage.get('totalTokenCount') or 0)
                function_calls = (message.get('toolCall') or {}).get('functionCalls') or []
                tool_call_message = bool(message.get('toolCall'))
                if function_calls:
                    # Hold caller/background audio and start the hold loop
                    # while Odoo looks up records or runs an action.
                    self.tool_processing.set()
                    self.cancel_idle_timeout()
                content = message.get('serverContent') or {}
                if content.get('interrupted'):
                    # Gemini can emit a stale interrupted flag around a turn
                    # boundary. Only honor barge-in when the Odoo setting allows it.
                    if self.allow_interruptions:
                        self.clear_output()
                input_text = (content.get('inputTranscription') or {}).get('text')
                if input_text and input_text.strip():
                    requested_language = self._explicit_language_switch(input_text)
                    if requested_language:
                        self.caller_language = requested_language
                    # Short Bangla replies can be auto-transcribed in a Hindi
                    # script; never let that guess unlock a Bengali session.
                    elif self.session_language != 'bn':
                        detected_language = self._detect_caller_language(input_text)
                        if detected_language:
                            self.caller_language = detected_language
                    self.cancel_idle_timeout()
                self.input_text = _append_text(self.input_text, input_text)
                if input_text and self._is_explicit_hangup_request(input_text):
                    self._finish_on_caller_request()
                    continue
                if not self.final_queued:
                    self.output_text = _append_text(self.output_text, (content.get('outputTranscription') or {}).get('text'))
                if self.terminal_closing and self.terminal_closing in self.output_text:
                    # An outbound closing is final even when Gemini forgets to
                    # issue end_call. Finish the queued speech, then hang up.
                    self.end_status = 'completed'
                    self.end_reason = 'ai_closing'
                    self.hangup_after_audio.set()
                for part in (content.get('modelTurn') or {}).get('parts') or []:
                    inline = part.get('inlineData') or {}
                    if inline.get('mimeType', '').startswith('audio/pcm') and inline.get('data'):
                        audio = downsample_24k_to_8k(base64.b64decode(inline['data']), self.down_state)
                        if audio and not self.final_queued:
                            # Queued speech wins over the hold loop: stop the
                            # music as soon as the answer begins.
                            self.tool_processing.clear()
                            if self.transfer_reply_pending:
                                self.transfer_reply_spoken = True
                            self.ai_audio_started.set()
                            if self.outbound_decision_recorded.is_set():
                                self.decision_reply_spoken = True
                            with self.output_state_lock:
                                self.assistant_output_active.set()
                                self.assistant_turn_complete.clear()
                            # Queue whole 20 ms frames only; the odd bytes wait for
                            # the next chunk. Padding them with silence here put a
                            # click into the middle of every sentence.
                            audio = self.out_tail + audio
                            whole = len(audio) - len(audio) % FRAME_BYTES
                            self.out_tail = audio[whole:]
                            for offset in range(0, whole, FRAME_BYTES):
                                self.out.put(audio[offset:offset + FRAME_BYTES])
                if content.get('turnComplete'):
                    if self.out_tail:
                        self.out.put(self.out_tail)
                        self.out_tail = b''
                    self.flush_transcript()
                    self.assistant_turn_complete.set()
                    if not function_calls:
                        # A turn that ends without new tool calls ends any hold,
                        # even when the model answered without audio.
                        self.tool_processing.clear()
                    if (self.outbound_decision_recorded.is_set()
                            and not tool_call_message and self.decision_reply_spoken):
                        # Gemini has completed its post-decision spoken reply.
                        # End the call even if it forgets the separate end_call
                        # tool, and do not reopen caller input in the meantime.
                        self.end_reason = 'outbound_decision_acknowledged'
                        self.hangup_after_audio.set()
                        log.info('Call %s: outbound decision acknowledged; closing after audio',
                                 self.session_id)
                    if self.hangup_after_audio.is_set():
                        if self.transfer_reply_pending and not self.transfer_reply_spoken:
                            continue           # wait for the spoken forwarding notice
                        if not self.final_queued:
                            self.final_queued = True   # nothing said after this is played or saved
                            self.out.put(None)         # hang up once this goodbye is played
                    elif not self.tool_processing.is_set() and not function_calls:
                        self.arm_idle_timeout(self.out.qsize())
                if function_calls:
                    # Any spoken wait preamble above is queued first; the hold
                    # loop then plays until the answer audio arrives.
                    self.run_tools(function_calls)
        except (ConnectionError, OSError, ValueError) as error:
            if not self.closing.is_set():
                self.end_reason = f'ai_provider_connection_error:{type(error).__name__}'
            log.info('Call %s: Gemini connection ended', self.session_id)
        self.closing.set()

    def play_to_caller(self):
        """Pace Gemini's voice at real time: one 20 ms frame every 20 ms."""
        next_at = time.monotonic()
        speaking = False        # the last frame sent was the assistant's voice
        buffer_until = 0.0      # collecting a small cushion until this time
        buffer_target = 0
        try:
            while not self.closing.is_set():
                try:
                    # Jitter buffer: the voice arrives over the internet in bursts.
                    # Start a sentence with ~160 ms in hand, and after a stall
                    # collect ~120 ms again, instead of chopping every word.
                    waiting = self.out.qsize()
                    streaming = not self.assistant_turn_complete.is_set()
                    if not speaking and waiting and streaming and not buffer_until:
                        buffer_until, buffer_target = time.monotonic() + 0.4, JITTER_START_FRAMES
                    if buffer_until:
                        if waiting >= buffer_target or not streaming or time.monotonic() >= buffer_until:
                            buffer_until = 0.0
                        else:
                            raise queue.Empty
                    frame = self.out.get_nowait()
                    speaking = frame is not None
                except queue.Empty:
                    if speaking and not self.assistant_turn_complete.is_set():
                        self.play_stalls += 1       # the voice stream ran dry mid-sentence
                        buffer_until, buffer_target = time.monotonic() + 0.5, JITTER_REFILL_FRAMES
                    speaking = False
                    with self.output_state_lock:
                        if (self.assistant_output_active.is_set()
                                and self.assistant_turn_complete.is_set()):
                            self.assistant_output_active.clear()
                            self.input_suppress_until = time.monotonic() + 0.25
                    if (not self.ai_audio_started.is_set() or self.tool_processing.is_set()) and self.hold_frames:
                        frame = self.hold_frames[self.hold_index]
                        self.hold_index = (self.hold_index + 1) % len(self.hold_frames)
                    else:
                        frame = SILENCE  # keeps AudioSocket's 2 s inactivity timer happy
                if frame is None:
                    for _ in range(10):          # 200 ms of silence, never a dead line
                        self.write_frame(KIND_AUDIO, SILENCE)
                        time.sleep(0.02)
                    self.closing.set()
                    break
                if len(frame) < FRAME_BYTES:
                    frame += b'\x00' * (FRAME_BYTES - len(frame))
                self.write_frame(KIND_AUDIO, frame)
                next_at += 0.02
                delay = next_at - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
                else:
                    self.play_late_max = max(self.play_late_max, -delay)
                    next_at = time.monotonic()
        except OSError:
            self.closing.set()

    def clear_output(self):
        self.out_tail = b''
        try:
            while True:
                self.out.get_nowait()
        except queue.Empty:
            pass
        with self.output_state_lock:
            self.assistant_output_active.clear()
            self.assistant_turn_complete.set()
            self.input_suppress_until = time.monotonic() + 0.1

    @staticmethod
    def _caller_voice_frame(payload):
        """Return true for a short 8 kHz PCM frame above the line-noise floor."""
        samples = array.array('h')
        samples.frombytes(payload[:len(payload) & ~1])
        if not samples:
            return False
        if sys.byteorder != 'little':
            samples.byteswap()
        rms = (sum(sample * sample for sample in samples) / len(samples)) ** 0.5
        return rms >= VOICE_RMS_THRESHOLD

    def run_tools(self, calls):
        self.flush_transcript()
        self.tool_processing.set()
        self.cancel_idle_timeout()
        responses = []
        end_call_requested = False
        for call in calls:
            name, args = call.get('name') or '', call.get('args') or {}
            try:
                result = self.odoo.step(self.session_id, 'tool', {'name': name, 'args': args})
            except Exception as error:  # noqa: BLE001 - report to Gemini, keep talking
                result = {'error': f'Odoo could not do this: {error}'}
            if name == 'end_call' and not result.get('error'):
                # The closing audio is already queued. A tool response could
                # start another model turn (another question) after goodbye.
                self.end_status = 'completed'
                self.end_reason = 'ai_goodbye'
                self.hangup_after_audio.set()
                end_call_requested = True
                break
            if name in ('transfer_to_human', 'transfer_to_external_number') and not result.get('error'):
                # Let the AI say goodbye / "connecting you", then leave the call.
                self.transfer_reply_pending = True
                self.transfer_reply_spoken = False
                threading.Timer(10, self._transfer_reply_timeout).start()
                self.end_status = 'transferred'
                self.end_reason = ('caller_requested_external_transfer'
                                   if name == 'transfer_to_external_number' else 'caller_requested_agent')
                self.hangup_after_audio.set()
            if (name == 'record_customer_decision' and not result.get('error')
                    and result.get('status') == 'recorded'):
                decision = result.get('decision')
                self.end_status = 'completed' if decision in ('confirmed', 'cancelled') else 'incomplete'
                self.end_reason = ('outbound_decision_recorded' if self.end_status == 'completed'
                                   else 'outbound_decision_needs_review')
                self.outbound_decision_recorded.set()
                # Let the assistant tell the customer what was recorded before
                # hanging up; close anyway if it stays silent.
                self.decision_reply_spoken = False
                threading.Timer(12, self._decision_reply_timeout).start()
                log.info('Call %s: outbound decision recorded (%s); waiting for final audio',
                         self.session_id, decision)
            responses.append({'id': call.get('id'), 'name': name, 'response': {'result': result}})
        if end_call_requested:
            self.tool_processing.clear()
            self.out.put(None)
        elif responses:
            self.gemini.send_json({'toolResponse': {'functionResponses': responses}})

    def _decision_reply_timeout(self):
        """End the confirmation call if the model never voices its closing line."""
        if not self.decision_reply_spoken and not self.closing.is_set():
            log.info('Call %s: no spoken closing within 12 s; ending the call', self.session_id)
            self.end_reason = 'outbound_decision_acknowledged'
            self.out.put(None)

    def _transfer_reply_timeout(self):
        """Hand over anyway if the model never voices the forwarding notice."""
        if self.transfer_reply_pending and not self.transfer_reply_spoken and not self.closing.is_set():
            log.info('Call %s: no spoken transfer notice within 10 s; transferring', self.session_id)
            self.transfer_reply_spoken = True
            self.out.put(None)

    @staticmethod
    def _clean_spoken_text(text):
        """Keep only what a phone assistant could have said.

        Gemini's output transcription occasionally appends unrelated text
        (seen on a real call: a block of LaTeX maths after a one-line reply).
        Cut the turn at maths/code markers and cap its length, so customer
        records and the order read-back check never contain it.
        """
        text = str(text or '')
        marker = re.search(r'\$|\\[a-zA-Z]+|```|\\\(|\\\[', text)
        if marker:
            text = text[:marker.start()]
            # Drop the half sentence left before the stray block.
            ends = [found.end() for found in re.finditer(r'[?!\u0964]|\.(?=\s|$)', text)]
            if ends:
                text = text[:ends[-1]]
        return text.strip()[:1500]

    def flush_transcript(self):
        turns = []
        if self.input_text.strip():
            turns.append({'speaker': 'Customer', 'text': self.input_text.strip()})
        spoken = self._clean_spoken_text(self.output_text)
        if spoken:
            turns.append({'speaker': 'AI', 'text': spoken})
        self.input_text = self.output_text = ''
        if turns:
            try:
                self.odoo.step(self.session_id, 'turns', {'turns': turns})
            except Exception as error:  # noqa: BLE001
                log.warning('Call %s: could not save transcript: %s', self.session_id, error)

    def _release_line(self):
        try:
            # Ends AudioSocket(); the dialplan then transfers or hangs up.
            self.write_frame(KIND_HANGUP)
        except OSError:
            pass
        for how in ('shutdown', 'close'):
            try:
                self.conn.shutdown(socket.SHUT_RDWR) if how == 'shutdown' else self.conn.close()
            except OSError:
                pass

    def _silence_until(self, done):
        """Keep the phone line fed while Odoo is told about a transfer."""
        try:
            while not done.wait(0.02):
                self.write_frame(KIND_AUDIO, SILENCE)
        except OSError:
            pass

    def finish(self):
        self.closing.set()
        self.cancel_idle_timeout()
        # A line left open with no audio is heard as 1-2 s of static before the
        # hang-up. Release it first; only a transfer must wait, because the
        # dialplan asks Odoo where to send the call right after AudioSocket ends.
        released = threading.Event()
        if self.end_status == 'transferred':
            threading.Thread(target=self._silence_until, args=(released,), daemon=True).start()
        else:
            try:
                self.flush_transcript()     # Odoo reads it when the dialplan reports the call
            except Exception:  # noqa: BLE001 - never delay the hang-up
                pass
            self._release_line()
            released.set()
        if self.gemini:
            self.gemini.close()
        # Stop reading from Gemini before talking to Odoo (see WebSocket.close).
        for thread in self.threads:
            if thread.name == 'gemini' and thread is not threading.current_thread():
                thread.join(timeout=2)
        self.flush_transcript()
        if self.session_id:
            try:
                self.odoo.step(self.session_id, 'end', {
                    'status': self.end_status, 'reason': self.end_reason,
                    'usage': dict(self.usage, model=self.usage_model),
                })
            except Exception as error:  # noqa: BLE001
                log.warning('Call %s: could not tell Odoo the call ended: %r', self.session_id, error)
        if not released.is_set():
            released.set()
            self._release_line()
        # No frames, or frames with no voice at all, means the caller's audio never
        # reached the PBX: one-way audio (NAT) or a codec Asterisk cannot decode.
        log.info('Call %s: finished (caller audio: %d frames, %d with voice%s; voice stream ran dry %d times, '
                 'latest frame %d ms late)', self.session_id,
                 self.caller_frames, self.caller_voice_frames,
                 '' if self.caller_voice_frames else ' - NOTHING HEARD FROM THE CALLER',
                 self.play_stalls, int(self.play_late_max * 1000))


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        Call(self.request, self.server.odoo, self.server.hold_audio).run()


class Server(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True

    def handle_error(self, request, client_address):
        # nohup sends stderr to /dev/null, so log here instead of the
        # default traceback.print_exc() or every failure goes silent.
        log.exception('Unhandled error serving %s', client_address)


class DirectoryHandler(BaseHTTPRequestHandler):
    """Local-only, privacy-minimal lookup for the tenant's cached caller names."""
    def do_GET(self):
        if urllib.parse.urlsplit(self.path).path != '/lookup':
            self.send_error(404)
            return
        values = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        number = values.get('number', [''])[0]
        digits = ''.join(character for character in number if character.isdigit())
        name = ''
        if len(digits) >= 8:
            try:
                payload = json.loads(Path(self.server.contacts_file).read_text(encoding='utf-8'))
                name = str((payload.get('contacts') or {}).get(digits[-8:], ''))[:120]
            except (OSError, ValueError, AttributeError):
                name = ''
        body = name.encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', 'text/plain; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        # Caller numbers/names must never enter the service log.
        return


class DirectoryServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--port', type=int, default=9092)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--link', default=os.path.join(here, 'odoo-link.conf'),
                        help='file with the Configuration Link from Odoo')
    parser.add_argument('--log', default=os.path.join(here, 'odoo-ai-agent.log'))
    parser.add_argument('--hold-audio', default=None,
                        help='8 kHz mono 16-bit PCM WAV to play until the AI speaks')
    parser.add_argument('--contacts-file', default=None,
                        help='Tenant-isolated JSON cache containing caller names and phone suffixes')
    parser.add_argument('--directory-port', type=int, default=0,
                        help='Local-only HTTP port for cached caller-name lookup')
    args = parser.parse_args()
    logging.basicConfig(filename=args.log, level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(message)s')
    server = Server((args.host, args.port), Handler)
    server.odoo = Odoo(args.link)
    server.hold_audio = args.hold_audio
    if args.contacts_file and args.directory_port:
        directory = DirectoryServer(('127.0.0.1', args.directory_port), DirectoryHandler)
        directory.contacts_file = args.contacts_file
        threading.Thread(target=directory.serve_forever, name='caller-directory', daemon=True).start()
        log.info('Tenant caller-name directory listening on 127.0.0.1:%s', args.directory_port)
    log.info('AI phone agent listening on %s:%s', args.host, args.port)
    server.serve_forever()


if __name__ == '__main__':
    main()
