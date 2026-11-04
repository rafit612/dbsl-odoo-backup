"""Voice for the Crescent recordings: Microsoft neural voice through edge-tts (no key, clean clip endings).

Patches the shared narrate module in place, so rec.Human.sub() picks it up; the garment
tooling itself is not modified. Gemini TTS was dropped: its clips end in a loud noise.
"""
import asyncio, subprocess, sys, time

import narrate

VOICE = 'en-US-AndrewNeural'
EDGE_PY = '/home/odoo-dbsl/Downloads/odoo/client_crescent_syndicate/tools_venv/bin/python'
SYNTH = ("import asyncio, edge_tts, sys; asyncio.run(edge_tts.Communicate(sys.argv[1], sys.argv[3], rate='+4%')"
         ".save(sys.argv[2]))")


def _edge(text, path):
    for attempt in range(5):
        if subprocess.run([EDGE_PY, '-c', SYNTH, text, path, VOICE]).returncode == 0:
            return
        time.sleep(5)
    raise RuntimeError('edge-tts failed: ' + text)


narrate._eleven = _edge
narrate.VOICE = 'edge-' + VOICE
narrate.SPOKEN += [('Sr. No.', 'serial number')]
