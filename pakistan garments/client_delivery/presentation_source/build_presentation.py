#!/usr/bin/env python3
"""Build the local editable deck, recorder script, PDF script and browser companion.
Dependencies: python-pptx, reportlab, Pillow. Optional validation: pymupdf.
Run from any directory. No server or connected account required.
"""
from pathlib import Path
import re, json, math, html, textwrap
from collections import OrderedDict
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR
from PIL import Image
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle, KeepTogether
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.enums import TA_LEFT
from content import SCENES

ROOT=Path(__file__).resolve().parent.parent
PROJECT=ROOT.parent
GUIDE=(ROOT/'Demonstration_Guide.md').read_text()
MAIN=len(SCENES)
ALL=[dict(s,kind='scene') for s in SCENES]
NAVY='142E3D'; TEAL='087F7A'; GOLD='D7A64F'; BG='F4F6F2'; INK='1D3542'; MUTED='526773'; WHITE='FFFFFF'; PALE='E2EEEA'

def clean(s):
    return re.sub(r'\*\*|`|(?<!\w)\*(?!\s)', '',s).replace('<br>',' ')

def table_at(prefix):
    start=GUIDE.index(prefix)
    section=GUIDE[start:]
    end=re.search(r'\n#{1,2} ',section[1:])
    if end: section=section[:end.start()+1]
    lines=section.splitlines(); table=[]; begun=False
    for line in lines:
        if line.startswith('|'):
            begun=True
            row=[clean(x.strip()) for x in line.strip().strip('|').split('|')]
            if all(re.fullmatch(r'[:\- ]+',x or '-') for x in row): continue
            table.append(row)
        elif begun: break
    return table[0],table[1:]

def append_table(title,source,headers,rows,rows_per=5,caption='Reference values from the supplied demonstration guide; verify the live setup.'):
    for off in range(0,len(rows),rows_per):
        part=rows[off:off+rows_per]
        n=math.ceil(len(rows)/rows_per)
        ttl=title+(f' • {off//rows_per+1}/{n}' if n>1 else '')
        ALL.append(dict(kind='table',chapter='APPENDIX • REFERENCE',title=ttl,headers=headers,rows=part,caption=caption,source=source,minutes=0,
            nav='Reference appendix → '+title, points=[title],say='Use this reference when the audience asks for the detailed configuration or coverage. '+caption,
            actions=['Locate the relevant row.','Open the matching master, setting or workflow in Odoo if a live example is needed.','Read the source field and confirm it matches the intended company setup.'],
            check='The question is answered using the relevant record or documented project scope.',tip='This appendix is optional in the main recording.'))

# Values below are inputs to create on screen, not database seed records.
append_table('Manual entry sheet • customer and products','From-scratch scenario', ['Record to create','Fields / values to enter','When'],[
 ['FS Buyer','Company contact; actual exercise address and destination country','Scene 11'],
 ['Five suppliers','FS Yarn Supplier; FS Knitter; FS Dye Mill; FS Embroidery; FS Trims Supplier. Assign matching garment vendor roles.','Scene 11'],
 ['Colour / Size','Reuse installation attributes. Add Black, White and S, M if absent.','Scene 12'],
 ['FS Cotton 30/1','Yarn; kg; 100% cotton; count 30/1; bag 25 kg; vendor FS Yarn Supplier at 310/kg.','Scene 12'],
 ['FS Grey Jersey','Grey Fabric; kg; FS Knitter at 45/kg; composition FS Cotton 30/1 = 100%.','Scenes 12–13'],
 ['FS Dyed Jersey','Dyed Fabric; kg; source FS Grey Jersey; Colour Black / White; FS Dye Mill at 125/kg.','Scene 12'],
 ['FS T-Shirt','Garment; Units; sale price 500; Black/White × S/M = four variants; Order Grid Entry; MTO + Manufacture.','Scene 12'],
 ['Fabric consumption','FS Dyed Jersey, Main Fabric: S 0.18 kg/piece; M 0.22 kg/piece.','Scene 14'],
 ['FS Main Label / FS Polybag','Stockable Units; Accessory / Packing Material; FS Trims Supplier prices 2 / 1; Per Piece factor 1.','Scene 15'],
 ['FS Carton','Packing Material, Units; supplier price 40; Per Piece factor 1; pack 25; Round Up.','Scene 15'],
 ['FS Thread Cone','Accessory, Units; supplier price 80; Consumption 150 m/piece; pack 5000 m; Round Up. Buy aggregate MO demand.','Scene 15'],
],4,'Enter these records manually. Prices are illustrative amounts in the chosen company currency; opening stock is zero.')
append_table('Manual entry sheet • settings and masters','From-scratch scenario', ['Setting / master','Value to enter','Purpose'],[
 ['FS Loss Formula','Gross Up: knitting 3%, dyeing 8%, cutting 0%; no overriding vendor rule in this first run.','Requirement calculations'],
 ['Garment settings','Bag 25 kg; roll 20 kg; RFQs on approval on; auto PO confirmation off; one-step receipt QC; delivery Block; lots off.','Baseline process'],
 ['FS Jersey / FS Jersey 180','Fabric type FS Jersey; quality GSM 180 ± 5, width 60 ± 1 inch. Assign to both fabrics.','Consistent roll inspection'],
 ['Style metadata','FS Style TS-001; FS Season; FS Brand. Assign to product and plan as relevant.','Identification and reporting'],
 ['Lab dips','FS Black Dip and FS White Dip: matching colours, FS Dye Mill; approve both.','Colour approval'],
 ['Defect / process','FS Oil Stain; FS Flat Embroidery.','Rejection and outside processing'],
 ['Packaging masters','FS Yarn Bag 25 kg. FS Carton 25: 60 × 40 × 30 cm; 25 pieces; empty weight 0.8 kg.','Bag and carton records'],
 ['Work centres / BOM operations','60 per hour per centre; exercise duration equivalent to 1 minute/piece per operation, converted to the actual duration basis.','Explicit labour inputs'],
 ['Other Cost per Dozen','48 on our Final BOM.','Teaching estimate input'],
],3,'Create or configure these before the relevant transaction. Installation defaults may be reused; no example business data is loaded.')
append_table('Manual entry sheet • transaction checkpoints','From-scratch scenario', ['Step','Input or expected checkpoint','Important distinction'],[
 ['Buyer order','FS-PO-001; 25 each Black S, Black M, White S, White M; price 500; total 100 pcs, untaxed 50,000.','Odoo assigns its own SO/GP numbers.'],
 ['References','FS-EXP-001; FS-LC-001; FS-SHIP-001; cost centre FS-EXPORT; delivery today +60 days.','Use chosen exercise destination and company currency.'],
 ['Requirements','20 kg dyed; about 21.739 kg grey; about 22.411 kg yarn.','Use live BOM/transfer precision, not rounded slide figures.'],
 ['Yarn purchase','After reviewing the generated RFQ, order and receive one 25 kg bag at 310/kg = 7,750 untaxed.','The unissued remainder stays in owned stock.'],
 ['Bag register','FS-BAG-001; standard 25 kg; actual 25 kg; variance zero.','One receipt bag, counted once.'],
 ['Knitting / dyeing','Receive the generated grey requirement; supply BOM-required grey; receive 10 kg Black + 10 kg White.','Resolve rounding shortages through documented additional supply.'],
 ['Cutting','Two markers: 25 layers × (S 1 + M 1); actual 25 each variant; zero rejects/waste; issued and consumed 20 kg.','First run is a clean baseline, not fabricated loss statistics.'],
 ['Embroidery','FS Embroidery; 25 sent/received per variant; rate 5; cost 500; rejects zero.','Confirm the service PO and enter its bill.'],
 ['Residual-yarn rejection','0.10 kg FS Cotton from verified remaining internal stock; defect FS Oil Stain; Scrap.','Skip the stock action if no actual surplus is available.'],
 ['Packing','Four cartons ×25 pieces; enter net 5 kg each; tare 0.8; gross total 23.2; total CBM 0.288.','These weights are entered teaching measurements.'],
 ['Production / delivery','Complete 25 per garment MO; four MOs; deliver 25 each = 100.','Any temporary over-delivery attempt is corrected before validation.'],
 ['Invoice and bills','Invoice 100 ×500; review/post the five supplier groups and actual cost coverage.','An invoice is not a payment; purchase spend is not all consumed material.'],
],4,'All transactions are created during the continuous recording. These are scenario inputs and arithmetic checks, not results of a new live execution.')

