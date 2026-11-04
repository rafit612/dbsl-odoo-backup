"""Fill client_delivery/DEMO_SCRIPT.template.md from demo_story.json, then build the PDF.

The seed writes every record name and figure the script quotes; this puts them in. Rebuilding the demo
and re-running this keeps the script and the database in step, so the PDF never names a record that
isn't there.
"""
import json
import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
CD = ROOT / 'client_delivery'
data = json.loads((CD / 'demo_story.json').read_text())

rows = data.get('multi_rows', [])
data['multi_table'] = "\n".join(
    ["| Fabric | Yarn & Fabric Plan | Expected | Received | **Balance** |",
     "|---|---|---|---|---|"]
    + [f"| {r['grey']} | {r['gfp']} | {r['expected']} kg | {r['received']} kg | **{r['balance']} kg** |"
       for r in rows])


# figures the script derives from the story, so they never have to be worked out by hand
bag_kg = float(data['y2_cot']) / int(data['live_bags'])
data.update(
    sel_rows=str(int(data['al_bags']) + int(data['live_bags'])),
    bag_kg=f"{bag_kg:.2f}",
    al_bags_plus1=str(int(data['al_bags']) + 1),
    al_kg_plus=f"{float(data['al_bags_kg']) + bag_kg:.2f}",
)


def lookup(key):
    value = data
    for part in key.split('.'):
        value = value[part]
    return str(value)


unknown = set()


def repl(match):
    try:
        return lookup(match.group(1))
    except (KeyError, TypeError):
        unknown.add(match.group(1))
        return match.group(0)


def build(template, markdown, pdf_name, title):
    """Fill one template and print it as a PDF in client_delivery and in Downloads."""
    rendered = re.sub(r"\{\{([\w.]+)\}\}", repl, (CD / template).read_text())
    if unknown:
        sys.exit(f"{template} names unknown keys: {sorted(unknown)}")
    (CD / markdown).write_text(rendered)
    pdf = CD / pdf_name
    subprocess.run([sys.executable, str(ROOT / 'tools/md_to_pdf.py'), str(CD / markdown), str(pdf), title],
                   check=True, env={'PYTHONPATH': str(ROOT / 'pylib'), 'PATH': '/usr/bin:/bin'},
                   stdout=subprocess.DEVNULL)
    shutil.copy(pdf, pathlib.Path.home() / 'Downloads' / pdf.name)
    print("built", pathlib.Path.home() / 'Downloads' / pdf.name)


# the presenter's script, and the note that goes to the client
build('DEMO_SCRIPT.template.md', 'DEMO_SCRIPT.md', 'Garments_Demo_Script.pdf',
      "Demo Video Script — Six Updating Requirements")
build('CLIENT_UPDATE.template.md', 'CLIENT_UPDATE.md', 'Garment_Planning_Update_Six_Requirements.pdf',
      "Garment Planning — Your Six Updating Requirements")
