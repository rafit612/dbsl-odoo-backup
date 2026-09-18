"""Rebuild the standalone typing sheet from Part 4 of the Demonstration Guide.

    python3 tools/build_live_build_sheet.py

The sheet is the same text as the guide's Part 4, so the two can never drift apart. Run it whenever the guide
changes, then regenerate the PDF/docx with tools/md_to_pdf.py and tools/md_to_docx.py.
"""
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUIDE = os.path.join(HERE, 'client_delivery', 'Demonstration_Guide.md')
OUT = os.path.join(HERE, 'client_delivery', 'Demonstration_Live_Build.md')

HEADER = """# Live Build — create everything in front of the client

> This sheet is **Part 4 of `Demonstration_Guide.md`**, printed on its own so you can hold it while you click.
> It is generated from that guide (`python3 tools/build_live_build_sheet.py`), so the two always say the same
> thing. The business story, the setup, the reports, the coverage tables and the Q&A are in the full guide.

"""


def main():
    guide = open(GUIDE, encoding='utf-8').read()
    start = guide.index('# Part 4 — ')
    end = guide.index('# Part 5 — ')
    part4 = guide[start:end].rstrip() + '\n'
    part4 = part4.replace('# Part 4 — The demonstration: create everything, step by step',
                          '## The demonstration, step by step', 1)
    open(OUT, 'w', encoding='utf-8').write(HEADER + part4)
    print('wrote %s (%d lines) from Part 4 of the guide' % (OUT, part4.count('\n') + 1))


main()
