"""Build the short audience deck. Practical work stays in Recording_Companion.html."""
from pathlib import Path
from pptx import Presentation
from pptx.util import Inches,Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
import json
ROOT=Path(__file__).resolve().parent.parent
NAVY='142E3D';TEAL='087F7A';GOLD='D7A64F';BG='F4F6F2';WHITE='FFFFFF';MUTED='526773'
slides=[
('Opening','Garments Planning & Production',
 [('PLAN','Requirements, dates and approvals'),('EXECUTE','Materials, production and shipment'),('EXPLAIN','Quality, loss and order costs')],
 'Assalamu Alaikum. Today we will introduce our garment planning solution, then demonstrate one order from a blank business database through delivery and invoicing. We will enter the business records ourselves. The practical steps will be shown directly in Odoo.'),
('Business problem','Make every material difference explainable',
 [('Incoming material','Compare purchased yarn with received weight.'),('Outside processing','Compare material sent with output returned and accepted.'),('Factory and shipment','Account for cutting usage, panels, finished pieces and cartons.')],
 'The business needs evidence for the material it buys, sends outside, processes and ships. Each difference should have a quantity, a supporting document and a responsible person. These are the controls we will demonstrate.'),
('Solution','One garment module, connected Odoo apps',
 [('Sales + Purchase','Buyer requirements, yarn procurement and vendor services.'),('Inventory + Manufacturing','Stock movements, recipes, work orders and finished garments.'),('Project + Quality + Accounting','Schedules, inspections, commercial documents and recorded order costs.')],
 'Our garment module provides industry-specific planning and controls on top of Odoo 19 Enterprise. Standard Odoo documents carry execution. During the live recording we will follow those links so that the relationship between planning and execution is visible.'),
('Workflow','The journey of one buyer order',[],
 'The order starts with requirements and planning, then moves through yarn, knitting, dyeing, cutting, outside processing, production, packing and delivery. Time and Action, quality and cost review accompany the process. The final BOM is approved before production release. Embroidery is optional by style; we include it in this recording.'),
('Module coverage','What the solution brings together',
 [('Planning and materials','Variant demand, consumption rules, yarn procurement, allocation and roll inspections.'),('Execution and controls','Dyeing, cutting, embroidery, BOM approval, production and quantity controls.'),('Commercial and management','Carton packing, shipment documents, T&A, wastage and order cost reporting.')],
 'The solution covers the planning, operational and management views of the same order. We will demonstrate the baseline with manually entered records, and explain optional configurations when they become relevant. Detailed requirement mappings remain in the recording companion.'),
('Live demonstration','Now we build the order in Odoo',
 [('START FROM BLANK','Enter the company setup, business partners, products and rules.'),('ONE NEW ORDER','100 T-shirts: two colours × two sizes × 25 pieces.'),('FOLLOW IT TO COMPLETION','Buy, receive, process, produce, pack, deliver and invoice.')],
 'We now switch to Odoo. Our exercise has no preloaded business orders or opening stock. We will create FS Buyer and FS T-Shirt, enter 25 pieces for each of four variants, and follow the same order throughout. PRESENTER CUE: leave the slides here. Use Recording_Companion.html scenes 5–53 in sequence on your private screen. Scenes are not PowerPoint slide numbers. Do not skip setup or receipts. Return to slide 7 after the live demonstration.'),
('After the live demonstration','What this order lets management see',
 [('Status with evidence','Where the order stands, with its linked operational documents.'),('Material accountability','What was bought, sent, accepted, consumed, returned or rejected.'),('Commercial and cost visibility','What was packed, delivered, invoiced and recorded against the order.')],
 'We have followed one order entered during the recording. We can now connect its progress to supporting documents, explain its material quantities and inspect its commercial result. Describe only the stages actually completed in your live run. Review unposted or missing cost coverage before calling the displayed result final profit.'),
('Scope and choices','Configure the factory’s operating rules',
 [('Choices within the workflow','Lot tracking, receipt inspection flow, supplier loss rules and multiple fabrics.'),('Inputs the factory owns','Composition, size consumption, quality limits, packaging, costs and approvals.'),('Separately scoped work','Machine-level planning, payroll, buyer EDI and other agreed integrations.')],
 'The first exercise uses a small set of operating choices. A real factory supplies its own materials, specifications, prices and approval responsibilities. Some options change configuration and data-entry requirements. Broader integrations and additional applications need a separately agreed scope.'),
('Next step','Repeat the flow with the factory’s data',
 [('Prepare','Collect and validate the factory’s masters, prices and process standards.'),('Pilot','Run representative styles through the complete order sequence.'),('Reconcile','Review quantities, inspections, costs and responsibilities before rollout.')],
 'The next step is a pilot with the factory’s real data. We agree owners for master data, choose representative styles and reconcile the results. The exercise values used today are teaching inputs, not production standards or a promised implementation timetable.'),
('Discussion','From buyer requirements to a traceable order',
 [('Where is the order?','Follow its stage and the documents behind it.'),('Where did the material go?','Explain the movement, inspection and usage quantities.'),('What did the order earn?','Review the revenue and complete recorded costs.')],
 'The goal is to answer these questions using the order’s evidence. Thank you. We can now discuss the factory’s data, operating choices and pilot priorities. Use the companion reference tables for detailed questions; there are no practical walkthrough slides in this audience deck.'),
]
p=Presentation();p.slide_width=Inches(13.333);p.slide_height=Inches(7.5)
p.core_properties.title='Garments Planning & Production — Audience Presentation'
p.core_properties.author='Rafiur Rahman Rafit'
def rect(s,x,y,w,h,col):
 sh=s.shapes.add_shape(MSO_SHAPE.RECTANGLE,Inches(x),Inches(y),Inches(w),Inches(h));sh.fill.solid();sh.fill.fore_color.rgb=RGBColor.from_string(col);sh.line.fill.background();return sh
