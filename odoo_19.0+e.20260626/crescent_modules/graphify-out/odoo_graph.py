"""Odoo-aware extractor: module/model/xmlid/route links for the Crescent custom modules.
Complements graphify's AST pass (py/js) with xml, csv, css/scss, html, md/txt and cross-module links."""
import ast, csv, json, os, re, sys, collections
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2])
AST = json.loads(Path(sys.argv[3]).read_text())

mods = sorted(d.name for d in ROOT.iterdir() if (d / '__manifest__.py').exists())
MODSET = set(mods)
nodes, edges = {}, []
ecount = collections.Counter()

def node(id_, label, ft, sf, loc='L1', **kw):
    if id_ not in nodes:
        nodes[id_] = dict(id=id_, label=label, file_type=ft, source_file=sf, source_location=loc, _origin='odoo', **kw)
    return id_

def edge(s, t, rel, conf='EXTRACTED', sf='', loc='', ctx=''):
    if s == t:
        return
    key = (s, t, rel)
    if key in ecount:
        ecount[key] += 1
        return
    ecount[key] += 1
    edges.append(dict(source=s, target=t, relation=rel, confidence=conf, source_file=sf, source_location=loc,
                      context=ctx, weight=1.0, _origin='odoo'))

# AST file-node lookup (py/js)
ast_file = {}
for n in AST['nodes']:
    if n.get('source_location') == 'L1' and n['label'] == os.path.basename(n['source_file']):
        ast_file[n['source_file']] = n['id']

def modnode(m):
    return node('mod:' + m, m, 'concept', f'{m}/__manifest__.py', kind='module', module=m)

def corenode(m):
    return node('core:' + m, m + ' (Odoo core)', 'concept', '', kind='core_module')

def modelnode(name):
    return node('model:' + name, name, 'concept', '', kind='model')

# ---------- pass 1: manifests, model ownership ----------
manifest = {}
for m in mods:
    manifest[m] = ast.literal_eval((ROOT / m / '__manifest__.py').read_text())
    modnode(m)

defined = collections.defaultdict(set)   # model -> modules with _name
extended = collections.defaultdict(set)  # model -> modules with _inherit
pyinfo = {}                              # file -> info
def strs(v):
    if isinstance(v, ast.Constant) and isinstance(v.value, str): return [v.value]
    if isinstance(v, (ast.List, ast.Tuple)): return [e.value for e in v.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
    return []

for m in mods:
    for f in (ROOT / m).rglob('*.py'):
        if '__pycache__' in f.parts: continue
        rel = str(f.relative_to(ROOT))
        try: tree = ast.parse(f.read_text(errors='ignore'))
        except Exception: continue
        info = dict(defines=[], inherits=[], uses=[], rels=[], refs=[], routes=[])
        for c in ast.walk(tree):
            if isinstance(c, ast.ClassDef):
                nm, inh, inhs = [], [], []
                for s in c.body:
                    if isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name):
                        t = s.targets[0].id
                        if t == '_name': nm = strs(s.value)
                        elif t == '_inherit': inh = strs(s.value)
                        elif t == '_inherits' and isinstance(s.value, ast.Dict):
                            inhs = [k.value for k in s.value.keys if isinstance(k, ast.Constant)]
                for n_ in nm: info['defines'].append((n_, c.lineno)); defined[n_].add(m)
                for i_ in inh + inhs:
                    if i_ not in nm: info['inherits'].append((i_, c.lineno)); extended[i_].add(m)
                    elif i_ in nm and len(nm) == 1: pass
                if inh and not nm:
                    pass
            elif isinstance(c, ast.Subscript):
                v = c.value
                if isinstance(v, ast.Attribute) and v.attr == 'env' or (isinstance(v, ast.Name) and v.id == 'env'):
                    sl = c.slice
                    if isinstance(sl, ast.Constant) and isinstance(sl.value, str):
                        info['uses'].append((sl.value, c.lineno))
            elif isinstance(c, ast.Call):
                fn = c.func
                if isinstance(fn, ast.Attribute):
                    if fn.attr in ('Many2one', 'One2many', 'Many2many') and c.args and isinstance(c.args[0], ast.Constant) and isinstance(c.args[0].value, str):
                        info['rels'].append((c.args[0].value, c.lineno))
                    elif fn.attr == 'ref' and c.args and isinstance(c.args[0], ast.Constant) and isinstance(c.args[0].value, str) and '.' in c.args[0].value:
                        info['refs'].append((c.args[0].value, c.lineno))
                    elif fn.attr == 'route':
                        for a in c.args[:1]:
                            for r in strs(a): info['routes'].append((r, c.lineno))
                for kw in c.keywords:
                    if kw.arg == 'comodel_name' and isinstance(kw.value, ast.Constant): info['rels'].append((kw.value.value, c.lineno))
        pyinfo[rel] = info

