import sys, time, os
from google import genai
from google.genai import types
keys = sys.stdin.read().split()
P='This is a WhatsApp voice note (Urdu or English) from a client about an Odoo 19 system. Give the exact transcript in Roman script, then a full English translation. Do not invent anything.'
for f in ('v1','v2','v3','v0'):
    out = f+'.txt'
    if os.path.exists(out): continue
    done = False
    for attempt in range(12):
        for k in keys:
            for m in ('gemini-3.8-flash','gemini-3.1-pro-preview'):
                try:
                    c=genai.Client(api_key=k,http_options=types.HttpOptions(timeout=70000))
                    r=c.models.generate_content(model=m,contents=[types.Part.from_bytes(data=open(f+'.ogg','rb').read(),mime_type='audio/ogg'),P])
                    open(out,'w').write(r.text); print('ok',f,m,flush=True); done=True; break
                except Exception as e:
                    print('err',f,m,str(e)[:40],flush=True)
            if done: break
        if done: break
        time.sleep(30)
print('END',flush=True)
