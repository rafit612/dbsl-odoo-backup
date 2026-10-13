"""Screenshot of an Odoo page at a phone or desktop size, through Chrome DevTools (headless).

    venv/bin/python tools/ui_shot.py URL OUT.png [JS to run first] [width=390] [height=844]

Logs in as admin / admin on the URL's own host. The JS runs inside an async function with `sleep(ms)`;
what it returns is printed. Under 700 px wide the page is emulated as a phone. Needs `websocket-client`.
"""
import base64, json, subprocess, sys, tempfile, time, urllib.parse, urllib.request
import websocket

url, out = sys.argv[1], sys.argv[2]
steps = sys.argv[3] if len(sys.argv) > 3 else ''
width = int(sys.argv[4]) if len(sys.argv) > 4 else 390
height = int(sys.argv[5]) if len(sys.argv) > 5 else 844
base = '{0.scheme}://{0.netloc}'.format(urllib.parse.urlsplit(url))
chrome = subprocess.Popen(['google-chrome', '--headless=new', '--remote-debugging-port=9333', '--no-first-run',
                           '--user-data-dir=' + tempfile.mkdtemp(), '--disable-gpu', 'about:blank'],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(50):
        try:
            pages = json.load(urllib.request.urlopen('http://127.0.0.1:9333/json'))
            page = next(p for p in pages if p['type'] == 'page')
            break
        except Exception:
            time.sleep(0.2)
    ws = websocket.create_connection(page['webSocketDebuggerUrl'], suppress_origin=True)
    counter = [0]

    def call(method, **params):
        counter[0] += 1
        ws.send(json.dumps({'id': counter[0], 'method': method, 'params': params}))
        while True:
            message = json.loads(ws.recv())
            if message.get('id') == counter[0]:
                return message.get('result', message)

    def js(expression):
        result = call('Runtime.evaluate', expression=expression, awaitPromise=True, returnByValue=True)
        return result.get('result', {}).get('value', result.get('exceptionDetails', {}).get('exception', {}).get('description'))

    phone = width < 700
    call('Emulation.setDeviceMetricsOverride', width=width, height=height, deviceScaleFactor=2 if phone else 1, mobile=phone)
    if phone:
        call('Emulation.setUserAgentOverride', userAgent='Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 '
                                                         '(KHTML, like Gecko) Chrome/140.0 Mobile Safari/537.36')
    call('Page.enable')
    call('Page.navigate', url=base + '/web/login')
    time.sleep(3)
    js("document.querySelector('#login').value='admin';document.querySelector('#password').value='admin';"
       "document.querySelector('form').submit()")
    time.sleep(4)
    call('Page.navigate', url=url)
    time.sleep(4)
    if steps:
        print('steps:', js('(async () => { const sleep = (ms) => new Promise(r => setTimeout(r, ms)); ' + steps + ' })()'))
        time.sleep(1)
    print('overflow:', js('JSON.stringify({doc: document.documentElement.scrollWidth, win: window.innerWidth})'))
    open(out, 'wb').write(base64.b64decode(call('Page.captureScreenshot', format='png')['data']))
finally:
    chrome.kill()