for title,prefix,chunk in [
 ('Access roles • all fourteen','## 2.6',5),
 ('First specification • section coverage','## 6.1',5),
 ('Second specification • all 84 points','## 6.2',5),
 ('Scope and requested extensions','## 7.2',4),
 ('Factory data for go-live','## 7.3',5),
]:
    heads,rows=table_at(prefix)
    caption='Source: Demonstration_Guide.md '+prefix.replace('## ','')+'. Capability reference; enter all business records manually.'
    if prefix.startswith('## 6.'):
        caption='Project-documented coverage. “Stage” references refer to the source guide, not preloaded records. Actual recording follows scenes 1–57.'
    append_table(title,prefix,heads,rows,chunk,caption)

append_table('All management reports','Part 5', ['Screen / report','Question answered','Show this field or view'],[
 ['Dashboard / Order Status','What is running and where is it waiting?','Current stage; stage board'],
 ['Production Planning','Which order, colour and size is delayed?','Quantities and delay'],
 ['Yarn Requirement','What yarn and packaging do we need?','Required KG, bags, procurement'],
 ['Yarn Procurement','What is outstanding or overdue?','Receipt balance and dates'],
 ['Fabric Planning','How much is accepted or rejected?','Sent, received, approved, rejected'],
 ['Yarn Bag Register','Which supplier bags are short?','Actual − standard weight'],
 ['Fabric Roll Register','Which rolls failed specification?','GSM, width, defects, result'],
 ['Time & Action','Which activity is holding the order?','Delay, dependencies, Gantt'],
 ['Dyeing / Dye-Mill Vendors','Which colour or mill needs attention?','Wastage and colour balance'],
 ['Cutting','What was cut and what fabric remains?','Good pieces, rejection, reconciliation'],
 ['Embroidery / Printing','What remains with the vendor?','Sent, received, rejected, balance, cost'],
 ['Cartons','What is in the shipment?','Contents, weights, carton numbers, CBM'],
 ['BOM Cost','What is the planned garment cost?','Material, subcontracting, labour, per piece / dozen'],
 ['Production Tracking','Which order and stage is pending?','Group by stage; Pending filter'],
 ['Wastage Analysis','Where is actual loss above allowance?','Base, allowed, actual, variance'],
 ['Vendor Performance','Who is late and what is pending?','On Time ÷ Received Lines; open balances'],
],4,'Reports and registers use their actual Garments menu locations. Service-order timing is reviewed on the embroidery plan; service lines may have no stock receipt.')

