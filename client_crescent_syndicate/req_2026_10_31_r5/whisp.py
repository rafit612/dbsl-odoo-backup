import subprocess, numpy as np
from faster_whisper import WhisperModel
m = WhisperModel('medium', device='cpu', compute_type='int8')
for f in ('v1','v2','v3','v0'):
    pcm = subprocess.run(['ffmpeg','-v','error','-i',f+'.ogg','-f','s16le','-ac','1','-ar','16000','-'],capture_output=True).stdout
    a = np.frombuffer(pcm, np.int16).astype(np.float32)/32768
    segs, info = m.transcribe(a, language='ur', vad_filter=False, initial_prompt='Odoo, job card, analytic account, purchase order, purchase request, yard, report, employee')
    t = ' '.join(s.text for s in segs)
    open(f+'.whisper.txt','w').write(t); print(f, t, flush=True)
print('DONE', flush=True)
