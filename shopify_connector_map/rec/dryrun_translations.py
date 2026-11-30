"""Live check of translations both ways (French published on the test store)."""
import secrets

from rpc import kw, sql
from shopq import q

results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print('%s %-50s %s' % ('PASS' if ok else 'FAIL', name, detail), flush=True)


if not sql("select active from res_lang where code='fr_FR'") == 't':
    kw('base.language.install', 'lang_install', [[kw('base.language.install', 'create', [{
        'lang_ids': [(6, 0, [int(sql("select id from res_lang where code='fr_FR'"))])]}])]])

gid = sql("select shopify_gid from dotbd_shopify_binding where model_name='product.template' and shopify_ref='the-collection-snowboard-oxygen'")
tid = int(sql("select res_id from dotbd_shopify_binding where shopify_gid='%s' and model_name='product.template'" % gid))

# 1. Odoo French -> Shopify
fr_name = 'Planche Oxygène %s' % secrets.randbelow(99)
kw('product.template', 'write', [[tid], {'name': fr_name}], context={'lang': 'fr_FR'})
kw('product.template', 'action_shopify_update', [[tid]])
got = q('query($id: ID!) { translatableResource(resourceId: $id) { translations(locale: "fr") { key value } } }',
        {'id': gid})['data']['translatableResource']['translations']
title = [t['value'] for t in got if t['key'] == 'title']
check('French name in Odoo -> Shopify translation', title == [fr_name], str(title))

# 2. Shopify French -> Odoo
digest = [c['digest'] for c in q('query($id: ID!) { translatableResource(resourceId: $id) { translatableContent { key digest } } }',
                                {'id': gid})['data']['translatableResource']['translatableContent'] if c['key'] == 'title'][0]
shop_name = 'Planche Oxygène (Shopify) %s' % secrets.randbelow(99)
r = q('mutation($id: ID!, $t: [TranslationInput!]!) { translationsRegister(resourceId: $id, translations: $t) { userErrors { message } } }',
      {'id': gid, 't': [{'locale': 'fr', 'key': 'title', 'value': shop_name, 'translatableContentDigest': digest}]})
wiz = kw('dotbd.shopify.import.wizard', 'create', [{'store_id': 1, 'what': 'product', 'mode': 'ids',
                                                    'shopify_ids': gid.rsplit('/', 1)[-1]}])
kw('dotbd.shopify.import.wizard', 'action_import', [[wiz]])
fr = kw('product.template', 'read', [[tid], ['name']], context={'lang': 'fr_FR'})[0]['name']
en = kw('product.template', 'read', [[tid], ['name']], context={'lang': 'en_US'})[0]['name']
check('Shopify French translation -> Odoo', fr == shop_name, 'fr: %s | en: %s' % (fr, en))

print('\n%s/%s passed' % (sum(results), len(results)))