FAQ=[
 ('Is it standard Odoo?','One custom garment module extends Odoo 19 Enterprise; operational execution uses linked standard documents.'),
 ('What happens on an Odoo upgrade?','Plan a compatibility review, module migration and regression test. Standard patterns help; they do not guarantee a zero-effort upgrade.'),
 ('Can it support woven garments?','The documented planning, cutting, packing and reporting can be adapted. Confirm and pilot a purchased-fabric route; the yarn-to-knitting chain is knit-specific.'),
 ('Can one garment use two fabrics?','Yes in the documented flow: use separate Main / Secondary consumption lines and inspect the generated fabric plans.'),
 ('Can losses vary by vendor and season?','Use process, fabric, product, vendor and effective-date rules. Verify the applied rate and recalculation behaviour on the relevant plan.'),
 ('Can we buy yarn in pounds?','The guide includes 100 lb packaging shown as 45.36 kg. Verify the packaging conversion and bag-count rounding.'),
 ('Can a planner approve?','Approval is restricted to the Planning Manager role. Demonstrate with correctly assigned roles and a submitted plan.'),
 ('What if the buyer changes an order?','Use Re-plan on a new exercise after completing the baseline order, inspect the old and new revisions and review all downstream document impacts before execution.'),
 ('Can we see leftover fabric?','Show cutting reconciliation and the leftover location; inspect actual stock movements as well as register fields.'),
 ('Can everything be printed or exported?','The guide provides document PDFs and selected-row report printing. Lists have Odoo export controls; demonstrate the specific output required.'),
 ('How long will implementation take?','The guide gives indicative setup and data-preparation timing. Agree scope, data readiness, training and pilot results before committing a date.'),
 ('How many users can use it?','Discuss the applicable Odoo licensing and commercial agreement separately; do not quote unverified current licence terms or prices in this recording.'),
 ('Can we use Odoo Online?','The project guide targets custom-module hosting on Odoo.sh or an own server. Confirm the proposed hosting arrangement before deployment.'),
 ('Can we import existing data?','The supplied import templates cover products, composition, consumption and accessory rules. Validate a sample import before full loading.'),
 ('What if the network goes down?','Users need access to the Odoo server. Agree a temporary operating procedure and reconcile later entries; do not describe this module as offline-capable.'),
 ('Can we add washing or another stage?','Process Types can represent washing in the documented outside-processing flow. A distinct new workflow stage needs scoped design and testing.'),
 ('Are bags and rolls mandatory?','They are optional documents in the current implementation. Without them, the associated evidence is absent; the no-roll dyeing gate is bypassed.'),
 ('Do we receive source code?','Source delivery and permitted use depend on the commercial licence and agreement. The implementation is an Odoo addon.'),
 ('Who supports the factory after go-live?','Use the agreed support contract, contact path, response terms and responsibilities; these are not established by a product demonstration.'),
]
append_table('Client questions and careful answers','Part 8 (adapted)', ['Question','Suggested answer'],FAQ,4,'Suggested spoken answers, adapted from the guide to avoid unsupported upgrade, timing or commercial guarantees.')
append_table('Troubleshooting during recording','Part 9.4', ['Symptom','Presenter response / action'],[
 ['An action seems to do nothing','Read the notification, then open the related tab or smart button; inspect the created document.'],
 ['Approval is unavailable or refused','Explain the role control. Switch to the separate manager session on a submitted record.'],
 ['Dye-mill order is refused','Inspect registered grey rolls and the absence of a passing roll; also verify lab dips, supplier and plan state.'],
 ['Delivery is blocked','Read produced versus proposed quantity. Restore the produced quantity on our current delivery, then validate the correct shipment. Explain override as a separate permission.'],
 ['Report opens a pivot','Switch to list view, filter, select rows, then Print.'],
 ['Quality check has no Pass button','Use the actual check-type controls; instruction checks may use Validate / Next / Discard.'],
 ['Figures differ from this script','Read the live field label, unit and value. Do not mix data from other orders.'],
 ['Action button is missing on our order','Check this order’s state. If the action already created its document, open that document; otherwise finish the prerequisite. Do not switch to a seeded order.'],
],4,'Pause the recording when a problem needs investigation. Resume after inspecting the cause; do not improvise transaction changes outside the current order’s documented sequence.')

# No old screenshots or preloaded record references in the from-scratch deck.
CAVEATS=[
 ('Blank means no business seed data','Do not run Load Demo Data or enable sample business data. Installation-created units, routes, locations, sequences, roles and quality configuration remain necessary.'),
 ('One continuous order','Create FS-PO-001 and keep its automatically assigned sales order, garment plan, project and transfers throughout. Never switch to a completed sample order.'),
 ('Manual entry versus measured results','The FS names, prices, measurements and clean baseline quantities are teaching inputs to type on screen. This revised scenario has been checked against local source and arithmetic, but was not executed end to end on a new database.'),
 ('Zero stock and purchasing','Start at zero for every new product. Buy and receive the 25 kg yarn bag, and buy/receive all aggregate MO trim requirements. Do not use an inventory adjustment to bypass missing supply.'),
 ('Subcontract rounding','Generated BOM and transfer precision can cause small quantity differences. Inspect live quantities before validation; supply any genuine shortfall with a documented additional purchase/knitting transaction. Do not force negative stock or fake receipts.'),
 ('Approval timing','Create role users during setup. Demonstrate the approval restriction only after our own yarn plan is submitted. Separate browser profiles keep roles independent.'),
 ('Grey-roll gate ordering','Create grey rolls after receipt and leave all Pending. Attempt the dyeing order only after the dyeing plan is approved; then approve qualifying grey rolls and retry. No registered rolls bypass this particular check.'),
 ('Allocation and returns','Allocation is created before knitting and actual output entered after receipt. Its stock evidence is the resupply transfer. Unissued yarn in WH/Stock is not a return from the knitter; create returns only for material actually remaining there.'),
 ('QC and rejection exercise','Our main production run has no cutting/embroidery rejects. The separate 0.10 kg yarn-scrap exercise uses only verified residual purchased stock. It does not reduce the 100 good finished pieces.'),
 ('Cartons and trims','Carton capacity is consistently 25 in both the rule and carton master. Thread rounding may occur per variant: purchase the sum of released MO demands, not a guessed three-cone total.'),
 ('Labour and financial completeness','Enter work-centre rates and operation duration explicitly, respecting their quantity basis. Enter supplier bills and customer invoice from our own flow. Review recorded stock consumption and labour coverage before describing final profit.'),
 ('Recording length and restarting','The complete blank-to-finished route includes manual entry and takes a workshop session. Record chapters in order and resume the same database. If repeating from blank, use another fresh recording database rather than deleting a working one.'),
]

TOTAL=len(ALL)
prs=Presentation(); prs.slide_width=Inches(13.333); prs.slide_height=Inches(7.5)
prs.core_properties.title='Garments Planning & Production — Detailed Demonstration'
prs.core_properties.subject='Screen-recording presentation with presenter narration and step-by-step actions'
prs.core_properties.author='Rafiur Rahman Rafit'
prs.core_properties.keywords='Odoo 19, garments, demonstration, presenter notes'

