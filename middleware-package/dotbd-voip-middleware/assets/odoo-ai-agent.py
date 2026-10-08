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
import json
import logging
import os
import queue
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

GEMINI_URL = ('wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.'
              'GenerativeService.BidiGenerateContentConstrained?access_token=')
USER_AGENT = 'Odoo-dotbd_voip-ai-agent/20.0'
KIND_HANGUP, KIND_UUID, KIND_AUDIO, KIND_ERROR = 0x00, 0x01, 0x10, 0xFF
FRAME_BYTES = 320           # 20 ms of 8 kHz signed 16-bit mono
SILENCE = b'\x00' * FRAME_BYTES
SEND_EVERY = 5              # frames of caller audio per message to Gemini (100 ms)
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


def downsample_24k_to_8k(data, state):
    """Average each group of three samples (a simple low-pass)."""
    samples = state.get('rest', array.array('h')) + _samples(data)
    usable = len(samples) - len(samples) % 3
    out = array.array('h', ((samples[i] + samples[i + 1] + samples[i + 2]) // 3
                            for i in range(0, usable, 3)))
    state['rest'] = samples[usable:]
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
        self.conn, self.odoo = conn, odoo
        self.hold_frames = self._read_hold_audio(hold_audio)
        self.hold_index = 0
        self.session_id = None
        self.gemini = None
        self.out = queue.Queue()
        self.closing = threading.Event()   # stop everything
        self.hangup_after_audio = threading.Event()
        self.input_text, self.output_text = '', ''
        # Gemini may treat clientContent timeout instructions as caller speech.
        # Remember the caller's detected script so those control turns stay in
        # the language already used on the call.
        self.caller_language = 'auto'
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
        self.output_state_lock = threading.Lock()
        self.input_suppress_until = 0.0
        self.voice_frame_streak = 0
        self.voice_activity_latched = False
        self.allow_interruptions = False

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
                        threading.Thread(target=self.caller_to_gemini, daemon=True, name='caller')]
        for thread in self.threads:
            thread.start()
        try:
            session = self.odoo.step(self.session_id, 'session')
            if not session.get('token'):
                log.warning('Call %s: Odoo had no AI session', self.session_id)
                return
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
            self.gemini_ready.set()
            reader = threading.Thread(target=self.gemini_to_caller, daemon=True, name='gemini')
            self.threads.append(reader)
            reader.start()
            self.closing.wait()
        except Exception:  # noqa: BLE001 - one bad call must not stop the agent
            log.exception('Call %s failed', self.session_id)
        finally:
            self.finish()

    def connect_gemini(self, session):
        self.gemini = WebSocket(GEMINI_URL + urllib.parse.quote(session['token'], safe=''))
        self.gemini.sock.settimeout(12)
        config = session.get('config') or {}
        setup = {
            'model': 'models/' + session['model'].removeprefix('models/'),
            'generationConfig': {'responseModalities': ['AUDIO']},
            'systemInstruction': config.get('systemInstruction'),
            'tools': config.get('tools'),
        }
        for key in ('sessionResumption', 'inputAudioTranscription', 'outputAudioTranscription'):
            if key in config:
                setup[key] = config[key]
        self.gemini.send_json({'setup': {k: v for k, v in setup.items() if v is not None}})
        while True:
            message = self.gemini.recv_json()
            if message is None:
                raise ConnectionError('Gemini closed during setup')
            if message.get('error'):
                raise ConnectionError('Gemini rejected Live setup')
            if 'setupComplete' in message:
                break
        self.gemini.sock.settimeout(None)
        opening = session.get('opening') or 'The phone call is connected now. Speak first.'
        self.gemini.send_json({'clientContent': {
            'turns': [{'role': 'user', 'parts': [{'text': opening}]}], 'turnComplete': True}})
        log.info('Call %s: Gemini %s ready', self.session_id, session['model'])

    def caller_to_gemini(self):
        pending = b''
        try:
            while not self.closing.is_set():
                kind, payload = self.read_frame()
                if kind == KIND_AUDIO:
                    if not self.gemini_ready.is_set():
                        continue
                    with self.output_state_lock:
                        suppress_input = (not self.allow_interruptions and
                                          (self.assistant_output_active.is_set()
                                           or time.monotonic() < self.input_suppress_until))
                    if suppress_input:
                        pending = b''
                        self.voice_frame_streak = 0
                        self.voice_activity_latched = False
                        continue
                    caller_voice = self._caller_voice_frame(payload)
                    if caller_voice and not self.voice_activity_latched:
                        self.voice_frame_streak += 1
                        if self.voice_frame_streak >= 3:
                            self.cancel_idle_timeout()
                            self.voice_activity_latched = True
                    else:
                        self.voice_frame_streak = 0
                        if not caller_voice:
                            self.voice_activity_latched = False
                    pending += payload
                    if len(pending) >= FRAME_BYTES * SEND_EVERY:
                        audio = upsample_8k_to_16k(pending, self.up_state)
                        pending = b''
                        self.gemini.send_json({'realtimeInput': {'audio': {
                            'data': base64.b64encode(audio).decode(), 'mimeType': 'audio/pcm;rate=16000'}}})
                elif kind in (KIND_HANGUP, KIND_ERROR):
                    log.info('Call %s: caller hung up', self.session_id)
                    break
        except (ConnectionError, OSError):
            pass
        self.closing.set()

    def cancel_idle_timeout(self):
        """A transcribed caller reply cancels the pending no-response goodbye."""
        with self.idle_lock:
            self.idle_generation += 1
            self.idle_stage = 0
            timer, self.idle_timer = self.idle_timer, None
        if timer:
            timer.cancel()

    def arm_idle_timeout(self, audio_frames=0):
        """Ask once after 5 s of silence, then close after 5 more seconds."""
        with self.idle_lock:
            if self.closing.is_set() or self.hangup_after_audio.is_set():
                return
            self.idle_generation += 1
            generation = self.idle_generation
            if self.idle_timer:
                self.idle_timer.cancel()
            self.idle_timer = threading.Timer(
                5.0 + max(0, audio_frames) * 0.02, self._idle_timeout, args=(generation,))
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
                        'কলার ৫ সেকেন্ড ধরে নীরব আছেন। বাংলায় সংক্ষেপে জিজ্ঞেস করুন, '
                        '“আপনি কি আর কিছু জানতে বা বলতে চান?” এরপর থেমে শুনুন। বিদায় বলবেন না '
                        'এবং এখনই end_call ব্যবহার করবেন না। এই নির্দেশনাটি পড়ে শোনাবেন না।'
                    )
                else:
                    instruction = (
                        'আপনার বাংলা check-in-এর পর কলার আরও ৫ সেকেন্ড নীরব ছিলেন। '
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

    def gemini_to_caller(self):
        try:
            while not self.closing.is_set():
                message = self.gemini.recv_json()
                if message is None:
                    break
                if message.get('toolCall'):
                    self.run_tools(message['toolCall'].get('functionCalls') or [])
                content = message.get('serverContent') or {}
                if content.get('interrupted'):
                    self.clear_output()
                input_text = (content.get('inputTranscription') or {}).get('text')
                if input_text and input_text.strip():
                    detected_language = self._detect_caller_language(input_text)
                    if detected_language:
                        self.caller_language = detected_language
                    self.cancel_idle_timeout()
                self.input_text = _append_text(self.input_text, input_text)
                self.output_text = _append_text(self.output_text, (content.get('outputTranscription') or {}).get('text'))
                for part in (content.get('modelTurn') or {}).get('parts') or []:
                    inline = part.get('inlineData') or {}
                    if inline.get('mimeType', '').startswith('audio/pcm') and inline.get('data'):
                        audio = downsample_24k_to_8k(base64.b64decode(inline['data']), self.down_state)
                        if audio:
                            self.ai_audio_started.set()
                            with self.output_state_lock:
                                self.assistant_output_active.set()
                                self.assistant_turn_complete.clear()
                            for offset in range(0, len(audio), FRAME_BYTES):
                                self.out.put(audio[offset:offset + FRAME_BYTES])
                if content.get('turnComplete'):
                    self.flush_transcript()
                    self.assistant_turn_complete.set()
                    if self.hangup_after_audio.is_set():
                        self.out.put(None)     # hang up once this goodbye is played
                    else:
                        self.arm_idle_timeout(self.out.qsize())
        except (ConnectionError, OSError, ValueError):
            log.info('Call %s: Gemini connection ended', self.session_id)
        self.closing.set()

    def play_to_caller(self):
        """Pace Gemini's voice at real time: one 20 ms frame every 20 ms."""
        next_at = time.monotonic()
        try:
            while not self.closing.is_set():
                try:
                    frame = self.out.get_nowait()
                except queue.Empty:
                    with self.output_state_lock:
                        if (self.assistant_output_active.is_set()
                                and self.assistant_turn_complete.is_set()):
                            self.assistant_output_active.clear()
                            self.input_suppress_until = time.monotonic() + 0.25
                    if not self.ai_audio_started.is_set() and self.hold_frames:
                        frame = self.hold_frames[self.hold_index]
                        self.hold_index = (self.hold_index + 1) % len(self.hold_frames)
                    else:
                        frame = SILENCE  # keeps AudioSocket's 2 s inactivity timer happy
                if frame is None:
                    time.sleep(0.3)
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
                    next_at = time.monotonic()
        except OSError:
            self.closing.set()

    def clear_output(self):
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
        """Return true for a short 8 kHz PCM frame with voice-level energy."""
        samples = array.array('h')
        samples.frombytes(payload[:len(payload) & ~1])
        if not samples:
            return False
        if sys.byteorder != 'little':
            samples.byteswap()
        rms = (sum(sample * sample for sample in samples) / len(samples)) ** 0.5
        return rms >= 450

    def run_tools(self, calls):
        self.flush_transcript()
        responses = []
        for call in calls:
            name, args = call.get('name') or '', call.get('args') or {}
            try:
                result = self.odoo.step(self.session_id, 'tool', {'name': name, 'args': args})
            except Exception as error:  # noqa: BLE001 - report to Gemini, keep talking
                result = {'error': f'Odoo could not do this: {error}'}
            if name in ('end_call', 'transfer_to_human') and not result.get('error'):
                # Let the AI say goodbye / "connecting you", then leave the call.
                self.hangup_after_audio.set()
            responses.append({'id': call.get('id'), 'name': name, 'response': {'result': result}})
        if responses:
            self.gemini.send_json({'toolResponse': {'functionResponses': responses}})

    def flush_transcript(self):
        turns = []
        if self.input_text.strip():
            turns.append({'speaker': 'Customer', 'text': self.input_text.strip()})
        if self.output_text.strip():
            turns.append({'speaker': 'AI', 'text': self.output_text.strip()})
        self.input_text = self.output_text = ''
        if turns:
            try:
                self.odoo.step(self.session_id, 'turns', {'turns': turns})
            except Exception as error:  # noqa: BLE001
                log.warning('Call %s: could not save transcript: %s', self.session_id, error)

    def finish(self):
        self.closing.set()
        self.cancel_idle_timeout()
        if self.gemini:
            self.gemini.close()
        # Stop reading from Gemini before talking to Odoo (see WebSocket.close).
        for thread in self.threads:
            if thread.name == 'gemini' and thread is not threading.current_thread():
                thread.join(timeout=2)
        self.flush_transcript()
        if self.session_id:
            try:
                self.odoo.step(self.session_id, 'end')
            except Exception as error:  # noqa: BLE001
                log.warning('Call %s: could not tell Odoo the call ended: %r', self.session_id, error)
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
        log.info('Call %s: finished', self.session_id)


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
    args = parser.parse_args()
    logging.basicConfig(filename=args.log, level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(message)s')
    server = Server((args.host, args.port), Handler)
    server.odoo = Odoo(args.link)
    server.hold_audio = args.hold_audio
    log.info('AI phone agent listening on %s:%s', args.host, args.port)
    server.serve_forever()


if __name__ == '__main__':
    main()
