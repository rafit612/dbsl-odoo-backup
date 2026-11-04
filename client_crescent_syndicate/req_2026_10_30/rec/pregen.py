import ast, os, sys
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/pakistan garments/tools/rec')
sys.path.insert(0, '.')
import narrate_cs, narrate
tree = ast.parse(open('video_30oct.py').read())
texts = list(narrate.subtitles('video_30oct.py'))
for node in ast.walk(tree):
    if isinstance(node, ast.Call) and getattr(node.func, 'id', '') in ('show_sheet', 'show_pdf'):
        for a in node.args:
            if isinstance(a, ast.Constant) and isinstance(a.value, str) and a.value.endswith('.') and ' ' in a.value:
                texts.append(a.value)
total = 0
for t in dict.fromkeys(texts):
    p, secs = narrate.clip(t)
    total += secs
    print('%5.1fs %s' % (secs, t), flush=True)
print('DONE %d clips %.0fs' % (len(set(texts)), total), flush=True)
