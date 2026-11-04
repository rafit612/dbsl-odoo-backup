import sys, json, urllib.request
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/pakistan garments/tools/rec')
import narrate
for k in ('GEMINI_API_KEY_2', 'GEMINI_API_KEY_3', 'GEMINI_API_KEY'):
    for model in ('gemini-2.5-flash-preview-tts', 'gemini-3.8-flash-tts', 'gemini-2.5-pro-preview-tts'):
        req = urllib.request.Request(
            f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',
            data=json.dumps({'contents': [{'parts': [{'text': 'Say: hello.'}]}],
                             'generationConfig': {'responseModalities': ['AUDIO'], 'speechConfig': {
                                 'voiceConfig': {'prebuiltVoiceConfig': {'voiceName': 'Charon'}}}}}).encode(),
            headers={'x-goog-api-key': narrate.KEYS.get(k, ''), 'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                print(k, model, 'OK', len(r.read()))
        except Exception as e:
            print(k, model, getattr(e, 'code', e))
