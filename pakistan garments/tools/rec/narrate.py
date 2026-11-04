"""Voice-over for the recordings: one ElevenLabs clip per subtitle, placed on the video at the time it showed.

Keys live in ~/.config/gp_rec/keys (never in a repository). Gemini TTS is the backup voice.
"""
import ast, base64, hashlib, json, os, subprocess, sys, urllib.request, wave

KEYS = dict(l.strip().split('=', 1) for l in open(os.path.expanduser('~/.config/gp_rec/keys')) if '=' in l)
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tts_cache')
VOICE = 'JBFqnCBsd6RMkjVDRZzb'      # George: calm, natural English
os.makedirs(CACHE, exist_ok=True)


def duration(path):
    return float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
                                capture_output=True, text=True, check=True).stdout)


def _eleven(text, path):
    req = urllib.request.Request(
        f'https://api.elevenlabs.io/v1/text-to-speech/{VOICE}?output_format=mp3_44100_128',
        data=json.dumps({'text': text, 'model_id': 'eleven_multilingual_v2',
                         'voice_settings': {'stability': 0.5, 'similarity_boost': 0.75, 'style': 0.15}}).encode(),
        headers={'xi-api-key': KEYS['ELEVENLABS_API_KEY'], 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=120) as resp:
        open(path, 'wb').write(resp.read())


def _gemini(text, path):
    req = urllib.request.Request(
        'https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent',
        data=json.dumps({'contents': [{'parts': [{'text': 'Say in a calm, friendly voice: ' + text}]}],
                         'generationConfig': {'responseModalities': ['AUDIO'], 'speechConfig': {
                             'voiceConfig': {'prebuiltVoiceConfig': {'voiceName': 'Charon'}}}}}).encode(),
        headers={'x-goog-api-key': KEYS['GEMINI_API_KEY'], 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.load(resp)
    pcm = base64.b64decode(data['candidates'][0]['content']['parts'][0]['inlineData']['data'])
    wav = path[:-4] + '.wav'
    with wave.open(wav, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', wav, '-ar', '44100', path], check=True)


SPOKEN = [  # the subtitle stays as written; the voice reads it the way a person would say it
    ('PO #', 'P.O. number'), ('Carton 0001', 'Carton one'), ('Bags 011 to 016', 'Bags eleven to sixteen'),
    ('S 4, M 8, L 8, XL 4', 'small 4, medium 8, large 8, extra large 4'), ('Black L', 'Black, size large'),
    ('4, 8, 8, 4', '4, 8, 8 and 4'), (' - or ', ', or '), ('BOM', 'B.O.M.'), ('PDF', 'P.D.F.'),
]


def spoken(text):
    for written, said in SPOKEN:
        text = text.replace(written, said)
    return text


def clip(text):
    """(path, seconds) of the spoken `text`, made once and cached."""
    said = spoken(text)
    path = os.path.join(CACHE, hashlib.sha1((VOICE + said).encode()).hexdigest()[:16] + '.mp3')
    first = os.path.join(CACHE, hashlib.sha1((VOICE + text).encode()).hexdigest()[:16] + '.mp3')
    if not os.path.exists(path) and os.path.exists(first):
        path = first            # an earlier take of the written line, same voice
    text = said
    if not os.path.exists(path):
        try:
            _eleven(text, path)
        except Exception as error:   # noqa: BLE001 - fall back to the second voice
            print('ElevenLabs failed (%s), Gemini instead' % error)
            _gemini(text, path)
    return path, duration(path)


def subtitles(script):
    """Every literal passed to h.sub() in a recording script."""
    tree = ast.parse(open(script).read())
    return [node.args[0].value for node in ast.walk(tree)
            if isinstance(node, ast.Call) and getattr(node.func, 'attr', '') == 'sub'
            and node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value]


def mix(video, events, out, trim):
    """Put each (seconds, clip) on the video's sound track; `trim` is what was cut from the start."""
    inputs, filters = ['-i', video], []
    for i, (at, path) in enumerate(events, 1):
        inputs += ['-i', path]
        ms = max(int((at - trim) * 1000), 0)
        filters.append(f'[{i}:a]adelay={ms}|{ms},volume=1.0[a{i}]')
    labels = ''.join(f'[a{i}]' for i in range(1, len(events) + 1))
    filters.append(f'{labels}amix=inputs={len(events)}:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[aout]')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', *inputs, '-filter_complex', ';'.join(filters),
                    '-map', '0:v', '-map', '[aout]', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k',
                    '-shortest', out], check=True)


if __name__ == '__main__':
    texts = subtitles(sys.argv[1])
    total = 0.0
    for text in texts:
        path, secs = clip(text)
        total += secs
        print('%5.1fs  %s' % (secs, text))
    print('%d clips, %.0f s of speech' % (len(texts), total))
