#!/usr/bin/env python3
"""Pull the GL ledger one account at a time — the application has no "all
accounts" mode, so 227 requests is the only way to get the whole ledger.

Each account's rows are appended to one CSV with the account code and
description carried on every line, so the result is a single flat ledger that
can be grouped and summed like the Odoo one.
"""
import csv, html, os, re, subprocess, sys

BASE='https://a2zbusinesssolution.org'
FROM, TO = '01/01/2015', '01/09/2026'
OUT='reports/gl__ledger_all_accounts.csv'

sys.path.insert(0, '../tools')

def accounts():
    """Account codes from the extracted chart, A2Z's own company only."""
    seen=[]
    with open('../out/glchart.csv', newline='', encoding='utf-8', errors='replace') as fh:
        for r in csv.DictReader(fh):
            if r.get('bizid') and r['bizid'] != '100':
                continue
            code=(r.get('xacc') or '').strip()
            desc=(r.get('xdesc') or '').strip()
            if code and (code, desc) not in seen:
                seen.append((code, desc))
    return seen

def post(acc, desc):
    cmd=['curl','-s','-b','cookies.txt','-c','cookies.txt','--max-time','300',
         BASE+'/glrpt/showledger',
         '--data-urlencode','xfdate='+FROM, '--data-urlencode','xtdate='+TO,
         '--data-urlencode','xacc='+acc, '--data-urlencode','xaccdesc='+desc,
         '--data-urlencode','xsite=']
    return subprocess.run(cmd, capture_output=True, text=True).stdout

def to_rows(page):
    out=[]
    for tr in re.findall(r'<tr[^>]*>(.*?)</tr>', page, re.S|re.I):
        cells=re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', tr, re.S|re.I)
        if not cells: continue
        clean=[]
        for c in cells:
            c=re.sub(r'<br\s*/?>',' ',c,flags=re.I)
            c=re.sub(r'<[^>]+>','',c)
            clean.append(html.unescape(c).replace('\xa0',' ').strip())
        if any(clean): out.append(clean)
    return out

def main():
    accs=accounts()
    print('accounts to sweep:', len(accs))
    written=0; empty=0; header=None
    with open(OUT,'w',newline='',encoding='utf-8') as fh:
        w=csv.writer(fh)
        for i,(acc,desc) in enumerate(accs,1):
            rows=to_rows(post(acc,desc))
            data=[r for r in rows if len(r)>2]
            if not data:
                empty+=1
            else:
                if header is None:
                    header=['Account','Description']+data[0]
                    w.writerow(header)
                for r in data[1:]:
                    w.writerow([acc,desc]+r)
                    written+=1
            if i%25==0:
                print('  %3d/%d  %s rows so far' % (i,len(accs),'{:,}'.format(written)), flush=True)
    print('accounts with no movement:', empty)
    print('ledger rows written      :', '{:,}'.format(written))
    print('->', OUT)

if __name__=='__main__':
    main()
