"""Builds the answered copy of the client's process questionnaire.

Input : the client's questions (kept verbatim, in their order)
Output: Downloads/Odoo 19 Garment Manufacturing - Answered.docx

Every question gets: what the system does, the steps to do it, a worked example with real
numbers, and an honest status - already in the module, added for this questionnaire, or
still waiting on a decision only the factory can make.
"""
import sys
sys.path.insert(0, "/home/odoo-dbsl/Downloads/odoo/pakistan garments/pylib")
import docx
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH

INK = RGBColor(0x17, 0x25, 0x3B)
ACCENT = RGBColor(0x43, 0x38, 0xCA)
NEWC = RGBColor(0x0F, 0x6D, 0x5C)
WARN = RGBColor(0x92, 0x65, 0x1F)
MUTED = RGBColor(0x52, 0x61, 0x76)

NEW = ('NEW', NEWC, 'Added for this questionnaire - was not in the module before')
HAVE = ('IN PLACE', ACCENT, 'Already in the module')
DECIDE = ('NEEDS YOUR RULE', WARN, 'The software can do it; the factory has to choose the rule first')

doc = docx.Document()
for section in doc.sections:
    section.left_margin = section.right_margin = Inches(0.8)
style = doc.styles['Normal']; style.font.name = 'Calibri'; style.font.size = Pt(10.5)

def para(text='', size=10.5, bold=False, color=None, space=4, italic=False):
    p = doc.add_paragraph(); r = p.add_run(text)
    r.bold = bold; r.italic = italic; r.font.size = Pt(size)
    if color: r.font.color.rgb = color
    p.paragraph_format.space_after = Pt(space)
    return p

def heading(text, size=14):
    para(text, size=size, bold=True, color=INK, space=6)

def badge(status):
    label, colour, note = status
    p = doc.add_paragraph()
    r = p.add_run(' %s ' % label); r.bold = True; r.font.size = Pt(8.5); r.font.color.rgb = colour
    r2 = p.add_run('  %s' % note); r2.font.size = Pt(8.5); r2.font.color.rgb = MUTED
    p.paragraph_format.space_after = Pt(5)

def block(title, lines, bullet=False):
    para(title, size=10, bold=True, color=ACCENT, space=2)
    for line in lines:
        p = doc.add_paragraph(line, style='List Bullet' if bullet else None)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.left_indent = Inches(0.25)
        for r in p.runs: r.font.size = Pt(10)

def example(lines):
    para('Worked example', size=10, bold=True, color=ACCENT, space=2)
    for line in lines:
        p = doc.add_paragraph(line); p.paragraph_format.left_indent = Inches(0.25)
        p.paragraph_format.space_after = Pt(1)
        for r in p.runs: r.font.size = Pt(9.5); r.font.name = 'Consolas'; r.font.color.rgb = INK

def question(n, title, status, answer, steps, ex, note=None):
    heading('%s. %s' % (n, title), size=12)
    badge(status)
    block('Answer', [answer])
    block('How to do it', steps, bullet=True)
    example(ex)
    if note: para(note, size=9.5, italic=True, color=MUTED, space=10)
    else: para('', space=8)

# ---------------------------------------------------------------- cover
heading('Odoo 19 Garment Manufacturing', size=20)
para('Developer answers to the Process & Requirement Questionnaire', size=12, color=MUTED, space=2)
para('Module: Garment Manufacturing ERP (dotbd_garment_planning) 19.0.3.27.0 - Odoo 19 Enterprise',
     size=9.5, color=MUTED, space=12)
para('Every question below is answered with what the system does, the steps to do it, and a worked '
     'example with real numbers. Each answer carries one of three labels:', space=6)
for label, colour, note in (NEW, HAVE, DECIDE):
    p = doc.add_paragraph(style='List Bullet'); p.paragraph_format.left_indent = Inches(0.3)
    r = p.add_run('%s ' % label); r.bold = True; r.font.size = Pt(10); r.font.color.rgb = colour
    r2 = p.add_run('- %s' % note); r2.font.size = Pt(10)
    p.paragraph_format.space_after = Pt(2)
