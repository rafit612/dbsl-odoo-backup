"""Segments of the Shopify videos.

    seg.py durations "line 1" "line 2"         → voice length of each caption (s)
    seg.py edge raw.mp4 log.json out.mp4       → crop Edge's tab / address bars,
                                                 put each caption's voice at its time
    seg.py join out.mp4 seg1.mp4 seg2.mp4 …    → one video
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/wordpress_connector_map/rec')
import narrate_edge  # noqa: F401,E402
import narrate  # noqa: E402

TOP = 117          # Edge: tab strip + address bar + favourites bar, in recorded pixels


def durations(lines):
    return [round(narrate.clip(line)[1], 2) for line in lines]


def edge(raw, log_path, out):
    log = json.load(open(log_path))
    start = float(open(raw + '.ready').read())
    inputs, mixes = ['-i', raw], []
    for n, item in enumerate(e for e in log if e['text']):
        path, _secs = narrate.clip(item['text'])
        offset = max(0, int((item['t'] / 1000.0 - start) * 1000))
        inputs += ['-i', path]
        mixes.append('[%d:a]adelay=%d|%d[a%d]' % (n + 1, offset, offset, n))
    count = len(mixes)
    graph = ['[0:v]crop=1920:%d:0:%d,scale=1920:-2,pad=1920:1080:0:(oh-ih)/2:color=black,fps=25[v]' % (1080 - TOP, TOP)]
    graph += mixes
    if count:
        graph.append('%samix=inputs=%d:normalize=0:duration=longest[a]' % (''.join('[a%d]' % i for i in range(count)), count))
    cmd = ['ffmpeg', '-y', '-v', 'error'] + inputs + ['-filter_complex', ';'.join(graph), '-map', '[v]']
    cmd += ['-map', '[a]'] if count else ['-f', 'lavfi', '-i', 'anullsrc', '-shortest']
    cmd += ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-ar', '44100',
            '-shortest', out]
    subprocess.run(cmd, check=True)
    print('segment', out)


def scenes(raw, scenes_path, out):
    """Cut each scene [t0, t1] out of the Edge recording (the waits between
    scenes go), crop the browser bars, and lay its voice at its start."""
    import tempfile
    start = float(open(raw + '.ready').read())
    items = json.load(open(scenes_path))
    with tempfile.TemporaryDirectory() as tmp:
        parts = []
        for n, item in enumerate(items):
            a = max(0.0, item['t0'] / 1000.0 - start - 0.25)
            b = item['t1'] / 1000.0 - start + 0.25
            voice, secs = narrate.clip(item['text'])
            length = max(b - a, secs + 0.6)
            part = os.path.join(tmp, 'p%02d.mp4' % n)
            subprocess.run(['ffmpeg', '-y', '-v', 'error', '-ss', '%.3f' % a, '-t', '%.3f' % (b - a), '-i', raw,
                            '-i', voice, '-filter_complex',
                            '[0:v]crop=1920:%d:0:%d,scale=1920:-2,pad=1920:1080:0:(oh-ih)/2:color=black,fps=25,'
                            'tpad=stop_mode=clone:stop_duration=%.2f[v];[1:a]adelay=250|250,apad[a]'
                            % (1080 - TOP, TOP, max(0, length - (b - a))),
                            '-map', '[v]', '-map', '[a]', '-t', '%.3f' % length,
                            '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p',
                            '-c:a', 'aac', '-ar', '44100', '-ac', '2', part], check=True)
            parts.append(part)
        join(out, parts)


def join(out, parts):
    inputs, chains = [], []
    for n, part in enumerate(parts):
        inputs += ['-i', part]
        chains.append('[%d:v]scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,'
                      'fps=25,setsar=1[v%d];[%d:a]aresample=44100,aformat=channel_layouts=stereo[a%d]' % (n, n, n, n))
    graph = ';'.join(chains) + ';' + ''.join('[v%d][a%d]' % (n, n) for n in range(len(parts))) + \
        'concat=n=%d:v=1:a=1[v][a]' % len(parts)
    subprocess.run(['ffmpeg', '-y', '-v', 'error'] + inputs + ['-filter_complex', graph, '-map', '[v]', '-map', '[a]',
                    '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p', '-c:a', 'aac',
                    '-movflags', '+faststart', out], check=True)
    secs = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', out],
                          capture_output=True, text=True).stdout.strip()
    print('saved %s %ss' % (out, secs.split('.')[0]))


if __name__ == '__main__':
    command = sys.argv[1]
    if command == 'durations':
        print(json.dumps(durations(sys.argv[2:])))
    elif command == 'edge':
        edge(*sys.argv[2:5])
    elif command == 'scenes':
        scenes(*sys.argv[2:5])
    elif command == 'join':
        join(sys.argv[2], sys.argv[3:])