# Using measured font widths keeps titles and table content inside their boxes.
for name,file in [('Lato','Lato-Regular.ttf'),('LatoBold','Lato-Bold.ttf')]:
    pdfmetrics.registerFont(TTFont(name,'/usr/share/fonts/truetype/lato/'+file))

def lines_for(text,width_pt,size,bold=False):
    n=0
    for paragraph in str(text).split('\n'):
        line=''
        for word in paragraph.split():
            candidate=(line+' '+word).strip()
            if pdfmetrics.stringWidth(candidate,'LatoBold' if bold else 'Lato',size)>width_pt and line:
                n+=1;line=word
            else: line=candidate
        n+=1
    return n

def fit_size(text,w,h,size,bold=False,min_size=12):
    while size>min_size and lines_for(text,w*72-8,size,bold)*size*1.2>h*72-6: size-=.5
    return size

def rect(slide,x,y,w,h,color,radius=False):
    s=slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE,Inches(x),Inches(y),Inches(w),Inches(h))
    s.fill.solid();s.fill.fore_color.rgb=RGBColor.from_string(color);s.line.fill.background()
    if radius:
        try:s.adjustments[0]=.08
        except Exception:pass
    return s

def txt(slide,text,x,y,w,h,size=20,color=INK,bold=False,fit=True):
    box=slide.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h));tf=box.text_frame
    tf.clear();tf.word_wrap=True;tf.margin_left=Pt(0);tf.margin_right=Pt(0);tf.margin_top=Pt(0);tf.margin_bottom=Pt(0)
    actual=fit_size(text,w,h,size,bold) if fit else size
    for j,line in enumerate(str(text).split('\n')):
        p=tf.paragraphs[0] if j==0 else tf.add_paragraph();p.text=line
        p.font.name='Lato';p.font.size=Pt(actual);p.font.bold=bold;p.font.color.rgb=RGBColor.from_string(color)
        p.space_before=Pt(0);p.space_after=Pt(0);p.line_spacing=1.12
    return box

def base(s,i,dark=False):
    slide=prs.slides.add_slide(prs.slide_layouts[6]);bg=NAVY if dark else BG
    slide.background.fill.solid();slide.background.fill.fore_color.rgb=RGBColor.from_string(bg)
    rect(slide,0,0,13.333,.075,TEAL)
    txt(slide,s['chapter'],.55,.32,11.9,.28,12,GOLD if dark else TEAL,True)
    txt(slide,'GARMENTS PLANNING & PRODUCTION',.55,7.09,7,.2,9,'B5C8CF' if dark else MUTED)
    txt(slide,f'{i:02d} / {TOTAL:02d}',11.7,7.04,1.1,.28,11,GOLD if dark else TEAL,True)
    rect(slide,.55,6.94,12.22,.012,'335263' if dark else 'CCD8D4')
    return slide

def notes(s,i):
    out=[f"SLIDE {i} — {s['title']}",f"CHAPTER: {s['chapter']}",f"PACE: {s['minutes']} minutes for detailed walkthrough" if s['minutes'] else 'OPTIONAL REFERENCE',
         '\nOPEN / NAVIGATE\n'+s['nav'],'\nREAD ALOUD\n'+s['say'],'\nDO ON SCREEN\n'+'\n'.join(f'{n}. {a}' for n,a in enumerate(s['actions'],1)),
         '\nVERIFY BEFORE CONTINUING\n'+s['check']]
    if s.get('tip'):out.append('\nPRESENTER NOTE — NOT FOR NARRATION\n'+s['tip'])
    if s['kind']=='table':out.append('\nREFERENCE ROWS\n'+'\n'.join(' | '.join(r) for r in [s['headers']]+s['rows']))
    if i<MAIN:out.append('\nTRANSITION\nNext: '+ALL[i]['title']+'.')
    out.append('\nSOURCE\nFrom-scratch scenario / Demonstration_Guide.md: '+s['source'])
    return '\n'.join(out)

