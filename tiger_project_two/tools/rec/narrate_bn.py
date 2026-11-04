"""Bangla voice for the Tiger recordings: edge-tts bn-BD (no key, clean ends). Patches narrate.clip, so rec.Human.sub()
speaks each subtitle. The subtitle is shown as written; SPOKEN rewrites what the voice should say differently."""
import hashlib, os, subprocess, sys

REC = '/home/odoo-dbsl/Downloads/odoo/pakistan garments/tools/rec'
sys.path.insert(0, REC)
import narrate  # noqa: E402

VOICE = 'bn-BD-PradeepNeural'
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tts_bn')
os.makedirs(CACHE, exist_ok=True)
SPOKEN = [('Store/OUT/00001', 'স্টোর আউট ওয়ান'), ('Store/OUT/00002', 'স্টোর আউট টু'),
          ('LC-0925-077', 'এল সি জিরো নাইন টু ফাইভ, জিরো সেভেন সেভেন'), ('Lots / Coils', 'লটস কয়েলস'),
          ('Or Type the Lot / LC Number', 'অর টাইপ দ্য লট অর এল সি নাম্বার'), ('LC', 'এল সি'),
          ('Lot Generator', 'লট জেনারেটর'), ('Validate', 'ভ্যালিডেট'), ('Use these lots', 'ইউজ দিজ লটস'),
          ('Done', 'ডান'), ('lot', 'লট'), ('Lot', 'লট')]


def spoken(text):
    for written, said in SPOKEN:
        text = text.replace(written, said)
    return text


def clip(text):
    said = spoken(text)
    path = os.path.join(CACHE, hashlib.sha1((VOICE + said).encode()).hexdigest()[:16] + '.mp3')
    if not os.path.exists(path):
        # the command line, not the library: the recorder already runs an event loop
        for attempt in range(4):  # the service drops a request now and then
            done = subprocess.run([os.path.join(REC, 'wenv', 'bin', 'edge-tts'), '--voice', VOICE, '--rate=-4%',
                                   '--text', said, '--write-media', path], capture_output=True, text=True)
            if done.returncode == 0 and os.path.exists(path) and os.path.getsize(path) > 1000:
                break
            print('edge-tts retry', attempt + 1, done.stderr[-200:])
            import time; time.sleep(3)
        else:
            raise RuntimeError('edge-tts failed: %s' % said[:60])
    return path, narrate.duration(path)


narrate.clip = clip


if __name__ == '__main__':  # make every clip of a script before recording it
    for text in narrate.subtitles(sys.argv[1]):
        print('%5.1fs  %s' % (clip(text)[1], text[:70]))