all_custom_models = set(defined)

def owner_mod(model):
    if model in defined: return sorted(defined[model])[0]
    return None

def model_for(name, sf, loc):
    mn = modelnode(name)
    return mn

# ---------- pass 2: module / file nodes and edges ----------
IMG = {'.png', '.jpg', '.jpeg', '.gif', '.svg', '.ico', '.webp'}
SKIP = {'.pyc', '.zip', '.bak', '.log', '.out', '.po', '.pdf'}
imgcount = collections.Counter()
for m in mods:
    mn = modnode(m)
    man = manifest[m]
    nodes[mn]['label'] = m
    nodes[mn]['name'] = man.get('name'); nodes[mn]['version'] = man.get('version')
    for d in man.get('depends', []):
        if d in MODSET: edge(mn, modnode(d), 'depends_on', 'EXTRACTED', f'{m}/__manifest__.py', 'depends')
        else: edge(mn, corenode(d), 'depends_on', 'EXTRACTED', f'{m}/__manifest__.py', 'depends')
    asset_of = {}
    for bundle, items in (man.get('assets') or {}).items():
        b = node('bundle:' + bundle, bundle, 'concept', '', kind='asset_bundle')
        edge(mn, b, 'adds_to_bundle', 'EXTRACTED', f'{m}/__manifest__.py', 'assets')
        for it in items:
            if isinstance(it, str): asset_of[it] = bundle
    for f in sorted((ROOT / m).rglob('*')):
        if not f.is_file() or '__pycache__' in f.parts or 'graphify-out' in f.parts: continue
        rel = str(f.relative_to(ROOT)); ext = f.suffix.lower()
        if ext in SKIP: continue
        if ext in IMG:
            imgcount[m] += 1; continue
        if ext in ('.py', '.js'):
            fid = ast_file.get(rel)
            if not fid: fid = node('f:' + rel, f.name, 'code', rel)
        else:
            ft = 'document' if ext in ('.md', '.txt', '.html') else 'code'
            fid = node('f:' + rel, f.name, ft, rel, ext=ext)
        edge(mn, fid, 'contains', 'EXTRACTED', rel)
        if ext == '.py' and rel in pyinfo:
            info = pyinfo[rel]
            for nm, ln in info['defines']:
                edge(fid, modelnode(nm), 'defines_model', 'EXTRACTED', rel, f'L{ln}')
            for nm, ln in info['inherits']:
                edge(fid, modelnode(nm), 'extends_model', 'EXTRACTED', rel, f'L{ln}')
            for nm, ln in info['uses']:
                edge(fid, modelnode(nm), 'uses_model', 'EXTRACTED', rel, f'L{ln}')
            for nm, ln in info['rels']:
                edge(fid, modelnode(nm), 'relates_to_model', 'EXTRACTED', rel, f'L{ln}')
            for xr, ln in info['refs']:
                mm = xr.split('.')[0]
                if mm in MODSET and mm != m: edge(fid, modnode(mm), 'references_xmlid', 'EXTRACTED', rel, f'L{ln}', xr)
                elif mm not in MODSET: pass
            for rt, ln in info['routes']:
                edge(fid, node('route:' + rt, rt, 'concept', '', kind='route'), 'serves_route', 'EXTRACTED', rel, f'L{ln}')
        if ext == '.js':
            txt = f.read_text(errors='ignore')
            for mm in set(re.findall(r'@([a-z0-9_]+)/', txt)):
                if mm in MODSET and mm != m: edge(fid, modnode(mm), 'imports_module', 'EXTRACTED', rel, '', '@' + mm)
            for rt in set(re.findall(r'''["'](/[a-zA-Z0-9_/\-]{3,})["']''', txt)):
                edge(fid, node('route:' + rt, rt, 'concept', '', kind='route'), 'calls_route', 'INFERRED', rel)
            for nm in set(re.findall(r'''["']([a-z_]+(?:\.[a-z_0-9]+)+)["']''', txt)):
                if nm in all_custom_models or nm in extended: edge(fid, modelnode(nm), 'uses_model', 'INFERRED', rel, '', nm)
            if rel in asset_of or any(rel in (x if isinstance(x, str) else '') for x in sum([v for v in (man.get('assets') or {}).values()], [])):
                pass
        if ext in ('.css', '.scss'):
            txt = f.read_text(errors='ignore')
        # assets list file membership
        for bundle, items in (man.get('assets') or {}).items():
            for it in items:
                if isinstance(it, str) and (it.strip('/') .endswith(rel.split('/', 1)[1]) or it.endswith(rel.split('/', 1)[1])) :
                    edge(fid, node('bundle:' + bundle, bundle, 'concept', '', kind='asset_bundle'), 'in_bundle', 'EXTRACTED', rel)
        # data files from manifest
        if rel.split('/', 1)[1] in man.get('data', []) + man.get('demo', []):
            edge(mn, fid, 'loads_data', 'EXTRACTED', f'{m}/__manifest__.py')
        # ---------------- XML ----------------
        if ext == '.xml':
            txt = f.read_text(errors='ignore')
            # xmlid refs to other custom modules
            for mm, xid in set(re.findall(r'["\'\s,(]((?:[a-z0-9_]+))\.([a-zA-Z0-9_]+)(?=["\'\s,)])', txt)):
                pass
            for mm in set(re.findall(r'(?:ref|inherit_id|parent|action|groups|t-call|template|binding_model_id|[a-z_]*menu[a-z_]*)=["\']([^"\']+)["\']', txt)):
                for part in re.split(r'[,\s]+', mm):
                    if '.' in part and part.split('.')[0] in MODSET and part.split('.')[0] != m:
                        edge(fid, modnode(part.split('.')[0]), 'references_xmlid', 'EXTRACTED', rel, '', part)
                    elif '.' in part and not part.startswith('%') and '/' not in part:
                        cm = part.split('.')[0]
                        if cm in ('hr', 'hr_attendance', 'hr_payroll', 'hr_holidays', 'account', 'base', 'fleet', 'project', 'sale', 'purchase', 'stock', 'mail', 'web', 'website', 'portal', 'maintenance', 'repair', 'crm', 'calendar', 'hr_timesheet', 'sale_management', 'uom', 'product', 'hr_recruitment', 'hr_contract', 'hr_work_entry', 'resource', 'base_setup', 'analytic', 'utm', 'contacts'):
                            edge(fid, corenode(cm), 'references_xmlid', 'EXTRACTED', rel, '', part)
            for mname in set(re.findall(r'<field name="(?:model|res_model|model_id)"[^>]*>\s*([a-z_]+(?:\.[a-z_0-9]+)+)\s*</field>', txt)):
                edge(fid, modelnode(mname), 'view_or_action_for_model', 'EXTRACTED', rel, '', mname)
            for mname in set(re.findall(r'(?:model|res_model|binding_model_id)=["\']([a-z_]+(?:\.[a-z_0-9]+)+)["\']', txt)):
                edge(fid, modelnode(mname), 'view_or_action_for_model', 'EXTRACTED', rel, '', mname)
            for mname in set(re.findall(r'ref="model_([a-z0-9_]+)"', txt)):
                pass
            for rt in set(re.findall(r'''(?:href|action)=["'](/[a-zA-Z0-9_/\-<>:]{3,})''', txt)):
                edge(fid, node('route:' + rt, rt, 'concept', '', kind='route'), 'links_route', 'INFERRED', rel)
            for tc in set(re.findall(r't-call="([a-z0-9_]+)\.', txt)):
                if tc in MODSET and tc != m: edge(fid, modnode(tc), 'calls_template', 'EXTRACTED', rel, '', tc)
                elif tc not in MODSET and tc != m: edge(fid, corenode(tc), 'calls_template', 'EXTRACTED', rel, '', tc)
        # ---------------- CSV ----------------
        if ext == '.csv':
            try:
                rows = list(csv.DictReader(open(f, newline='', encoding='utf-8', errors='ignore')))
            except Exception:
                rows = []
            for r in rows:
                mid = (r.get('model_id:id') or r.get('model_id/id') or '').strip()
                if mid.startswith('model_') or '.model_' in mid:
                    nm = mid.split('model_', 1)[1].replace('_', '.') if 'model_' in mid else ''
                    # best-effort resolve against known models
                    cand = [x for x in (set(defined) | set(extended)) if x.replace('.', '_') == mid.split('model_', 1)[1]]
                    if cand: edge(fid, modelnode(cand[0]), 'access_rules_for_model', 'EXTRACTED', rel, '', mid)
                g = (r.get('group_id:id') or r.get('group_id/id') or '').strip()
                if '.' in g:
                    gm = g.split('.')[0]
                    if gm in MODSET and gm != m: edge(fid, modnode(gm), 'references_xmlid', 'EXTRACTED', rel, '', g)
        # ---------------- HTML / MD / TXT: mentions of other modules ----------------
        if ext in ('.md', '.txt', '.html'):
            txt = f.read_text(errors='ignore')
            for mm in MODSET:
                if mm != m and mm in txt: edge(fid, modnode(mm), 'mentions', 'INFERRED', rel)