for i,s in enumerate(ALL,1):
    if i==1:
        slide=base(s,i,True)
        txt(slide,'From a blank database\nto a finished order.',.65,1.13,10.9,1.7,47,WHITE,True)
        txt(slide,'Garments Planning & Production',.68,3.22,10.8,.5,26,'BBE1D8')
        txt(slide,'Manual setup • one continuous order • no preloaded business data',.68,3.88,10.9,.45,21,'B5C8CF')
        for k,(h,b) in enumerate([('PLAN','Requirements, dates and approvals'),('EXECUTE','Material, production and shipment'),('EXPLAIN','Quality, variance and order costs')]):
            x=.68+k*4.13;rect(slide,x,4.83,3.92,1.32,'203F50',True)
            txt(slide,h,x+.2,5.02,3.5,.28,13,GOLD,True)
            txt(slide,b,x+.2,5.48,3.5,.4,16,WHITE)
        txt(slide,'Rafiur Rahman Rafit  •  Guide 19.0.3.1.0  •  17 September 2026',.68,6.43,11.5,.25,12,'B5C8CF')
    elif s['kind']=='scene':
        slide=base(s,i)
        txt(slide,s['title'],.55,.87,12.2,1.02,31,INK,True)
        if i==2:
            flow=['Buyer order','Garment plan','Yarn','Knitting','Dyeing','Cutting','Embroidery*','Sewing + QC','Packing','Delivery + profit']
            for j,label in enumerate(flow):
                row=j//5;col=j%5;x=.6+col*2.56;y=2.2+row*1.45
                rect(slide,x,y,2.33,1.04,TEAL if row==0 else NAVY,True)
                txt(slide,str(j+1).zfill(2),x+.15,y+.1,1,.2,11,GOLD,True)
                txt(slide,label,x+.15,y+.46,2.03,.42,19,WHITE,True)
            rect(slide,.6,5.42,12.1,.81,PALE,True)
            txt(slide,'Throughout: Time & Action • inspections • costing • approval history',.85,5.63,11.6,.35,20,TEAL,True)
            txt(slide,'* Optional outside processing. Final BOM approval controls production release.',.6,6.46,12,.24,12,MUTED)
        else:
            for j,p in enumerate(s['points']):
                y=2.12+j*1.31
                rect(slide,.55,y,8.2,1.13,WHITE,True)
                rect(slide,.55,y,.055,1.13,TEAL)
                txt(slide,f'{j+1:02d}',.76,y+.22,.57,.37,17,TEAL,True)
                txt(slide,p,1.43,y+.16,7.03,.85,22,INK)
            rect(slide,9.03,2.12,3.73,4.5,NAVY,True)
            txt(slide,'OPEN IN ODOO',9.28,2.38,3.23,.28,12,GOLD,True)
            txt(slide,s['nav'],9.28,2.9,3.23,1.35,20,WHITE)
            rect(slide,9.28,4.48,3.23,.015,'3D5C69')
            txt(slide,'WHAT THIS SHOWS',9.28,4.77,3.23,.28,12,GOLD,True)
            txt(slide,s['check'],9.28,5.25,3.23,1.09,17,'DBE8E7')
            txt(slide,'Created in this recording • follow the same order from start to finish',.58,6.52,8.15,.25,11,MUTED)
    elif s['kind']=='table':
        slide=base(s,i)
        txt(slide,s['title'],.55,.87,12.2,.88,30,INK,True)
        txt(slide,s['caption'],.55,1.82,12.2,.46,13,MUTED)
        heads=s['headers'];rows=s['rows'];nc=len(heads)
        widths=([3.25,8.96] if nc==2 else [2.2,5.8,4.21] if nc==3 else [1.65,2.8,4.75,3.01])
        table=slide.shapes.add_table(len(rows)+1,nc,Inches(.55),Inches(2.46),Inches(12.21),Inches(4.13)).table
        for col,w in zip(table.columns,widths):col.width=Inches(w)
        table.rows[0].height=Inches(.48)
        rh=3.65/len(rows)
        for ri,row in enumerate([heads]+rows):
            if ri:table.rows[ri].height=Inches(rh)
            for ci,val in enumerate(row):
                cell=table.cell(ri,ci);cell.text=val;cell.fill.solid();cell.fill.fore_color.rgb=RGBColor.from_string(NAVY if ri==0 else WHITE if ri%2 else PALE)
                cell.margin_left=Inches(.12);cell.margin_right=Inches(.12);cell.margin_top=Inches(.08);cell.margin_bottom=Inches(.05);cell.vertical_anchor=MSO_ANCHOR.MIDDLE
                size=fit_size(val,widths[ci]-.24,(.48 if ri==0 else rh)-.12,15 if ri else 14,ri==0,12)
                for p in cell.text_frame.paragraphs:
                    p.font.name='Lato';p.font.size=Pt(size);p.font.bold=ri==0;p.font.color.rgb=RGBColor.from_string(WHITE if ri==0 else INK);p.line_spacing=1.06;p.space_after=Pt(0)
    else:
        slide=base(s,i)
        txt(slide,s['title'],.55,.82,12.2,.72,29,INK,True)
        txt(slide,'OLDER REFERENCE • 15 Sep 2026 • module 19.0.1.3.0 • garment_walk',.55,1.6,12,.3,13,TEAL,True)
        path=PROJECT/'screenshots'/s['image'];im=Image.open(path);w,h=im.size
        factor=min(12.2/w,4.55/h);nw=w*factor;nh=h*factor
        slide.shapes.add_picture(str(path),Inches((13.333-nw)/2),Inches(2.03),width=Inches(nw),height=Inches(nh))
        txt(slide,s['caption'],.55,6.67,12.2,.22,10,MUTED)
    slide.notes_slide.notes_text_frame.text=notes(s,i)

prs.save(ROOT/'Garments_Detailed_Reference.pptx')

ROUTES={'full':list(range(1,MAIN+1))}
chapters=OrderedDict()
for i,s in enumerate(SCENES,1):chapters.setdefault(s['chapter'],[]).append(i)

