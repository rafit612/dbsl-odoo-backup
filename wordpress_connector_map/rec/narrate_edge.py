"""edge-tts voice (en-US-AndrewNeural, no key) for the shared narrate module —
same patch approach as client_crescent_syndicate's narrate_cs.py, pointed at
this folder's own venv (rec/tvenv)."""
import os, subprocess, time

import narrate

HERE = os.path.dirname(os.path.abspath(__file__))
VOICE = 'en-US-AndrewNeural'
EDGE_PY = os.path.join(HERE, 'tvenv', 'bin', 'python')
SYNTH = ("import asyncio, edge_tts, sys; asyncio.run(edge_tts.Communicate(sys.argv[1], sys.argv[3], rate='+4%')"
         ".save(sys.argv[2]))")


def _edge(text, path):
    for _attempt in range(5):
        if subprocess.run([EDGE_PY, '-c', SYNTH, text, path, VOICE]).returncode == 0:
            return
        time.sleep(5)
    raise RuntimeError('edge-tts failed: ' + text)


narrate._eleven = _edge
narrate.VOICE = 'edge-' + VOICE
narrate.SPOKEN += [
    ('WooCommerce', 'Woo Commerce'), ('COD', 'cash on delivery'), ('SKU', 'S K U'), ('×', ' times '),
]
