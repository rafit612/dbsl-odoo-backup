"""Build the master-data import templates shipped in dotbd_garment_planning/static/xlsx.

Headers are Odoo field labels, so the standard Import dialog maps every column automatically.
Sample rows are the worked scenario of 01_CLIENT_REQUIREMENT_FLOW.md section 4; clients replace them.
Import order = file number.

    ../odoo_19.0+e.20260626/venv/bin/python tools/build_import_templates.py
"""
from pathlib import Path

import xlsxwriter

OUT = Path(__file__).resolve().parent.parent / 'addons' / 'dotbd_garment_planning' / 'static' / 'xlsx'

TEMPLATES = {
    '1_garment_attribute_values.xlsx': (
        ['External ID', 'Attribute', 'Values / Value'],
        [
            ['dotbd_garment_planning.product_attribute_colour', 'Colour', 'Black'],
            ['', '', 'White'],
            ['', '', 'Navy'],
            ['dotbd_garment_planning.product_attribute_size', 'Size', 'S'],
            ['', '', 'M'],
            ['', '', 'L'],
            ['', '', 'XL'],
        ],
    ),
    '2_garment_materials.xlsx': (
        ['Name', 'Garment Item Type', 'Unit', 'Yarn Count', 'Yarn Content', 'Bag or Cone Size (kg)',
         'Fabric Type', 'Cost'],
        [
            ['Cotton 30/1 Combed', 'Yarn', 'kg', '30/1', '100% Cotton', 25, '', 3.0],
            ['Spandex 40D', 'Yarn', 'kg', '40D', '100% Elastane', 5, '', 8.0],
            ['Grey Pique', 'Grey Fabric', 'kg', '', '', '', 'Pique', 0],
            ['Button 18L', 'Accessory', 'Units', '', '', '', '', 0.02],
            ['Main Label', 'Accessory', 'Units', '', '', '', '', 0.03],
            ['Polybag', 'Packing Material', 'Units', '', '', '', '', 0.01],
            ['Export Carton', 'Packing Material', 'Units', '', '', '', '', 0.80],
        ],
    ),
    # dyed fabrics refer to grey fabrics of file 2: names are resolved before a file's rows are created
    '3_garment_products.xlsx': (
        ['Name', 'Garment Item Type', 'Unit', 'Fabric Type', 'Grey Fabric', 'Sales Price',
         'Product Attributes / Attribute', 'Product Attributes / Values'],
        [
            ['Dyed Pique', 'Dyed Fabric', 'kg', 'Pique', 'Grey Pique', 0, 'Colour', 'Black,White'],
            ['Polo Shirt', 'Garment', 'Units', '', '', 6.5, 'Colour', 'Black,White'],
            ['', '', '', '', '', '', 'Size', 'S,M,L'],
        ],
    ),
    '4_garment_yarn_composition.xlsx': (
        ['Grey Fabric', 'Yarn', 'Share (%)'],
        [
            ['Grey Pique', 'Cotton 30/1 Combed', 95],
            ['Grey Pique', 'Spandex 40D', 5],
        ],
    ),
    '5_garment_size_consumption.xlsx': (
        ['Garment', 'Dyed Fabric', 'Fabric Role', 'Size', 'KG per Piece'],
        [
            ['Polo Shirt', 'Dyed Pique', 'Main Fabric', 'S', 0.35],
            ['Polo Shirt', 'Dyed Pique', 'Main Fabric', 'M', 0.38],
            ['Polo Shirt', 'Dyed Pique', 'Main Fabric', 'L', 0.42],
        ],
    ),
    '6_garment_accessory_rules.xlsx': (
        ['Garment', 'Section', 'Component', 'Calculation', 'Factor', 'Pieces per Pack', 'Rounding',
         'Only Colours', 'Only Sizes'],
        [
            ['Polo Shirt', 'Accessory', 'Button 18L', 'Per Piece', 3, 0, 'No Rounding', '', ''],
            ['Polo Shirt', 'Accessory', 'Main Label', 'Per Piece', 1, 0, 'No Rounding', '', ''],
            ['Polo Shirt', 'Packing', 'Polybag', 'Per Piece', 1, 0, 'No Rounding', '', ''],
            ['Polo Shirt', 'Packing', 'Export Carton', 'Per Piece', 1, 20, 'Round Up', '', ''],
        ],
    ),
    '7_garment_lab_dips.xlsx': (
        ['Lab Dip Reference', 'Colour', 'Shade Reference', 'Submitted Date'],
        [
            ['LD-001', 'Black', 'Pantone 19-4007', '2026-09-01'],
            ['LD-002', 'White', 'Pantone 11-0601', '2026-09-01'],
        ],
    ),
    '8_garment_loss_formulas.xlsx': (
        ['Name', 'Fabric Type', 'Knitting Loss (%)', 'Dyeing Loss (%)', 'Cutting Allowance (%)', 'Method'],
        [
            ['Pique losses', 'Pique', 3, 8, 0, 'Gross up: need / (1 - loss)'],
        ],
    ),
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for filename, (headers, rows) in TEMPLATES.items():
        workbook = xlsxwriter.Workbook(OUT / filename)
        sheet = workbook.add_worksheet('Import')
        bold = workbook.add_format({'bold': True, 'bg_color': '#DDEBF7', 'border': 1})
        for col, header in enumerate(headers):
            sheet.write(0, col, header, bold)
            sheet.set_column(col, col, max(14, len(header) + 4))
        for row_index, row in enumerate(rows, start=1):
            for col, value in enumerate(row):
                if value != '':
                    sheet.write(row_index, col, value)
        workbook.close()
        print('wrote', OUT / filename)


if __name__ == '__main__':
    main()
