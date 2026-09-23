#!/usr/bin/env python3
"""Odoo 19+ removed `res.groups.category_id`.

A group is now attached to a `res.groups.privilege`, and the privilege
carries the `ir.module.category`:

    <record model="res.groups.privilege" id="res_groups_privilege_x">
        <field name="name">X</field>
        <field name="category_id" ref="module_category_x"/>
    </record>
    <record model="res.groups" id="group_x">
        <field name="privilege_id" ref="res_groups_privilege_x"/>
    </record>

`res.groups.users` was also renamed to `user_ids`.

Loading a group with category_id raises
    ValueError: Invalid field 'category_id' in 'res.groups'
so this is a hard install failure, not a silent one.
"""
import re, sys, os

REC = re.compile(r'<record\b[^>]*>.*?</record>', re.S)
CAT = re.compile(r'[ \t]*<field\s+name="category_id"\s+ref="([^"]+)"\s*/>\s*\n')


def priv_id(cat_ref):
    base = cat_ref.split('.')[-1]
    base = re.sub(r'^module_category_', '', base)
    return f'res_groups_privilege_{base}'


def nice_name(cat_ref):
    base = priv_id(cat_ref).replace('res_groups_privilege_', '')
    return base.replace('_', ' ').title()


def process(path):
    src = open(path, encoding='utf-8').read()
    orig = src
    cats = []

    def fix_record(m):
        rec = m.group(0)
        if 'model="res.groups"' not in rec:
            return rec
        cm = CAT.search(rec)
        if cm:
            ref = cm.group(1)
            if ref not in cats:
                cats.append(ref)
            indent = re.match(r'[ \t]*', cm.group(0)).group(0)
            rec = CAT.sub(f'{indent}<field name="privilege_id" ref="{priv_id(ref)}"/>\n', rec, count=1)
        rec = rec.replace('<field name="users"', '<field name="user_ids"')
        return rec

    src = REC.sub(fix_record, src)
    if not cats:
        return None

    # emit one privilege per distinct category, before the first record
    blocks = []
    for ref in cats:
        blocks.append(
            f'    <record model="res.groups.privilege" id="{priv_id(ref)}">\n'
            f'        <field name="name">{nice_name(ref)}</field>\n'
            f'        <field name="category_id" ref="{ref}"/>\n'
            f'    </record>\n\n'
        )
    ins = ''.join(blocks)
    # place after the category records if they are local, else after <odoo>/<data>
    anchor = max(
        (src.rfind('</record>', 0, src.find(f'ref="{c}"')) for c in cats
         if not c.startswith('base.') and src.find(f'ref="{c}"') != -1),
        default=-1,
    )
    if anchor != -1:
        pos = anchor + len('</record>')
        src = src[:pos] + '\n\n' + ins.rstrip('\n') + src[pos:]
    else:
        m = re.search(r'<(odoo|data)\b[^>]*>\s*\n', src)
        pos = m.end()
        src = src[:pos] + '\n' + ins + src[pos:]
    if src != orig:
        open(path, 'w', encoding='utf-8').write(src)
        return cats
    return None


for p in sys.argv[1:]:
    r = process(p)
    print(f"  {'OK  ' if r else 'skip'} {os.path.relpath(p)}" + (f"   privileges: {[priv_id(c) for c in r]}" if r else ""))