para('', space=8)
para('Four behaviours in this document did not exist when you sent the questionnaire and have now been '
     'built and tested: the receipt gate on failed inspections (2, 4), the bag-register gate (3), and the '
     'allocation rule that stops the wrong yarn coming back from a knitter (5, 17). They are marked NEW.',
     size=10, color=INK, space=14)

# ---------------------------------------------------------------- answers
question(1, 'Yarn Quality Failure & Return to Vendor', NEW,
 'The receipt is no longer the thing you have to validate first. When the yarn inspection fails, the '
 'receipt is held (see 2) and you record the decision on a Rejected Goods document, which creates the '
 'return delivery to the spinner for exactly the failed quantity. The good part of the same delivery can '
 'still be received by setting the failed quantity to zero on its line.',
 ['Open the receipt. The yarn inspection shows Failed.',
  'Garments > Quality > Rejected Goods > New. Pick the plan, the yarn, the lot and the failed quantity.',
  'Set Decision = Return to Supplier, then press Return to Supplier. Odoo creates the outgoing transfer back to the spinner.',
  'On the receipt, set the quantity of the failed line to 0 (or to the good part only) and validate.',
  'The Rejected Goods record keeps who decided, when, and why.'],
 ['Receipt WH/IN/00042 - Cotton 20/1 Carded 500.00 kg',
  'Inspection          : FAILED (shade variation, 120.00 kg)',
  'Rejected Goods RE/2026/0007 -> Decision: Return to Supplier',
  '  creates WH/OUT/00051  Cotton 20/1 Carded  120.00 kg -> Star Yarn Traders',
  'Receipt line adjusted : 380.00 kg received, 120.00 kg returned',
  'Plan yarn balance     : short 120.00 kg -> buy again or claim from the spinner'])

question(2, 'Failed Yarn - Inventory Receipt Validation blocked', NEW,
 'A receipt carrying a failed garment inspection can no longer be validated. Odoo stops it with a message '
 'naming the item and telling the user what to settle first. Only a Quality Manager can override, for the '
 'cases no rule can foresee.',
 ['Nothing to configure. The gate is on every incoming transfer for yarn, grey fabric and dyed fabric.',
  'To clear it: pass the inspection after a re-test, OR record the decision on Rejected Goods (rework, downgrade, scrap, return).',
  'To override: the user needs the Garments / Quality Manager role.'],
 ['User presses Validate on WH/IN/00042',
  'Odoo refuses:',
  '  "WH/IN/00042 cannot be validated: Cotton 20/1 Carded failed inspection.',
  '   Settle the inspection first - pass it after a re-test, or open Garments >',
  '   Quality > Rejected Goods and record the decision (rework, downgrade, scrap,',
  '   or return to the supplier). A Quality Manager can validate anyway."'])

question(3, 'Failed Yarn - Bag Registration blocked', NEW,
 'Generate Bag Register now refuses to run while any yarn on that plan is sitting on a failed inspection. '
 'Registering bags is the step that accepts the delivery as the factory\'s own - weights are recorded and '
 'the claim against the spinner is calculated - so doing it for failed yarn would bury the failure.',
 ['Open the Yarn & Fabric Plan and press Bag Register as usual.',
  'If any yarn of that plan has a failed inspection, Odoo names it and stops.',
  'Settle the inspection (pass it, or decide on Rejected Goods), then press Bag Register again.',
  'A Quality Manager can register the bags anyway.'],
 ['Yarn & Fabric Plan GFP/2026/0011 > Bag Register',
  'Odoo refuses:',
  '  "GFP/2026/0011 has yarn waiting on a failed inspection: Cotton 20/1 Carded.',
  '   Settle it first ... A Quality Manager can register the bags anyway."'])

question(4, 'Knitting Return - Quality Failure', NEW,
 'The same receipt gate covers grey fabric coming back from the knitter: the transfer cannot be validated '
 'while its inspection is failed. The material is identified by the Rejected Goods record, which names the '
 'stage, the knitter, the lot, the roll and the defects, and by the roll register, where the roll shows as '
 'Rejected and is excluded from dyeing.',
 ['The knitter delivers; the grey fabric inspection fails.',
  'Validation is blocked with the item named.',
  'Record Rejected Goods: stage Knitting, vendor the knitter, the defect and the quantity.',
  'Choose the decision - Rework (back to the knitter), Downgrade, Scrap, or Return to Supplier.',
  'In the Roll Register the affected rolls show Result = Rejected; dyeing will not take them.'],
 ['Knitting return WH/IN/00055 - Grey Polo Fabric 130.44 kg',
  'Inspection        : FAILED (holes, 12.50 kg on roll 007)',
  'Validation        : BLOCKED until settled',
  'Rejected Goods    : stage Knitting, Knit Line Mills, 12.50 kg, decision Rework',
  'Roll 007          : Result = Rejected, not available to the dyeing plan'])