for m, c in imgcount.items():
    iid = node('assets:' + m, f'images/static assets ({c} files)', 'image', f'{m}/static', count=c)
    edge(modnode(m), iid, 'contains', 'EXTRACTED', f'{m}/static')

# model ownership edges: custom module defines/extends; core owner
for mname in list(nodes):
    if not mname.startswith('model:'): continue
    name = mname[6:]
    for m in defined.get(name, []):
        nodes[mname]['owner'] = m
    if name not in defined:
        nodes[mname]['label'] = name + ' (core)'
        nodes[mname]['kind'] = 'core_model'

# ---------- module-level aggregated links ----------
fileowner = {}
for e in edges:
    if e['relation'] == 'contains' and e['source'].startswith('mod:'):
        fileowner[e['target']] = e['source'][4:]
for n in AST['nodes']:
    sf = n.get('source_file', '')
    if sf.split('/')[0] in MODSET: fileowner.setdefault(n['id'], sf.split('/')[0])
links = collections.defaultdict(lambda: collections.defaultdict(lambda: collections.Counter()))
for e in edges:
    s, t = e['source'], e['target']
    sm = fileowner.get(s) or (s[4:] if s.startswith('mod:') else None)
    if not sm: continue
    rel = e['relation']
    if rel in ('extends_model', 'uses_model', 'relates_to_model', 'defines_model', 'view_or_action_for_model', 'access_rules_for_model') and t.startswith('model:'):
        name = t[6:]
        om = owner_mod(name)
        if om and om != sm:
            links[sm][om][rel] += 1
    elif rel in ('references_xmlid', 'imports_module', 'calls_template') and t.startswith('mod:'):
        tm = t[4:]
        if tm != sm: links[sm][tm][rel] += 1
    elif rel == 'depends_on' and t.startswith('mod:'):
        links[sm][t[4:]]['depends_on'] += 1

