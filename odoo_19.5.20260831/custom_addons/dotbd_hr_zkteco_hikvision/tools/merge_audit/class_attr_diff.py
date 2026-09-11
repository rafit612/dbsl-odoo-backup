import ast, os
import os
BASE=os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')) + os.sep
TGT='dotbd_hr_zkteco_hikvision'
def consts(path):
    """class-level plain assignments (not fields.*) per model"""
    try: src=open(path,encoding='utf-8-sig').read()
    except Exception: return {}
    try: tree=ast.parse(src)
    except Exception: return {}
    out={}
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef): continue
        nm=None
        for st in node.body:
            if isinstance(st, ast.Assign) and getattr(st.targets[0],'id','') in ('_name','_inherit'):
                if isinstance(st.value, ast.Constant): nm=st.value.value
        if not nm: continue
        s=out.setdefault(nm,set())
        for st in node.body:
            if isinstance(st, ast.Assign):
                for t in st.targets:
                    if not isinstance(t, ast.Name): continue
                    v=st.value
                    isfield = (isinstance(v, ast.Call) and isinstance(v.func, ast.Attribute)
                               and isinstance(v.func.value, ast.Name) and v.func.value.id=='fields')
                    if not isfield and not t.id.startswith('__'):
                        s.add(t.id)
    return out
def collect(mod):
    agg={}
    for root,_,files in os.walk(BASE+mod):
        if '__pycache__' in root or '/tests' in root or '/migrations' in root: continue
        for fn in files:
            if fn.endswith('.py'):
                for m,c in consts(os.path.join(root,fn)).items():
                    agg.setdefault(m,set()).update(c)
    return agg
tgt=collect(TGT)
for src in ['dotbd_hr_zk_attendance_suite','dotbd_hr_hikvision_attendance_suite']:
    print(f"\n##### {src}")
    for model,c in sorted(collect(src).items()):
        miss=sorted(c - tgt.get(model,set()))
        if miss: print(f"  {model}: {miss}")