question(5, 'Knitting Yarn Return & Allocation - the right yarn only', NEW,
 'Choosing the Allocation now fills the return in for you: the yarn that allocation issued, each line '
 'pre-filled with the balance still out at the knitter. The yarn field is restricted to that allocation\'s '
 'yarn, so a different count cannot be picked by hand.',
 ['Garments > Yarn > Yarn Returns > New.',
  'Pick the Allocation. The knitter, the plan and the yarn lines fill in automatically.',
  'Adjust the kilos actually coming back and confirm.',
  'Create Transfer puts the yarn back into stock from the knitter\'s location.'],
 ['Allocation GYA/2026/0004 issued:',
  '  Cotton 20/1 Carded     415.17 kg',
  '  Polyester 150D/48F      46.13 kg',
  'Yarn Return > Allocation = GYA/2026/0004 ->',
  '  lines proposed: Cotton 20/1 Carded 415.17, Polyester 150D/48F 46.13',
  '  user types the real leftovers: 12.40 and 1.10, confirms.'])

question(6, 'Yarn Return from Knitting - no inspection needed', HAVE,
 'Yarn coming back from a knitter is received on its own incoming transfer created by the Yarn Return '
 'document. The nine garment checkpoints sit on purchase receipts and production, not on this transfer, so '
 'returned yarn is received directly - no inspection to bypass. The reason (left over, excess issued, '
 'quality problem, other) is recorded on the return itself.',
 ['Create the Yarn Return from the allocation as in point 5.',
  'Set the Reason: Left over / Excess issued / Quality problem / Other.',
  'Confirm, then Create Transfer, then validate the transfer. The yarn is in stock.',
  'If the returned yarn is itself bad, record Rejected Goods against it afterwards.'],
 ['Yarn Return GYR/2026/0003  reason: Left over after knitting',
  '  Cotton 20/1 Carded  12.40 kg  (from allocation GYA/2026/0004)',
  'Create Transfer -> WH/IN/00061 from Knit Line Mills, validated directly',
  'Stock            : Cotton 20/1 Carded +12.40 kg, available to the next plan'])

question(7, 'Grey Fabric Quality Failure - the four routes', HAVE,
 'A rejection is never a dead end. One Rejected Goods document carries the decision and makes the real '
 'stock movement: Rework sends it back, Downgrade moves it to the leftover location as second quality, '
 'Scrap validates a stock scrap so the loss leaves stock and the accounts, and Return to Supplier creates '
 'the delivery back. Whether the lost quantity is then re-made on the same plan or a new one is the rule '
 'in point 14.',
 ['Garments > Quality > Rejected Goods > New; name the stage, the vendor, the lot/roll, the quantity and the defects.',
  'Press one of: Rework, Downgrade, Scrap, Return to Supplier.',
  'The decision, who took it and the date are stored on the record and in the chatter.',
  'For the replacement quantity, follow point 14 - top up the same plan, or open a new one.'],
 ['Grey Polo Fabric  required 130.44 kg, received 130.44 kg, failed 12.50 kg',
  'Decision Scrap    -> stock scrap SP/00009, 12.50 kg leaves stock and valuation',
  'Replacement       : 12.50 kg short -> see point 14 for which plan carries it'])