MIXINS = {'mail.thread','mail.thread.cc','mail.activity.mixin','portal.mixin','utm.mixin','mail.thread.blacklist','rating.mixin','image.mixin'}
shared = {}
for name in set(extended) | set(defined):
    if name in MIXINS: continue
    ms = sorted(extended.get(name, set()) | defined.get(name, set()))
    if len(ms) < 2: continue
    shared[name] = ms
    for a in ms:
        for b in ms:
            if a != b: links[a][b]['shares_model:' + name] += 1

# module-level edges added to graph
for sm, tg in links.items():
    for tm, cnt in tg.items():
        tot = sum(cnt.values())
        edges.append(dict(source='mod:' + sm, target='mod:' + tm, relation='linked_to', confidence='EXTRACTED',
                          source_file=f'{sm}/__manifest__.py', source_location='', context=', '.join(f'{k}={v}' for k, v in cnt.items()),
                          weight=float(min(10, 1 + tot ** 0.5)), _origin='odoo'))

json.dump(dict(nodes=list(nodes.values()), edges=edges, hyperedges=[], input_tokens=0, output_tokens=0), open(OUT, 'w'), ensure_ascii=False, indent=1)
agg = {sm: {tm: dict(c) for tm, c in tg.items()} for sm, tg in links.items()}
json.dump(dict(shared_models=shared, links=agg, defined={k: sorted(v) for k, v in defined.items()}, extended={k: sorted(v) for k, v in extended.items()},
               images=dict(imgcount)), open(str(OUT).replace('.json', '_links.json'), 'w'), indent=1)
print('odoo nodes', len(nodes), 'edges', len(edges), 'module links', sum(len(v) for v in links.values()))
