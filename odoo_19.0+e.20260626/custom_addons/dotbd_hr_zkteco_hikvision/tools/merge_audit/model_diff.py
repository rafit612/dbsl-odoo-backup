import ast, os, sys
import os
BASE=os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')) + os.sep
SRCS=['dotbd_hr_zk_attendance_suite','dotbd_hr_hikvision_attendance_suite']
TGT='dotbd_hr_zkteco_hikvision'

def parse(path):
    """{model: (fields, methods)} for one file."""
    try:
        tree=ast.parse(open(path,encoding='utf-8-sig').read())
    except Exception as e:
        return {}
    out={}
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef): continue
        nm=None
        for st in node.body:
            if isinstance(st, ast.Assign) and getattr(st.targets[0],'id','') in ('_name','_inherit'):
                if isinstance(st.value, ast.Constant): nm=st.value.value
        if not nm: continue
        f,m=out.setdefault(nm,(set(),set()))
        for st in node.body:
            if isinstance(st, ast.Assign) and isinstance(st.value, ast.Call):
                fn=st.value.func
                if isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name) and fn.value.id=='fields':
                    for t in st.targets:
                        if isinstance(t, ast.Name): f.add(t.id)
            if isinstance(st,(ast.FunctionDef, ast.AsyncFunctionDef)): m.add(st.name)
    return out

def collect(module):
    agg={}
    for root,_,files in os.walk(BASE+module):
        if '__pycache__' in root or '/tests' in root or '/migrations' in root: continue
        for fn in files:
            if not fn.endswith('.py'): continue
            for model,(f,m) in parse(os.path.join(root,fn)).items():
                af,am=agg.setdefault(model,(set(),set()))
                af|=f; am|=m
    return agg

tgt=collect(TGT)
for src in SRCS:
    a=collect(src)
    print(f"\n########## {src} vs merged")
    for model in sorted(a):
        f,m=a[model]
        tf,tm=tgt.get(model,(set(),set()))
        if model not in tgt:
            print(f"  MODEL MISSING ENTIRELY: {model} ({len(f)} fields, {len(m)} methods)")
            continue
        mf=sorted(f-tf); mm=sorted(m-tm)
        if mf or mm:
            print(f"  {model}:")
            if mf: print(f"     fields  missing: {mf}")
            if mm: print(f"     methods missing: {mm}")