def text(s,t,x,y,w,h,size=22,col=NAVY,bold=False):
 sh=s.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h));tf=sh.text_frame;tf.word_wrap=True
 tf.margin_left=tf.margin_right=tf.margin_top=tf.margin_bottom=0
 tf.text=t
 for par in tf.paragraphs:
  par.font.name='Lato';par.font.size=Pt(size);par.font.color.rgb=RGBColor.from_string(col);par.font.bold=bold;par.line_spacing=1.1
for i,(ch,title,cards,note) in enumerate(slides,1):
 s=p.slides.add_slide(p.slide_layouts[6]);dark=i in (1,6,10)
 s.background.fill.solid();s.background.fill.fore_color.rgb=RGBColor.from_string(NAVY if dark else BG)
 rect(s,0,0,13.333,.075,TEAL)
 text(s,ch.upper(),.65,.4,11,.3,12,GOLD if dark else TEAL,True)
 text(s,title,.65,1.0,12,1.4,38 if i==1 else 32,WHITE if dark else NAVY,True)
 if i==4:
  flow=['Buyer order','Garment plan','Yarn','Knitting','Dyeing','Cutting','Embroidery*','Sewing + QC','Packing','Delivery + invoice']
  for j,label in enumerate(flow):
   x=.65+(j%5)*2.53;y=2.55+(j//5)*1.32
   rect(s,x,y,2.32,1.05,TEAL if j<5 else NAVY);text(s,f'{j+1:02}',x+.14,y+.12,1,.25,12,GOLD,True);text(s,label,x+.14,y+.49,2.05,.48,17,WHITE,True)
  text(s,'Throughout: Time & Action • quality • approvals • cost review',.65,5.6,12,.5,23,TEAL,True)
  text(s,'* Optional by style. Final BOM approval controls production release.',.65,6.25,12,.35,14,MUTED)
 else:
  for j,(head,body) in enumerate(cards):
   x=.65+j*4.17;rect(s,x,2.78,3.94,3.12,'203F50' if dark else WHITE)
   rect(s,x,2.78,3.94,.065,TEAL)
   text(s,head,x+.22,3.04,3.48,.62,18,GOLD if dark else TEAL,True)
   text(s,body,x+.22,3.9,3.48,1.78,21,WHITE if dark else NAVY)
  if i==1:text(s,'Odoo 19 Enterprise • Rafiur Rahman Rafit',.65,6.16,12,.4,18,'BBE1D8')
  if i==6:text(s,'LIVE DEMONSTRATION',.65,6.16,12,.4,17,GOLD,True)
 text(s,'GARMENTS PLANNING & PRODUCTION',.65,7.05,10,.22,10,'BBE1D8' if dark else MUTED)
 text(s,f'{i:02d} / 10',11.7,7.03,1,.25,11,GOLD if dark else TEAL,True)
 s.notes_slide.notes_text_frame.text=note
p.save(ROOT/'Garments_Demonstration_Presentation.pptx')
(ROOT/'presentation_source/audience_slides.json').write_text(json.dumps([dict(title=t,chapter=c,cards=cards,notes=n) for c,t,cards,n in slides],indent=2))
print('Created 10-slide audience PPTX. Slides 1–6 before Odoo; slides 7–10 afterwards.')
