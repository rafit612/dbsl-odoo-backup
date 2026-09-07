"""Read only the client workbooks; also used by scripts/build_data.py."""
import hashlib
import json
import math
import re
from collections import OrderedDict
from pathlib import Path

import openpyxl

PRODUCT_FILE = '3. Tiger SS_Product list & Stock_31th July 26.xlsx'
PARTNER_FILE = '3. Tiger_SS_Customer List.xlsx'
PRODUCT_SHEET = 'New Version (2)'
BANKS = [
    # Balances are the closing figures transcribed from the DOCX statement photos and
    # confirmed by the client (National/Shahjalal as of 2026-09-01, UCB as of 2026-08-31).
    # If the DOCX changes, re-inspect its images and update these three numbers by hand.
    {'name': 'National Bank PLC', 'branch': 'Bangshal Road', 'number': '1012006620658', 'holder': 'TIGER STAINLESS STEEL LIMITED', 'balance': 296134.01},
    {'name': 'Shahjalal Islami Bank PLC', 'branch': 'Bangshal', 'number': '4009 11100012256', 'holder': 'TIGER STAINLESS STEEL LIMITED', 'balance': 40957777.63},
    {'name': 'United Commercial Bank PLC', 'branch': 'Bangshal', 'number': '0252112000000816', 'holder': 'TIGER CORPORATION', 'balance': 2785066.53},
]


def clean(value):
    if value is None:
        return ''
    value = ' '.join(str(value).split())
    return '' if value.lower() in {'n/a', 'na', 'unlimited', 'unlimite'} else value


def number(value):
    if not clean(value):
        return 0.0
    result = float(str(value).replace(',', ''))
    if not math.isfinite(result):
        raise ValueError('Non-finite number: %s' % value)
    return result


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def read_sources(directory):
    directory = Path(directory)
    data = {'schema': 1, 'sheet': PRODUCT_SHEET, 'customers': [], 'vendors': [],
            'products': [], 'banks': BANKS, 'warnings': [], 'sources': {}}
    for filename in (PARTNER_FILE, PRODUCT_FILE, 'Tiger Bank Details.docx'):
        data['sources'][filename] = hashlib.sha256((directory / filename).read_bytes()).hexdigest()
    wb = openpyxl.load_workbook(directory / PARTNER_FILE, read_only=True, data_only=True)
    try:
        for kind, sheet in [('customers', 'Customer List'), ('vendors', 'Vendor List')]:
            if sheet not in wb:
                raise ValueError('Missing worksheet: %s' % sheet)
            seen = set()
            for rownum, row in enumerate(wb[sheet].iter_rows(min_row=5, values_only=True), 5):
                name = clean(row[1])
                if not name:
                    continue
                if '(example)' in name.lower() or 'delete this row' in clean(row[12]).lower():
                    data['warnings'].append('%s row %s: excluded template example %s.' % (sheet, rownum, name))
                    continue
                key = clean(row[0]) or name.casefold()
                if key in seen:
                    raise ValueError('%s: duplicate source number %s' % (sheet, key))
                seen.add(key)
                data[kind].append({'key': key, 'name': name, 'contact': clean(row[2]),
                    'email': clean(row[4]), 'street': clean(row[5]), 'city': clean(row[6]),
                    'vat': clean(row[7]), 'balance': number(row[10]), 'row': rownum,
                    'currency': 'BDT' if kind == 'customers' else clean(row[9]) or 'BDT'})
    finally:
        wb.close()
    wb = openpyxl.load_workbook(directory / PRODUCT_FILE, read_only=True, data_only=True)
    try:
        groups = OrderedDict()
        for rownum, r in enumerate(wb[PRODUCT_SHEET].iter_rows(min_row=3, values_only=True), 3):
            name = clean(r[0])
            if not name:
                # A numeric total without unit/LC/category is the worksheet total.
                if (clean(r[1]) or clean(r[4]) or clean(r[6])) and any(number(r[j]) for j in (5, 7, 8)):
                    raise ValueError('%s row %s: stock has no product name.' % (PRODUCT_SHEET, rownum))
                continue
            qty, store, field = number(r[8]), number(r[5]), number(r[7])
            if min(qty, store, field) < 0 or abs(qty-store-field) > .005:
                raise ValueError('Row %s: Store + Field does not match total, or negative stock.' % rownum)
            path = [clean(v) for v in r[10:16]]
            if not path[0]:
                raise ValueError('Row %s: Cat-01 is missing.' % rownum)
            path = [v for v in path if v]
            if clean(r[1]).lower() != 'kg':
                raise ValueError('Row %s: expected kg unit.' % rownum)
            product = groups.setdefault(name, {'key': digest(name.casefold()), 'name': name,
                'categories': path, 'quantity': 0.0, 'value': 0.0, 'cost': number(r[2]),
                'price': number(r[9]), 'batches': [], 'rows': [], 'aliases': []})
            if path != product['categories']:
                data['warnings'].append('%s row %s: conflicting category %s; using first named row category %s.' % (
                    name, rownum, ' / '.join(path), ' / '.join(product['categories'])))
            if number(r[9]) != product['price']:
                data['warnings'].append('%s row %s: sales price %.2f differs from first named row %.2f; first price retained.' % (
                    name, rownum, number(r[9]), product['price']))
            product['rows'].append(rownum)
            product['quantity'] += qty
            product['value'] += number(r[3])
            product['aliases'].append(clean(r[16]))
            for loc, lc, amount in [('Store', r[4], store), ('Field', r[6], field)]:
                if amount:
                    product['batches'].append({'location': loc, 'lc': clean(lc) or 'No LC Date', 'quantity': amount, 'row': rownum})
        data['products'] = list(groups.values())
        for product in data['products']:
            if product['quantity']:
                product['cost'] = product['value'] / product['quantity']
            # Workbook batch identifiers allow matching a revised name without guessing.
            product['identity'] = digest(sorted(set(filter(None, product['aliases']))))
            m = re.search(r'(\d+(?:\.\d+)?)\s*(?:\([^)]*\))?-\d+F', product['name'])
            if m and len(product['categories']) >= 5:
                t = re.match(r'(\d+(?:\.\d+)?)\s*mm', product['categories'][4])
                if t and float(m[1]) != float(t[1]):
                    data['warnings'].append('%s: name thickness differs from Cat-05 (%s); source category retained.' % (product['name'], product['categories'][4]))
        data['totals'] = {'customers': len(data['customers']), 'vendors': len(data['vendors']),
            'products': len(data['products']), 'lots': sum(len(p['batches']) for p in data['products']),
            'quantity': round(sum(p['quantity'] for p in data['products']), 4),
            'value': round(sum(p['value'] for p in data['products']), 2),
            'receivable': round(sum(p['balance'] for p in data['customers']), 2),
            'payable': round(sum(p['balance'] for p in data['vendors']), 2),
            'bank_balance': round(sum(b['balance'] for b in data['banks']), 2)}
    finally:
        wb.close()
    return data
