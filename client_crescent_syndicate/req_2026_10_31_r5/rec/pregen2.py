import ast, os, sys
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/pakistan garments/tools/rec')
sys.path.insert(0, '.'); sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/client_crescent_syndicate/req_2026_10_30/rec')
import narrate_cs, narrate
tree = ast.parse(open('video2.py').read())
texts = list(narrate.subtitles('video2.py'))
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