intro='''This is a continuous from-scratch recording: fresh business database, manual company setup and masters, then one new order from entry through shipment and financial review. Do not run the optional sample-data wizard. The original Demonstration_Guide.md remains a feature reference; its seeded-order tour is not the route used here.

Use the PPTX on the recorded screen and this script or Recording_Companion.html on a second screen. Record chapters in order and continue with the same database and order. On one screen, print the script or record only the Odoo window. The audience PDF excludes private notes.

The full route budgets about 239 minutes before questions. Entry speed, installation, receipt checks and accounting configuration can add time. There is no shortened execution route that skips required setup or supply. The appendix is reference material, not a second preloaded scenario.

Create FS Buyer and FS T-Shirt yourself: Black S 25, Black M 25, White S 25, White M 25, at 500 per unit in company currency. Customer PO is FS-PO-001. Odoo assigns the SO, GP and other sequence numbers. Use those actual numbers throughout. All products begin with zero stock; yarn and trims enter through the purchase receipts created in the recording.

The FS prices, measurements and quantities are teaching inputs, not existing records or a claim that a new database execution has already been completed. Every main scene has narration, values/actions, and a verification checkpoint.
'''
preflight=[
 'Choose a fresh recording database with sample/demo business data disabled. Leave existing working databases intact.',
 'Have the addon deployed and available to install; enter company country, localisation, currency and timezone explicitly.',
 'Do not run Load Demo Data. Keep necessary installation defaults such as units, routes, stage locations, work centres and quality points.',
 'Show the initial empty business lists and zero stock for newly created products.',
 'Keep the manual-entry sheets available for the FS partners, products, rules and transaction quantities.',
 'Create the recording role users on screen; use separate browser profiles for planner and manager.',
 'Use actual assigned order/plan numbers. Do not search for document numbers from a seeded scenario.',
 'Create receipts, resupply transfers, manufacturing, cartons and invoices in sequence; do not jump to a record before it exists.',
 'Check microphone, readable zoom and notifications. Hide passwords and private presenter notes from the recording.',
 'Record in chapters; resume the same order. Before each next chapter, inspect the state reached in the previous one.',
]
md=['# Garments — Detailed Presentation & Recording Script','',intro,'## Recording routes','']
for k,ids in ROUTES.items():md+=['- **'+k+'**: '+', '.join(map(str,ids))+'.']
md+=['','## Chapter index','', '| Chapter | Main slides | Detailed minutes |','|---|---|---|']
for ch,ids in chapters.items():md.append(f'| {ch} | {ids[0]}–{ids[-1]} | {sum(SCENES[x-1]["minutes"] for x in ids)} |')
md+=['','## Before recording','']+[f'- [ ] {x}' for x in preflight]
md+=['','## Presenter-only source checks','']
for title,body in CAVEATS:md+=['### '+title,'',body,'']
md+=['## Slide-by-slide recording script','']
for i,s in enumerate(ALL,1):
    md += [f'## Slide {i:02d} — {s["title"]}','',f'**Chapter:** {s["chapter"]}  ',f'**Time:** {s["minutes"]} minutes' if s['minutes'] else '**Time:** optional reference', '', '**Open:** '+s['nav'],'','### Read aloud','',s['say'],'','### Do on screen','']
    md += [f'{n}. {a}' for n,a in enumerate(s['actions'],1)]
    md += ['','**Verify:** '+s['check'],'']
    if s.get('tip'):md+=['**Presenter note:** '+s['tip'],'']
    if s['kind']=='table':
        md+=['| '+' | '.join(s['headers'])+' |','|'+'|'.join(['---']*len(s['headers']))+'|']
        md+=['| '+' | '.join(r)+' |' for r in s['rows']];md+=['']
    if s['kind']=='image':md+=['**Reference image:** `../screenshots/'+s['image']+'`','']
    if i<MAIN:md+=['**Transition:** Next, '+ALL[i]['title'].lower()+'.','']
    md+=['**Source:** Demonstration_Guide.md — '+s['source'],'','---','']
(ROOT/'Demonstration_Presentation_Script.md').write_text('\n'.join(md))

# Printable private script: one numbered scene per page, reference rows follow their notes.
styles=getSampleStyleSheet()
styles.add(ParagraphStyle(name='BodyL',fontName='Lato',fontSize=10.5,leading=14,spaceAfter=8,textColor=colors.HexColor('#'+INK)))
styles.add(ParagraphStyle(name='SmallL',fontName='Lato',fontSize=8.5,leading=11,spaceAfter=6,textColor=colors.HexColor('#'+MUTED)))
styles.add(ParagraphStyle(name='TitleL',fontName='LatoBold',fontSize=23,leading=27,spaceAfter=17,textColor=colors.HexColor('#'+NAVY)))
styles.add(ParagraphStyle(name='HeadL',fontName='LatoBold',fontSize=12,leading=16,spaceBefore=8,spaceAfter=7,textColor=colors.HexColor('#'+TEAL)))
styles.add(ParagraphStyle(name='CellL',fontName='Lato',fontSize=8.5,leading=11,textColor=colors.HexColor('#'+INK)))
styles.add(ParagraphStyle(name='CellH',fontName='LatoBold',fontSize=8.5,leading=11,textColor=colors.white))
def para(t,style='BodyL'):return Paragraph(html.escape(str(t)).replace('\n','<br/>'),styles[style])
story=[para('Garments demonstration\nPrivate presenter script','TitleL')]
for p in intro.split('\n\n'):
    if p.strip():story.append(para(p))
story.append(para('Recording routes','HeadL'))
for k,ids in ROUTES.items():story.append(para(k.upper()+': '+', '.join(map(str,ids))))
story.append(PageBreak());story.append(para('Before you press Record','TitleL'))
for n,x in enumerate(preflight,1):story.append(para(f'{n}. {x}'))
story.append(PageBreak());story.append(para('Chapter index','TitleL'))
for ch,ids in chapters.items():story.append(para(f'{ch} — slides {ids[0]}–{ids[-1]} — {sum(SCENES[x-1]["minutes"] for x in ids)} min'))
for off in range(0,len(CAVEATS),5):
    story.append(PageBreak());story.append(para('Presenter-only source checks','TitleL'))
    for title,body in CAVEATS[off:off+5]:story.extend([para(title,'HeadL'),para(body)])
for i,s in enumerate(ALL,1):
    story+=[PageBreak(),para(f'SLIDE {i:02d} / {TOTAL:02d}  •  '+s['chapter'],'SmallL'),para(s['title'],'TitleL'),para('OPEN: '+s['nav'],'SmallL'),para('READ ALOUD','HeadL'),para(s['say']),para('DO ON SCREEN','HeadL')]
    for n,a in enumerate(s['actions'],1):story.append(para(f'{n}. {a}'))
    story+=[para('VERIFY','HeadL'),para(s['check'])]
    if s.get('tip'):story+=[para('PRESENTER NOTE — do not read as narration','HeadL'),para(s['tip'],'SmallL')]
    if s['kind']=='table':
        data=[[para(v,'CellH' if ri==0 else 'CellL') for v in row] for ri,row in enumerate([s['headers']]+s['rows'])]
        nc=len(s['headers']);ws=([135,360] if nc==2 else [85,240,170] if nc==3 else [65,95,220,115])
        t=Table(data,colWidths=ws,repeatRows=1,hAlign='LEFT');t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#'+NAVY)),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#'+PALE)]),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6)]));story+=[Spacer(1,10),t]
    if i<MAIN:story.append(para('NEXT: '+ALL[i]['title'],'SmallL'))
    story.append(para('SOURCE: '+s['source'],'SmallL'))
def page_footer(c,doc):
    c.setFont('Lato',8);c.setFillColor(colors.HexColor('#'+MUTED));c.drawString(48,25,'PRIVATE PRESENTER SCRIPT • Keep outside the recorded screen');c.drawRightString(547,25,str(doc.page))
