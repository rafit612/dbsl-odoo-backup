#!/usr/bin/env python3
"""Copy the Shopify connector modules from the Odoo 19 tree to the Odoo 20
tree and re-apply what differs in Odoo 20:

* access rights and record rules live in one security/ir.access.csv
  (ir.model.access + ir.rule were merged); the XML keeps only the groups;
* versions 20.0.*.
"""
import csv
import io
import os
import re
import shutil
import xml.etree.ElementTree as ET

BASE = '/home/odoo-dbsl/Downloads/odoo'
SRC, DST = BASE + '/odoo_19.0.20260626/custom_addons', BASE + '/odoo_20.0.20260920/custom_addons'
MODULES = sorted(m for m in os.listdir(SRC) if m.startswith('dotbd_shopify_') or m == 'dotbd_ecommerce_hub')


def model_name(xmlid):
    ref = xmlid.split('.')[-1]
    return ref[len('model_'):].replace('_', '.') if ref.startswith('model_') else ref


def fix_model(name):
    # model_dotbd_shopify_queue_line -> dotbd.shopify.queue.line is ambiguous for underscores
    # inside a model name: map back the known ones.
    known = {'dotbd.shopify.tax.map': 'dotbd.shopify.tax.map', 'dotbd.shopify.payment.map': 'dotbd.shopify.payment.map',
             'dotbd.shopify.metafield.map': 'dotbd.shopify.metafield.map',
             'dotbd.shopify.warehouse.rule': 'dotbd.shopify.warehouse.rule',
             'dotbd.shopify.import.wizard': 'dotbd.shopify.import.wizard',
             'dotbd.shopify.profit.report': 'dotbd.shopify.profit.report',
             'dotbd.shopify.queue.line': 'dotbd.shopify.queue.line'}
    return known.get(name, name)


def port_security(module, path):
    sec = os.path.join(path, 'security')
    rows = [['id', 'name', 'model_id', 'group_id/id', 'operation', 'domain']]
    acl = os.path.join(sec, 'ir.model.access.csv')
    if os.path.exists(acl):
        for row in csv.DictReader(open(acl)):
            ops = ''.join(letter for letter, key in (('c', 'perm_create'), ('r', 'perm_read'),
                                                     ('u', 'perm_write'), ('d', 'perm_unlink')) if row[key] == '1')
            group = row['group_id:id']
            if group and '.' not in group:
                group = '%s.%s' % (module, group)
            rows.append([row['id'], row['name'], fix_model(model_name(row['model_id:id'])), group, ops, ''])
        os.remove(acl)
    for xml in [f for f in os.listdir(sec) if f.endswith('.xml')]:
        xml_path = os.path.join(sec, xml)
        text = open(xml_path).read()
        root = ET.fromstring(text)
        for rec in root.findall('record'):
            if rec.get('model') != 'ir.rule':
                continue
            fields = {f.get('name'): f for f in rec.findall('field')}
            rows.append([rec.get('id'), fields['name'].text, fix_model(model_name(fields['model_id'].get('ref'))),
                         '', 'crud', fields['domain_force'].text])
        kept = re.sub(r'\s*<record id="[^"]+" model="ir.rule">.*?</record>', '', text, flags=re.S)
        if '<record' in kept:
            open(xml_path, 'w').write(kept)
        else:
            os.remove(xml_path)
    out = io.StringIO()
    csv.writer(out, lineterminator='\n').writerows(rows)
    open(os.path.join(sec, 'ir.access.csv'), 'w').write(out.getvalue())


def port_manifest(path):
    p = os.path.join(path, '__manifest__.py')
    s = open(p).read()
    s = re.sub(r"'version': '19\.0\.", "'version': '20.0.", s)
    s = s.replace("'security/ir.model.access.csv',", "'security/ir.access.csv',")
    for xml in re.findall(r"'(security/[^']+\.xml)',", s):
        if not os.path.exists(os.path.join(path, xml)):
            s = s.replace("        '%s',\n" % xml, '')
    open(p, 'w').write(s)


for module in MODULES:
    target = os.path.join(DST, module)
    if os.path.exists(target):
        shutil.rmtree(target)
    shutil.copytree(os.path.join(SRC, module), target, ignore=shutil.ignore_patterns('__pycache__'))
    if os.path.isdir(os.path.join(target, 'security')):
        port_security(module, target)
    port_manifest(target)
    print('ported', module)