question(8, 'Garment Plan Quantity Increase / Decrease', NEW,
 'Use Create New Revision on the plan. The current plan is superseded, a new revision is created on the '
 'same sales order, and every purchase order, transfer and stage plan moves to the new revision, so '
 'nothing is orphaned and the history stays readable. The revision then re-sizes the stage plans it '
 'carried over by itself: the dyeing quantities, the grey fabric requirement, every yarn line and the '
 'cutting quantities are all recalculated from the new order quantity. Only a Planning Manager may '
 're-plan.',
 ['Change the quantity on the sales order line.',
  'On the Garment Plan press Create New Revision (Planning Manager only).',
  'The yarn, fabric, dyeing and cutting figures are already recalculated - open the tabs and check them.',
  'If the quantity went down, cancel the surplus purchase order lines and the surplus allocation; the yarn stays in stock for the next order.',
  'If it went up, Check Stock then Create RFQ buys only the extra.'],
 ['GP/2026/0002 rev 0   1,500 pcs -> yarn required 461.30 kg',
  'Buyer raises to      1,800 pcs',
  'Create New Revision  -> GP/2026/0002 rev 1 (rev 0 = Superseded)',
  '                     -> yarn required 553.56 kg, recalculated by the revision itself',
  'Check Stock          -> free 461.30 kg already bought, procure 92.26 kg',
  'Create RFQ           -> one new RFQ for 92.26 kg only'],
 'This was not there before, but has now been added. Until this version the revision carried the stage '
 'plans across without re-sizing them, so a revised order still showed the old yarn requirement, and '
 'pressing Generate Stage Plans again created a second fabric plan instead of updating the first. Both '
 'are fixed. Purchase orders are still never rewritten behind your back: what was already bought stays '
 'bought, and only the extra appears through Check Stock.')

question(9, 'Yarn Shortage after calculation', HAVE,
 'This is what Check Stock does. The plan calculates what the order needs, compares it with free stock, '
 'and the difference is the procurement quantity on each yarn line. Create RFQ then raises requests for '
 'quotation for that difference only, per vendor, carrying the plan and the sales order. The plan stays '
 'open; its status moves to Yarn Received by itself when the receipts are validated.',
 ['On the Yarn & Fabric Plan press Check Stock. Each yarn line shows Required, Free Stock and To Procure.',
  'Press Create RFQ. One RFQ per vendor, for the shortfall only, referencing the plan and order.',
  'Confirm the RFQs; receipts are inspected on arrival as usual.',
  'The plan moves itself to Yarn Received; production waits for the balance.',
  'Partial production is possible - cutting can post what it actually cut while the rest is still coming.'],
 ['Required            : Cotton 20/1 Carded 315.21 kg',
  'Free stock          : 190.00 kg',
  'To procure          : 125.21 kg   <- Odoo computes this',
  'Create RFQ          : P00031 Star Yarn Traders 125.21 kg (plan GP/2026/0002)',
  'Receipt validated   : plan status -> Yarn Received'])

question(10, 'Grey Fabric Shortage', DECIDE,
 'The shortage is visible today: the Yarn & Fabric Plan shows Expected, Received, Rejected and Balance, so '
 'the missing kilos are on the screen the moment the knitter under-delivers. What the system does not yet '
 'do by itself is decide what to do about it - knit more on the same plan, or open a new one - because '
 'that choice changes costing and traceability. Tell us the rule (point 14) and we build it.',
 ['Open the Yarn & Fabric Plan: Expected vs Received vs Rejected vs Balance per fabric.',
  'Today: raise the extra knitting yourself - either extend the existing knitting order, or create a second one from the same plan.',
  'The additional yarn for it: press Check Stock again; the extra requirement appears as To Procure.',
  'Once the rule in point 14 is agreed, a Top Up Shortage button can do all of this in one press.'],
 ['Grey Polo Fabric  expected 1,000.00 kg',
  '                  received   970.00 kg',
  '                  rejected     0.00 kg',
  '                  balance     30.00 kg   <- visible on the plan now',
  'Today  : raise knitting for 30.00 kg, Check Stock -> extra yarn 31.58 kg (3% loss)',
  'Planned: one Top Up Shortage button doing exactly that, once the rule is fixed'])