SimpleDocTemplate(str(ROOT/'Garments_Presenter_Script.pdf'),pagesize=(595.28,841.89),leftMargin=48,rightMargin=48,topMargin=40,bottomMargin=44,title='Garments Demonstration — Private Presenter Script',author='Rafiur Rahman Rafit').build(story,onFirstPage=page_footer,onLaterPages=page_footer)

# Standalone companion, deliberately separate from the audience presentation.
payload=json.dumps(ALL,ensure_ascii=False).replace('</','<\\/')
route_json=json.dumps(ROUTES)
companion=r'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Garments • From-Blank Recording</title>
<style>
:root{--ink:#142e3d;--teal:#087f7a;--bg:#f1f5f2;--speech:25px}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px system-ui,sans-serif}header{background:var(--ink);color:white;padding:18px 28px;display:flex;gap:18px;align-items:center;flex-wrap:wrap}header strong{font-size:20px}header small{color:#bfd8d3}button,select{font:inherit;border:1px solid #abc2bc;border-radius:7px;padding:9px 13px;background:white;color:var(--ink);cursor:pointer}button:hover{background:#e0eee8}button:focus-visible,select:focus-visible{outline:3px solid #d7a64f}button:disabled{opacity:.45;cursor:default}nav{display:flex;gap:10px;flex-wrap:wrap;padding:14px 28px;align-items:center;border-bottom:1px solid #cfddd7}#sceneSelect{max-width:470px;flex:1;min-width:210px}#position{min-width:100px;font-weight:700;color:var(--teal)}main{padding:24px 28px 32px;max-width:1600px;margin:auto}.eyebrow{font-size:12px;text-transform:uppercase;letter-spacing:1.5px;color:var(--teal);font-weight:750}h1{font-size:32px;line-height:1.15;margin:10px 0 12px}#path{margin-bottom:20px;font-weight:600}.columns{display:grid;grid-template-columns:1.2fr 1fr;gap:22px}.panel{background:white;padding:24px;border-radius:14px;box-shadow:0 2px 8px #142e3d08}.panel h2{font-size:13px;letter-spacing:1px;color:var(--teal);margin:0 0 16px}#speech{font-size:var(--speech);line-height:1.62;max-height:52vh;overflow:auto;padding-right:15px;scroll-behavior:auto}li{padding:0 0 12px 4px;line-height:1.55}#verify{background:#e1f0e8;border-left:4px solid var(--teal);padding:14px;line-height:1.5}.tip{background:#fff4d9;padding:14px;margin-top:16px;border-radius:8px;font-size:14px;line-height:1.5}footer{padding:18px 28px;color:#526773;font-size:13px}.quiet{font-size:13px;color:#526773}table{border-collapse:collapse;width:100%;margin-top:20px;font-size:14px}th,td{border:1px solid #cfddd7;text-align:left;padding:10px;vertical-align:top}th{background:var(--ink);color:white}#reference img{max-width:100%;margin-top:20px}#source{margin-top:18px;overflow-wrap:anywhere}progress{width:100%;height:5px;accent-color:var(--teal);display:block}details{margin-top:22px;line-height:1.6}summary{cursor:pointer;font-weight:700}@media(max-width:850px){.columns{grid-template-columns:1fr}#speech{max-height:none}h1{font-size:26px}header,nav,main{padding:16px}}@media print{header,nav,footer,progress{display:none}.columns{display:block}.panel{padding:0;box-shadow:none}#speech{max-height:none}body{font-size:12px;background:white}:root{--speech:16px}}
</style>
<header><strong>Garments • From-Blank Recording</strong><small>PRIVATE NOTES — keep this window outside the recording</small></header><progress id="progress" value="1" max="57"></progress>
<nav><button id="prev" aria-label="Previous scene">← Previous</button><span id="position"></span><button id="next" aria-label="Next scene">Next →</button><select id="route" aria-label="Recording route"><option value="full">From blank • complete sequence</option><option value="all">All scenes + reference tables</option></select><select id="sceneSelect" aria-label="Select scene"></select><button id="smaller" aria-label="Smaller narration text">A−</button><button id="larger" aria-label="Larger narration text">A+</button><button id="scroll">Auto-scroll: off</button></nav>
<main><div class="eyebrow" id="chapter"></div><h1 id="title"></h1><div id="path"></div><div class="columns"><section class="panel"><h2>READ ALOUD</h2><div id="speech" tabindex="0"></div><p class="quiet" id="pace"></p></section><section class="panel"><h2>DO ON SCREEN</h2><ol id="actions"></ol><div id="verify"></div><div class="tip" id="tip"></div></section></div><div id="reference"></div><p class="quiet" id="source"></p><details><summary>How to use this companion</summary><p><strong>Audience presentation: show slides 1–6, then switch to Odoo and follow scenes 5–53 here. Return to audience slides 7–10 for the closing. Companion scene numbers are independent of the 10-slide PowerPoint.</strong></p><p>Open the PPTX or audience PDF on the recorded screen. Keep this companion on another screen, or print the PDF script. Use ← / → for navigation when a menu is not focused. Auto-scroll applies only to the narration panel and stops at its end. Slide selection and route changes stop auto-scroll. Follow the full sequence from a fresh database. Setup, product creation and stock receipts are prerequisites and cannot be skipped. Allow about 239 minutes plus questions and local setup time.</p><p>Do not run Load Demo Data. Create all FS business records manually, keep opening stock at zero, and follow the same newly created order throughout. Installation defaults are normal configuration. Separate browser profiles are needed for different Odoo roles.</p><p><a href="Garments_Demonstration_Presentation.pptx">Short audience PowerPoint (10 slides)</a> · <a href="Garments_Demonstration_Presentation.pdf">Short audience PDF</a> · <a href="Garments_Presenter_Script.pdf">Printable presenter script</a> · <a href="Demonstration_Presentation_Script.md">Editable script</a></p></details></main><footer>From-scratch scenario • Odoo 19 • No sample business data loaded • Companion works locally.</footer>
<script>
const slides=__DATA__,routes=__ROUTES__;routes.all=slides.map((_,i)=>i+1);let active=routes.full,index=0,fontSize=25,timer=null;const $=id=>document.getElementById(id);
function stop(){if(timer)clearInterval(timer);timer=null;$('scroll').textContent='Auto-scroll: off'}
function fill(){const sel=$('sceneSelect');sel.replaceChildren();for(const n of active){const o=document.createElement('option');o.value=n;o.textContent=String(n).padStart(2,'0')+' · '+slides[n-1].title;sel.appendChild(o)}}
function render(){stop();const n=active[index],s=slides[n-1];$('chapter').textContent=s.chapter;$('title').textContent=s.title;$('path').textContent='OPEN: '+s.nav;$('speech').textContent=s.say;$('speech').scrollTop=0;$('actions').replaceChildren();for(const a of s.actions){const li=document.createElement('li');li.textContent=a;$('actions').appendChild(li)}$('verify').textContent='VERIFY: '+s.check;$('tip').textContent=s.tip?'PRESENTER NOTE: '+s.tip:'';$('tip').hidden=!s.tip;$('pace').textContent=s.minutes?'Detailed walkthrough budget: '+s.minutes+' min. Complete prerequisites in the previous scenes before continuing.':'Optional reference — show when needed.';$('source').textContent='SOURCE: '+s.source;$('position').textContent='Scene '+n+' / '+slides.length;$('sceneSelect').value=n;$('prev').disabled=index===0;$('next').disabled=index===active.length-1;$('progress').max=active.length;$('progress').value=index+1;$('reference').replaceChildren();if(s.kind==='table'){const table=document.createElement('table');[s.headers,...s.rows].forEach((row,ri)=>{const tr=document.createElement('tr');row.forEach(v=>{const td=document.createElement(ri?'td':'th');td.textContent=v;tr.appendChild(td)});table.appendChild(tr)});$('reference').appendChild(table)}if(s.kind==='image'){const im=document.createElement('img');im.src='../screenshots/'+s.image;im.alt=s.caption;$('reference').appendChild(im)}history.replaceState(null,'','#'+n)}
function go(delta){index=Math.max(0,Math.min(active.length-1,index+delta));render()}
$('prev').onclick=()=>go(-1);$('next').onclick=()=>go(1);$('route').onchange=()=>{active=routes[$('route').value];index=0;fill();render()};$('sceneSelect').onchange=()=>{index=active.indexOf(Number($('sceneSelect').value));render()};$('smaller').onclick=()=>{fontSize=Math.max(17,fontSize-2);document.documentElement.style.setProperty('--speech',fontSize+'px')};$('larger').onclick=()=>{fontSize=Math.min(43,fontSize+2);document.documentElement.style.setProperty('--speech',fontSize+'px')};$('scroll').onclick=()=>{if(timer){stop();return}$('scroll').textContent='Auto-scroll: on';timer=setInterval(()=>{const p=$('speech');p.scrollTop+=1;if(p.scrollTop+p.clientHeight>=p.scrollHeight-1)stop()},65)};document.addEventListener('keydown',e=>{if(['SELECT','INPUT','TEXTAREA'].includes(document.activeElement.tagName))return;if(e.key==='ArrowRight'){e.preventDefault();go(1)}if(e.key==='ArrowLeft'){e.preventDefault();go(-1)}});const requested=Number(location.hash.slice(1));if(requested>0&&requested<=slides.length){if(requested>57){active=routes.all;$('route').value='all'}index=active.indexOf(requested)}fill();render();
</script></html>'''
(ROOT/'Recording_Companion.html').write_text(companion.replace('__DATA__',payload).replace('__ROUTES__',route_json))
(ROOT/'presentation_source'/'slides.json').write_text(json.dumps(ALL,ensure_ascii=False,indent=2))
readme='# What to use for the recording\n\nUse **Garments_Demonstration_Presentation.pptx** as the short audience presentation. It has **10 slides**, covering the introduction, business problem, solution, workflow, scope and closing. Practical transaction slides and detailed appendices are excluded from this deck.\n\n1. Show audience slides **1–6** for the introduction and transition to Odoo.\n2. Record **Odoo** while privately following **Recording_Companion.html scenes 5–53** in sequence. All setup, manual-entry values and practical instructions remain there. Starting from blank means those prerequisite steps still need to be performed.\n3. Return to audience slides **7–10** for the outcome, scope, pilot and questions.\n\nCompanion scene numbers are independent of the short PowerPoint slide numbers. The full companion remains available, including opening narration and detailed reference tables. Its practical content has not been removed. Refresh its browser tab to see the scene labels and updated presentation guidance.\n\n## Files\n\n- `Garments_Demonstration_Presentation.pptx`: the 10-slide audience deck to use now.\n- `Garments_Demonstration_Presentation.pdf`: PDF of the same short deck.\n- `Recording_Companion.html`: full private narration and practical actions, starting from a blank business database.\n- `Garments_Presenter_Script.pdf` and `Demonstration_Presentation_Script.md`: full private recording script; their numbered entries refer to the detailed companion sequence, not the short audience deck.\n- `Garments_Detailed_Reference.pptx` / `.pdf`: the earlier 92-slide version retained as a reference, not needed for the audience recording.\n\n## Rebuild\n\n`presentation_source/build_presentation.py` builds the detailed reference PPTX, companion and full scripts. `presentation_source/build_audience_deck.py` builds the short audience PPTX. Export the appropriate PPTX to PDF using PowerPoint or LibreOffice. Practical content lives in `presentation_source/content.py`; audience content lives in `build_audience_deck.py`.\n'
(ROOT/'Presentation_README.md').write_text(readme)
print(json.dumps(dict(main_slides=MAIN,total_slides=TOTAL,estimated_full_minutes=sum(s['minutes'] for s in SCENES),chapters=len(chapters),pptx=str(ROOT/'Garments_Demonstration_Presentation.pptx')),indent=2))
