"""Cleans the Gemini TTS clips before they go on the video.

Every Gemini clip carries a click in its first 20 ms and a loud burst (-6 dB, about 0.1-0.3 s) after the last word, and 0.3 s of near-silence
before the first word. This keeps only the speech: a short lead-in, the words, a short natural tail, with 20 ms / 90 ms fades.
Cleaned copies go to tts_clean/ (the originals in tts_cache/ are never changed). Patches narrate.clip so rec.Human.sub() uses them.
"""
import array, math, os, subprocess, wave

import narrate

HERE = os.path.dirname(os.path.abspath(__file__))
CLEAN = os.path.join(HERE, 'tts_clean')
os.makedirs(CLEAN, exist_ok=True)
SR = 44100
FR = SR // 100  # 10 ms frames


def _load(path):
    tmp = os.path.join(CLEAN, '_tmp.wav')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', path, '-ac', '1', '-ar', str(SR), tmp], check=True)
    w = wave.open(tmp)
    x = array.array('h'); x.frombytes(w.readframes(w.getnframes()))
    w.close()
    return [v / 32768 for v in x]


def _db(x):
    n = len(x) // FR
    return [20 * math.log10(math.sqrt(sum(v * v for v in x[i * FR:(i + 1) * FR]) / FR) + 1e-7) for i in range(n)]


def bounds(x):
    """(start, end) sample range of the speech; ignores the head click and the tail burst."""
    db = _db(x)
    n = len(db)
    end = n
    # tail burst: loud run to the end that follows a quiet frame, within the last 1.2 s
    for b in range(max(3, n - 120), n):
        if db[b - 2] < -45 and all(v > -20 for v in db[b:]):   # one frame of ramp-up between the quiet and the burst
            end = b - 2
            break
    voiced = [i for i in range(3, end) if db[i] > -40]  # frames 0-2 hold the click
    if not voiced:
        return 0, len(x)
    first, last = voiced[0], voiced[-1]
    start = max(first - 12, 3) * FR
    stop = min(last + 15, end) * FR
    return start, min(stop, len(x))


def cleaned(path):
    out = os.path.join(CLEAN, os.path.basename(path)[:-4] + '.mp3')
    if os.path.exists(out):
        return out
    x = _load(path)
    a, b = bounds(x)
    seg = x[a:b]
    k = min(int(0.02 * SR), len(seg) // 2)
    for i in range(k): seg[i] *= i / k
    k = min(int(0.09 * SR), len(seg) // 2)
    for i in range(k): seg[-1 - i] *= i / k
    wav = out[:-4] + '.wav'
    w = wave.open(wav, 'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes(array.array('h', [int(max(-1, min(1, v)) * 32767) for v in seg]).tobytes()); w.close()
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', wav, '-af', 'highpass=f=70', '-b:a', '160k', out], check=True)
    os.remove(wav)
    return out


_orig_clip = narrate.clip


def clip(text):
    path, _ = _orig_clip(text)
    out = cleaned(path)
    return out, narrate.duration(out)


narrate.clip = clip

if __name__ == '__main__':
    import glob
    for p in sorted(glob.glob(os.path.join(narrate.CACHE, '*.mp3'))):
        x = _load(p); a, b = bounds(x)
        o = cleaned(p)
        print('%s  %.2fs -> %.2fs  (head cut %.2f, tail cut %.2f)' % (os.path.basename(p), len(x) / SR, narrate.duration(o), a / SR, (len(x) - b) / SR))
