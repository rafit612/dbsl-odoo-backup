#!/usr/bin/env python3
"""Discover every report's endpoint and its parameters."""
import re, subprocess, json, urllib.parse

BASE='https://a2zbusinesssolution.org'
SALES=['customerledger','allsalesreport','teamsales','downpayrpt','bookpayrpt','agentcom',
 'allcom','withdraw','compayment','comvatrpt','screport','jdservicecharge','bookpayrep',
 'downpayrep','inspayrep','cusinstallment','salaryrpt','agwisesales','agentcusrpt',
 'cuscomdetail','comdeleted','bookpayext','teamagentcom','teambooking','teamdownpay',
 'teaminstallment','teamagentsales','teambookpayext','typewisecollection']
GL=['ledger','subledger','customerledger','supplierledger','daybook','cashbook','bankbook',
 'custypebal','salesmanwisebal']
GLI=['Acounts Receivable','Accounts Payable','Expenditure','Income']
GLS=['trialbal','plstatementbydate','balancesheet','shocusbal','shosupbal','rcptnpayment']

def get(url):
    r=subprocess.run(['curl','-s','-b','cookies.txt','-c','cookies.txt','-L','--max-time','60',url],
                     capture_output=True, text=True)
    return r.stdout

def form_of(html):
    t=re.sub(r'<script.*?</script>','',html,flags=re.S)
    a=re.search(r'<form[^>]*action="([^"]+)"', t)
    names=re.findall(r'<(?:input|select)[^>]*name="([^"]+)"', t)
    # keep declaration order, drop duplicates
    seen=[]
    for n in names:
        if n not in seen: seen.append(n)
    return (a.group(1) if a else None), seen

out={}
targets=[('salesrpt/'+r, 'sales:'+r) for r in SALES]
targets+= [('glrpt/'+r, 'gl:'+r) for r in GL]
targets+= [('glrpt/incexpledger/'+urllib.parse.quote(x), 'gl:incexp:'+x) for x in GLI]
targets+= [('glrptstatement/'+r, 'gls:'+r) for r in GLS]

for path, key in targets:
    h=get(BASE+'/'+path)
    act, names = form_of(h)
    out[key]={'page':path,'action':(act or '').replace(BASE,''),'params':names}
    print('%-34s %-46s %s' % (key, out[key]['action'], names))
json.dump(out, open('report_forms.json','w'), indent=1)
print('\nsaved report_forms.json —', len(out), 'reports')