question(11, 'Grey Fabric Reordering / Reproduction (1,000 required, 970 available)', DECIDE,
 'Your own example, worked through. Every number is already calculated by the module; the one missing '
 'piece is the automation that chains them together, which waits on the rule in point 14.',
 ['Plan shows balance 30.00 kg (point 10).',
  'Extra yarn for 30.00 kg of grey fabric = 30.00 / (1 - knitting loss). At 3%: 30.93 kg, rounded up to whole bags.',
  'Check Stock on the plan tells you how much of that is already free in the store.',
  'Create the knitting order for 30.00 kg and the allocation for the yarn it consumes.',
  'Both carry the same Garment Plan, so cost and traceability stay on the original order.'],
 ['Required grey fabric  : 1,000.00 kg',
  'Received              :   970.00 kg',
  'Short                 :    30.00 kg',
  'Extra yarn (3% loss)  :    30.93 kg -> 2 bags of 25 kg = 50.00 kg ordered',
  'New knitting order    : 30.00 kg, linked to GP/2026/0002',
  'New allocation        : 30.93 kg to Knit Line Mills, expected output 30.00 kg'])

question(12, 'Fabric Shortage at any stage (knitting, dyeing, finishing)', DECIDE,
 'Each stage already shows its own shortage with the same four figures - sent, expected, received, '
 'rejected - so the gap is visible wherever it happens. Dyeing additionally shows Shortage and Wastage per '
 'colour. The replacement logic is the same question as 10 and 11 and waits on the same rule.',
 ['Knitting: Yarn & Fabric Plan - Expected / Received / Rejected / Balance.',
  'Dyeing: Dyeing Plan per colour - Sent / Expected / Received / Rejected / Shortage / Wastage.',
  'Cutting: Cutting Plan - the reconciliation block, Available vs Consumed vs Wastage vs Remaining.',
  'Raise the replacement at the stage that lost it, keeping the same Garment Plan on the new document.'],
 ['Dyeing lot Navy   sent 65.22 kg, expected 60.00, received 57.80, rejected 1.10',
  '                  shortage 2.20 kg, wastage 6.32 kg',
  'Replacement       : dye 2.20 kg more on the same plan, or accept the short',
  '                    delivery - the rule in point 14 decides which'])

question(13, 'Quantity Revision & Material Recalculation', HAVE,
 'The chain Quantity -> Yarn -> Allocation -> Knitting -> Grey Fabric -> Dyeing -> Finishing is recalculated '
 'by Generate Stage Plans on the new revision, as in point 8. Documents already issued are not rewritten '
 'behind your back: they move to the new revision and you cancel or extend them deliberately. That is the '
 'safe behaviour when purchase orders are already with suppliers.',
 ['Create New Revision, then Generate Stage Plans (point 8).',
  'Purchase orders and transfers move to the new revision automatically.',
  'Cancel surplus purchase order lines yourself if the quantity dropped.',
  'Check Stock + Create RFQ covers an increase, buying only the difference.'],
 ['1,500 -> 1,800 pcs',
  'yarn      461.30 -> 553.56 kg   (recalculated)',
  'already bought     461.30 kg    (purchase orders keep their link)',
  'new RFQ             92.26 kg    (the difference only)'])

question(14, 'The rule: top up the existing plan, or open a new one?', DECIDE,
 'This is the one question the software cannot answer for you, and every automation in 10, 11 and 12 '
 'depends on it. Our recommendation, which we will implement as written unless you change it: top up the '
 'SAME plan when the shortage belongs to the same buyer order and the same delivery date, because cost and '
 'traceability must stay on that order. Open a NEW plan only when the replacement is for a different '
 'delivery, a different buyer order, or a quantity the buyer added later.',
 ['Same order, same delivery date, shortage from loss/rejection -> top up the existing plan.',
  'Buyer increases the order quantity -> Create New Revision (point 8), not a new plan.',
  'Replacement to be shipped separately, or against another order -> new Garment Plan.',
  'Either way the new documents carry a Garment Plan, so nothing is untraceable.'],
 ['Case A  30 kg short on GP/2026/0002, same shipment  -> top up GP/2026/0002',
  'Case B  buyer raises 1,500 -> 1,800 pcs             -> GP/2026/0002 revision 1',
  'Case C  buyer orders 500 pcs more for next month    -> new order, new plan'],
 'Please confirm this rule, or send us yours. It is the only blocker on the shortage automation in 10-12.')

