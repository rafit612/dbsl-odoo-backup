"""Combine the project documents into one markdown file (then docx/pdf with the other tools).

    python3 tools/build_combined_doc.py
"""
import datetime
import os
import re

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARTS = [
    ('Client requirement flow and section map', '01_CLIENT_REQUIREMENT_FLOW.md'),
    ('Odoo module mapping: standard, customised, new', '02_MODULE_MAPPING.md'),
    ('Gap audit and open questions', '03_GAP_AUDIT_AND_QUESTIONS.md'),
    ('Architecture and design decisions', '06_ARCHITECTURE.md'),
    ('ERP integration map', '10_ERP_INTEGRATION_MAP.md'),
    ('Install and setup', '11_INSTALL_AND_SETUP.md'),
    ('User guide', 'client_delivery/User_Guide.md'),
    ('How to use, step by step', 'addons/dotbd_garment_planning/HOW_TO_USE.md'),
    ('Features', 'addons/dotbd_garment_planning/FEATURES.md'),
    ('Detail Garments Development Project: point-by-point status', 'CLIENT_83_POINTS_STATUS.md'),
    ('Demonstration guide (A to Z)', 'client_delivery/Demonstration_Guide.md'),
]
OUT = os.path.join(HERE, 'client_delivery', 'Complete_Documentation.md')


def demote(text):
    """Push every heading one level down so the combined file has a single title."""
    out, in_fence = [], False
    for line in text.split('\n'):
        if line.startswith('```'):
            in_fence = not in_fence
        if not in_fence and re.match(r'^#{1,5} ', line):
            line = '#' + line
        out.append(line)
    return '\n'.join(out)


def main():
    today = datetime.date.today().strftime('%d %B %Y')
    lines = [
        '# Garments Planning & Production — complete documentation',
        '',
        'Odoo 19 Enterprise · module `dotbd_garment_planning` · compiled %s' % today,
        '',
        'One file with every project document, in reading order. The client requirement references (**§N p.P**) point',
        'to sections and pages of the client file `Garments Manufactring Planning Module.docx`; its full text is in',
        '`CLIENT_SPEC_FULL.md`.',
        '',
        '## Contents',
        '',
    ]
    for index, (title, path) in enumerate(PARTS, start=1):
        lines.append('%d. **%s** — `%s`' % (index, title, path))
    lines.append('')
    for index, (title, path) in enumerate(PARTS, start=1):
        body = open(os.path.join(HERE, path), encoding='utf-8').read().strip()
        lines += ['', '---', '', '# Document %d — %s' % (index, title), '',
                  '*Source: `%s`*' % path, '', demote(body), '']
    text = re.sub(r'\n{3,}', '\n\n', '\n'.join(lines))
    open(OUT, 'w', encoding='utf-8').write(text)
    print('wrote %s (%d lines, %d parts)' % (OUT, text.count('\n'), len(PARTS)))


if __name__ == '__main__':
    main()
