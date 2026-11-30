"""Record a window (or screen) on GNOME Wayland through the xdg-desktop-portal
ScreenCast API, into an mp4. The first run shows GNOME's picker (choose the
Edge window); the choice is remembered (restore token) for later runs.

    python3 portal_record.py out.mp4      # stops when the file out.mp4.stop appears
"""
import os
import sys
import time

import gi
gi.require_version('Gst', '1.0')
from gi.repository import Gio, GLib, Gst  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
TOKEN = os.path.join(HERE, '.portal_restore_token')
OUT = os.path.abspath(sys.argv[1])
STOP = OUT + '.stop'
READY = OUT + '.ready'

Gst.init(None)
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
sender = bus.get_unique_name()[1:].replace('.', '_')
portal = Gio.DBusProxy.new_sync(bus, 0, None, 'org.freedesktop.portal.Desktop', '/org/freedesktop/portal/desktop',
                                'org.freedesktop.portal.ScreenCast', None)
loop = GLib.MainLoop()
state = {}
counter = [0]


def request(method, args, handler):
    counter[0] += 1
    token = 'dbsl%d' % counter[0]
    path = '/org/freedesktop/portal/desktop/request/%s/%s' % (sender, token)

    def on_response(_conn, _sender, _path, _iface, _signal, params):
        code, results = params.unpack()
        if code != 0:
            print('portal refused (%s) at %s' % (code, method), flush=True)
            loop.quit()
            return
        handler(results)
    bus.signal_subscribe('org.freedesktop.portal.Desktop', 'org.freedesktop.portal.Request', 'Response', path,
                         None, 0, on_response)
    options = args[-1]
    options['handle_token'] = GLib.Variant('s', token)
    portal.call_sync(method, GLib.Variant(*build(method, args)), 0, -1, None)


def build(method, args):
    if method == 'CreateSession':
        return ('(a{sv})', (args[0],))
    if method == 'SelectSources':
        return ('(oa{sv})', (args[0], args[1]))
    return ('(osa{sv})', (args[0], '', args[1]))


def created(results):
    state['session'] = results['session_handle']
    options = {'types': GLib.Variant('u', 1 | 2), 'cursor_mode': GLib.Variant('u', 2),
               'persist_mode': GLib.Variant('u', 2)}
    if os.path.exists(TOKEN):
        options['restore_token'] = GLib.Variant('s', open(TOKEN).read().strip())
    request('SelectSources', [state['session'], options], selected)


def selected(_results):
    request('Start', [state['session'], {}], started)


def started(results):
    if 'restore_token' in results:
        open(TOKEN, 'w').write(results['restore_token'])
    node = results['streams'][0][0]
    fd_list = portal.call_with_unix_fd_list_sync('OpenPipeWireRemote', GLib.Variant('(oa{sv})', (state['session'], {})),
                                                 0, -1, None, None)
    fd = fd_list[1].get(0)
    pipeline = Gst.parse_launch(
        'pipewiresrc fd=%d path=%d do-timestamp=true keepalive-time=1000 ! videorate ! video/x-raw,framerate=25/1 ! '
        'videoconvert ! x264enc speed-preset=veryfast tune=zerolatency bitrate=8000 ! h264parse ! '
        'mp4mux name=mux ! filesink location=%s' % (fd, node, OUT))
    state['pipeline'] = pipeline
    pipeline.set_state(Gst.State.PLAYING)
    open(READY, 'w').write(str(time.time()))
    print('recording', OUT, flush=True)
    GLib.timeout_add(200, check_stop)


def check_stop():
    if os.path.exists(STOP):
        pipeline = state['pipeline']
        pipeline.send_event(Gst.Event.new_eos())
        pipeline.get_bus().timed_pop_filtered(10 * Gst.SECOND, Gst.MessageType.EOS)
        pipeline.set_state(Gst.State.NULL)
        os.remove(STOP)
        print('saved', OUT, flush=True)
        loop.quit()
        return False
    return True


for stale in (STOP, READY):
    if os.path.exists(stale):
        os.remove(stale)
request('CreateSession', [{'session_handle_token': GLib.Variant('s', 'dbslsession')}], created)
loop.run()