question(15, 'Complete Traceability', HAVE,
 'Every document the module creates carries the Garment Plan, the order project and the order cost centre, '
 'through one helper, so nothing escapes. From any purchase order, transfer, production order, quality '
 'check, rejection, allocation or return you reach the plan, and from the plan you reach all of them.',
 ['Open any document - it shows its Garment Plan (on the Miscellaneous tab of a production order, in the header elsewhere).',
  'Open the Garment Plan - smart buttons lead to the sales order, purchases, transfers, production orders, tasks and profitability.',
  'Switch on Track Yarn and Fabric by Lot in Settings for lot-level traceability from garment back to yarn.',
  'Rejections, returns and reworks all carry the same plan, so a failure is part of the order history, not a separate note.'],
 ['Garment Plan GP/2026/0009',
  '  Sales order S00009   Project S00009 - Tokyo Street Co',
  '  Cost centre EXPORT/TOKYO-STREET-CO/S00009',
  '  12 production orders, 5 purchases, 7 transfers, 13 activities',
  '  rejections, yarn returns and allocations all point back here'])

question(16, 'Approval & Override - who may do what', HAVE,
 'Thirteen roles. The destructive or financial actions need a manager; the day-to-day recording does not. '
 'Every approval stores who approved it, when, and the reason for the last change.',
 ['Planning Manager: approve stage plans, release production, Create New Revision, reopen a plan, change locked quantities.',
  'Quality Manager: override the two new gates (validate a receipt, or register bags, despite a failed inspection).',
  'Delivery Override: ship more than was produced.',
  'Costing: see cost and profitability.',
  'Per-stage managers (yarn, fabric, dyeing, cutting, embroidery, production, quality, packing): their own stage only.',
  'Everyone else records actuals - cut pieces, actual weights, inspection results - without approval rights.'],
 ['Storekeeper   : records bag weights         - no approval needed',
  'Planner       : prepares and submits plans  - no approval needed',
  'Planning Mgr  : approves, releases, re-plans- approval recorded with name + date',
  'Quality Mgr   : overrides a failed-inspection block - logged in the chatter'])

question(17, 'Wrong Yarn received against a Knitting Return', NEW,
 'This is now blocked outright, as your Required Business Rule asked. The system validates Allocation -> '
 'issued yarn -> returned yarn, both when the return is confirmed and again when the transfer is created, '
 'and refuses anything the allocation never issued, naming what was issued instead. It also refuses more '
 'kilos than are still out at the knitter.',
 ['Pick the Allocation on the Yarn Return; only that allocation\'s yarn can be chosen (point 5).',
  'If a wrong yarn is somehow entered, Confirm and Create Transfer both refuse, with the yarn named.',
  'If a wrong receipt was already validated in the past: reverse it with a return transfer on that picking, then record the correct one against the allocation. The chatter on both documents keeps the full trail.',
  'Only confirmed and received returns count against the balance, so an abandoned draft never blocks a real return.'],
 ['Allocation GYA/2026/0004 issued Cotton 20/1 Carded + Polyester 150D/48F',
  'User selects Cotton 30/1 Combed and confirms:',
  '  "Cotton 30/1 Combed was never issued on GYA/2026/0004, so it cannot come',
  '   back against it. That allocation issued: Cotton 20/1 Carded, Polyester',
  '   150D/48F. Receive this yarn on a return without an allocation, or correct',
  '   the line."',
  'Correct yarn, 2.00 kg  -> accepted, state Confirmed',
  'More than is still out -> refused, naming issued and already-returned kilos'])

# ---------------------------------------------------------------- close
heading('What is still open', size=13)
para('Four answers are labelled NEEDS YOUR RULE: points 10, 11, 12 and 14. They are all the same decision - '
     'when a shortage is topped up on the existing plan and when it becomes a new one. The figures are '
     'already calculated and visible on screen; only the automatic chaining waits on your answer. Confirm '
     'the recommendation in point 14, or send us your own rule, and that automation follows.', space=10)
para('Everything marked NEW is built, tested and in the module as of 19.0.3.27.0 - it was not there when '
     'you sent the questionnaire.', space=10)
para('Dot BD Solutions Limited - Rafiur Rahman Rafit - WhatsApp +880 1810-025181 - rafit@dotbdsolutions.com',
     size=9.5, color=MUTED)

out = '/home/odoo-dbsl/Downloads/Odoo 19 Garment Manufacturing - Answered.docx'
doc.save(out)
print('wrote', out)
