O D O O   T R A I N I N G   S E R I E S

Purchase & Procurement
Solutions & Step-by-Step Guide

সমাধান ও ধাপে ধাপে নর্দে শিকা

This document contains complete solutions, step-by-step Odoo instructions,

and detailed answers for all 7 Business Case Studies (including the Master Case

Study).

এই ডকু মেন্টে সকল ৭টি কস স্টাডর সম্পূর্ণ সমোধান, ধাপে ধাপে Odoo নর্ণ শনা এবং

বস্তারত উত্তর রয়েছে।

For Trainers Only: Do not distribute to students before they attempt the case

studies.

ODOO PURCHASE & PROCUREMENT TRAINING

BUSINESS SOLUTIONS

CASE 1

First Purchase — From RFQ to Payment
প্রথম ক্রয় — RFQ থক পেমন্ট পের্দেন্ত

Hint / Topic Reference: Module 14.1 — Purchase Basics & Your First RFQ

Step-by-Step Solution (ধাপে ধাপে সমাধান)

Step 1: Open Purchase App > Click New.

Result: A blank RFQ form opens in Draft status.

Step 2: In the Vendor field, type and select "AgroChem Traders". In the Vendor Reference field, type the

vendor's own sales order number (e.g., ACT-SO-2026-045).

Result: This links your PO to the vendor's internal tracking.

Step 3: Click Products tab > Add a Product. Select "Organic Fertilizer (50 kg)". Set Quantity = 100 and Unit

Price = 1,200.

Result: The Subtotal auto-calculates to BDT 1,20,000.

Step 4: Set Order Deadline = Today + 7 days. Verify Expected Arrival = Today + 14 days (may auto-calculate

from vendor lead time).

Result: These dates control dashboard filters: Late, Waiting, etc.

Step 5: Click "Send by Email". Odoo generates a PDF-attached email. Review and click Send.

Result: Status changes from Draft to RFQ Sent.

Step 6: When the vendor confirms (possibly with a revised price, e.g., BDT 1,250), update the Unit Price on the

product line. Then click "Confirm Order".

Result: Status changes to Purchase Order. The order deadline updates to the confirmation date.

Step 7: A Receipt (Truck icon) smart button appears. Click it. Verify Done Quantity = 100. Click "Validate".

Result: Products are now in warehouse inventory. Status shows Done.

Step 8: Return to the PO. Click "Create Bill". Verify the draft bill total = BDT 1,20,000 (or 1,25,000 if price was

revised). Pass to Accounting.

Result: The bill is linked to both the PO and the receipt for full traceability.

Answers (উত্তর)

A1. Total PO Value: 100 bags x BDT 1,200 = BDT 1,20,000 (before any tax).

A2. Status after sending: The RFQ shows "RFQ Sent" and appears under the "Waiting" filter on the

dashboard.

DOT BD Solutions Limited | Official Odoo Ready Partner

Page 2

ODOO PURCHASE & PROCUREMENT TRAINING

BUSINESS SOLUTIONS

A3. After Validate: The goods are officially recorded in warehouse stock. The inventory quantity of Organic

Fertilizer increases by 100. The receipt status changes to "Done".

A4. Vendor Reference importance: It records the vendor's own order/reference number, making it easier to

communicate about the same order from both sides and search later.

DOT BD Solutions Limited | Official Odoo Ready Partner

Page 3

ODOO PURCHASE & PROCUREMENT TRAINING

BUSINESS SOLUTIONS

CASE 2

Lead Times & Smart Scheduling
লিড টাইম ও স্মাটর্দে শিডউলিং

Hint / Topic Reference: Module 14.2 — Purchase Lead Times & Scheduling + Vendor Pricelists

Step-by-Step Solution (ধাপে ধাপে সমাধান)

Step 1: Go to Inventory > Products > select LCD Panel > open Purchase Tab. Under Vendor Pricelist, add

both vendors with their respective Delivery Lead Time (Vendor A = 10, Vendor B = 15).

Result: Vendor at the TOP of the list becomes the default for auto-reordering.

Step 2: Go to Inventory > Configuration > Settings > Advanced Scheduling. Set Security Lead Time for

Purchase = 3.00 days. Set Days to Purchase = 2.00 days. Click Save.

Result: These are company-wide settings that apply to all products.

Step 3 — Calculation:

Vendor A: Lead Time (10) + Security (3) + Days to Purchase (2) = 15 days total.

Vendor B: Lead Time (15) + Security (3) + Days to Purchase (2) = 20 days total.

Result: Vendor A fits within 20 days comfortably. Vendor B is exactly at the limit — risky.

Step 4: Vendor A can meet the 20-day deadline with 5 days to spare. Vendor B meets it exactly (20 days) but

has zero buffer — any delay means a stockout.

Result: Decision: Choose Vendor A for reliability or Vendor B for cost savings if 20 days is acceptable.

Step 5: On the LCD Panel's Purchase Tab, for Vendor B's line: set Minimum Quantity = 50, Price = 7,800. Add

another line for Vendor B with Min Qty = 0, Price = 8,200 (standard price).

Result: When ordering 200 units from Vendor B, Odoo auto-selects the 7,800 price.

Step 6: Create a new RFQ, select a vendor. Observe: Order Deadline = Today + Days to Purchase. Expected

Arrival = Order Deadline + Vendor Lead Time.

Result: These dates are computed automatically based on your settings.

Step 7: Select Vendor B, set Quantity = 200. The Unit Price auto-fills to BDT 7,800 (volume discount triggered at

50+ units).

Result: Total = 200 x 7,800 = BDT 15,60,000.

Answers (উত্তর)

A1. Vendor A Planning Window: 10 + 3 + 2 = 15 days. Vendor B: 15 + 3 + 2 = 20 days.

A2. Recommendation: Vendor A is safer (15 days vs. 20-day requirement = 5 days buffer). Vendor B is

cheaper but leaves no margin for delays. For urgent orders, choose Vendor A. For cost-sensitive, non-urgent

orders, choose Vendor B.

DOT BD Solutions Limited | Official Odoo Ready Partner

Page 4

ODOO PURCHASE & PROCUREMENT TRAINING

BUSINESS SOLUTIONS

A3. Savings: Vendor A total = 200 x 8,500 = BDT 17,00,000. Vendor B total = 200 x 7,800 = BDT 15,60,000.

Savings = BDT 1,40,000 (8.2% cheaper).

A4. Location: Inventory App > Products > [Select Product] > Purchase Tab > Vendor Pricelist section >

Delivery Lead Time column.

DOT BD Solutions Limited | Official Odoo Ready Partner

Page 5

ODOO PURCHASE & PROCUREMENT TRAINING

BUSINESS SOLUTIONS

CASE 3

Approval Workflow & Safety Warnings
অনুমান প্রক্রয়া ও সতকর্দে তা বাতর্দে া

Hint / Topic Reference: Module 14.3 — Approvals & Warnings

Step-by-Step Solution (ধাপে ধাপে সমাধান)

Step 1: Go to Purchase > Configuration > Settings > Orders. Check "Purchase Order Approval". Set

Minimum Amount = 50,000. Click Save.

Result: Any PO above this threshold now requires admin approval.

Step 2: Go to Settings > Manage Users > select Kamal. Under Inventory section, change Purchase field

from Administrator to User. Save.

Result: Kamal can create RFQs but cannot approve orders above the limit.

Step 3: Log in as Kamal. Create RFQ > add medical supplies totaling BDT 75,000. Click "Confirm Order". The

status changes to "To Approve" — NOT to Purchase Order.

Result: A User-level employee sees the order stuck at "To Approve" and cannot proceed.

Step 4: Log in as Rina. Go to Purchase > Orders. Use the "To Approve" filter. Open the order. Click "Approve

Order". Status changes to Purchase Order.

Result: The order is now confirmed and the normal flow (receive, bill) can continue.

Step 5: Go to Purchase > Orders > Vendors > select PharmaLink > open Internal Notes tab. In the Warning

section, select "Warning". Type: "Caution: This vendor has a history of 3+ day late deliveries. Use only for non-

urgent orders.". Save.

Result: Now a yellow pop-up appears whenever PharmaLink is selected on any RFQ.

Step 6: Go to Products > select "Expired Batch - Paracetamol" > open Purchase Tab > Warning section.

Select "Blocking Message". Type: "BLOCKED: This batch has expired. Do not purchase.". Save.

Result: Odoo will completely prevent this product from being added to any RFQ.

Step 7: Create a new RFQ. Select PharmaLink as vendor — the warning pop-up appears. Click OK to proceed.

Now try to add Expired Batch - Paracetamol — Odoo shows a red error and blocks the action.

Result: Warning = advisory (can continue). Blocking = hard stop (cannot proceed).

Answers (উত্তর)

A1. Status: It changes to "To Approve" instead of "Purchase Order". The user cannot proceed until a manager

approves.

A2. Warning: Shows a pop-up message but allows the user to continue. Blocking Message: Shows an error

and completely prevents the action — the user cannot add that product or select that vendor.

DOT BD Solutions Limited | Official Odoo Ready Partner

Page 6

ODOO PURCHASE & PROCUREMENT TRAINING

BUSINESS SOLUTIONS

A3. Location: Purchase > Orders > Vendors > [Select Vendor] > Internal Notes tab > Warning section.

A4. No. A User-level employee cannot approve their own order if it exceeds the threshold. Only an Administrator

can approve.

DOT BD Solutions Limited | Official Odoo Ready Partner

Page 7

ODOO PURCHASE & PROCUREMENT TRAINING

BUSINESS SOLUTIONS

CASE 4

Call for Tenders — Competitive Bidding
টন্ডার আহ্বান — প্রতাগিতামূলিক রপেত্র

Hint / Topic Reference: Module 14.4 — Call for Tenders + Module 14.6 — Alternative RFQs

Step-by-Step Solution (ধাপে ধাপে সমাধান)

Step 1: Go to Purchase > Configuration > Settings > Orders. Check "Purchase Agreements". Also check

"Purchase Alternatives" for the comparison feature. Click Save.

Result: Both features are needed for the full tender workflow.

Step 2: Go to Orders > Purchase Agreements > New. Set Agreement Type = "Call for Tenders". Set the

Purchase Representative and Agreement Deadline.

Result: In the Agreement Type settings, ensure "Select only one RFQ (exclusive)" is selected.

Step 3: In the Products section, add Portland Cement, Qty = 500, Unit Price = 0.00. Click Confirm.

Result: Leaving price at 0 forces vendors to provide their own quotation.

Step 4: On the tender form, click "New Quotation". Select Shah Cement Depot. Odoo auto-fills products from

the tender. Click Send by Email. Repeat for Bashundhara Traders and Meghna Cement House.

Result: All 3 RFQs are now linked to the main Call for Tender document.

Step 5: Open each RFQ and update the Unit Price with the vendor's quoted price:

- Shah Cement Depot: BDT 480/bag (Total: BDT 2,40,000)

- Bashundhara Traders: BDT 450/bag (Total: BDT 2,25,000)

- Meghna Cement House: BDT 470/bag (Total: BDT 2,35,000)

Result: Save each RFQ after updating the price.

Step 6: Return to the Call for Tender. Click the RFQs/Orders smart button. Click "Compare Product Lines".

Odoo shows all 3 bids in a comparison table. Green highlights indicate the best price and fastest delivery.

Result: This is the key decision-making view for the procurement team.

Step 7: Click "Confirm Order" on Bashundhara Traders (cheapest at BDT 450). Since Exclusive mode is on,

Odoo auto-cancels the other two RFQs.

Result: The winning RFQ becomes a Purchase Order; others show status "Cancelled".

Answers (উত্তর)

A1. Cost Difference: Cheapest (Bashundhara) = 500 x 450 = BDT 2,25,000. Most Expensive (Shah) = 500 x

480 = BDT 2,40,000. Difference = BDT 15,000.

A2. Green Highlight: Indicates the best price and/or fastest delivery date among all competing bids.

A3. Exclusive Mode: Losing RFQs are automatically cancelled by Odoo when the winning bid is confirmed.

DOT BD Solutions Limited | Official Odoo Ready Partner

Page 8

ODOO PURCHASE & PROCUREMENT TRAINING

BUSINESS SOLUTIONS

A4. Yes! In the Compare Product Lines view, you can click "Choose" for different products from different

vendors — effectively splitting the order. For example, you could buy Cement from Vendor B and a different

product from Vendor A.

DOT BD Solutions Limited | Official Odoo Ready Partner

Page 9

ODOO PURCHASE & PROCUREMENT TRAINING

BUSINESS SOLUTIONS

CASE 5

Blanket Order — Long-Term Supply Agreement
ব্ল্যাংকট অডর্দে ার — ীর্দেময়াী সরবরাহ চুক্তি

Hint / Topic Reference: Module 14.5 — Blanket Orders + Bill Control & 3-Way Matching

Step-by-Step Solution (ধাপে ধাপে সমাধান)

Step 1: Go to Orders > Purchase Agreements > New. Set Agreement Type = "Blanket Order". Select

Vendor = Kazi Farms Wholesale.

Result: Blanket Order is a long-term contract, unlike a one-time tender.

Step 2: Set Agreement Validity: Start = 01/01/2026, End = 31/12/2026. Add product: Chicken Breast, Total

Qty = 12,000 kg, Unit Price = BDT 320. Click Confirm.

Result: Total agreement value = 12,000 x 320 = BDT 38,40,000.

Step 3: On the Blanket Order, click "New Quotation". Set Order Deadline and Expected Arrival for January.

Change Quantity to 1,000 kg. Click Confirm Order.

Result: This is the first of 12 monthly purchase orders against the blanket agreement.

Step 4: Click Receive Products. In the receipt, set Done Quantity = 950 (not 1,000 — partial delivery). Click

Validate.

Result: Only 950 kg enters inventory. The system records this discrepancy.

Step 5: Go to Purchase > Configuration > Settings > Invoicing. Set Bill Control = Received Quantities.

Check 3-Way Matching. Click Save.

Result: With Received Quantities, the bill can only be created after goods are received.

Step 6: Return to the PO. Click "Create Bill". Odoo creates a bill for 950 kg x BDT 320 = BDT 3,04,000 (not

1,000 kg). Check the "Should be Paid" field.

Result: Since PO was for 1,000 but receipt was 950, there is a discrepancy.

Step 7: The "Should be Paid" field may show "Exception" because the billed quantity (950) differs from

ordered (1,000). The accounting team should investigate before paying.

Result: 3-Way Matching compares PO (1,000) vs Receipt (950) vs Bill (950).

Step 8: Open the Blanket Order. The Ordered column now shows 1,000/12,000. Remaining = 11,000 kg for the

rest of the year.

Result: The smart button shows all linked POs and their statuses.

Answers (উত্তর)

A1. Total Blanket Order Value: 12,000 kg x BDT 320 = BDT 38,40,000. Compared to market rate: 12,000 x

360 = BDT 43,20,000. Annual savings = BDT 4,80,000.

DOT BD Solutions Limited | Official Odoo Ready Partner

Page 10

ODOO PURCHASE & PROCUREMENT TRAINING

BUSINESS SOLUTIONS

A2. 3-Way Matching Status: The "Should be Paid" field shows "Exception" because PO quantity (1,000) does

not match Receipt quantity (950). The accounting team should verify with the vendor whether the remaining 50

kg will be delivered separately or if the order should be adjusted.

A3. Remaining: Total = 12,000 kg. Ordered so far = 1,000 kg. Remaining = 11,000 kg for February through

December.

A4. Ordered Quantities: Bill can be created immediately after PO confirmation (even before receiving goods)

— suitable for services or prepayment. Received Quantities: Bill can only be created after goods are physically

received and validated — prevents overpayment for physical goods.

DOT BD Solutions Limited | Official Odoo Ready Partner

Page 11

ODOO PURCHASE & PROCUREMENT TRAINING

BUSINESS SOLUTIONS

CASE 6

Purchase Templates & EDI Integration
পোরচজ টমপ্লেট ও EDI ইন্টগ্রেশিন

Hint / Topic Reference: Module 14.7 — Purchase Templates + Module 14.8 — EDI (Purchase to Sales Order)

Step-by-Step Solution (ধাপে ধাপে সমাধান)

Part A — Purchase Template

Step 1: Go to Orders > Purchase Agreements > New. Set Vendor = Daily Fresh Suppliers. Set Agreement

Type = "Purchase Template".

Result: This is a reusable shortcut, not a contract with total quantity tracking.

Step 2: Add all 4 products with standard quantities: Fresh Milk (50L), Coffee Beans Arabica (20 kg), Sugar (30

kg), Paper Cups Large (500 pcs). Click Confirm.

Result: The template is now active and ready to use.

Step 3: Click "New Quotation". Odoo creates a pre-filled RFQ with vendor, all products, and exact quantities

from the template.

Result: Unlike Blanket Orders (where qty defaults to 0), templates copy the full quantity.

Step 4: Modify as needed — e.g., change Coffee Beans from 20 kg to 25 kg this week. Remove or add items if

necessary. Click Send by Email > Confirm Order.

Result: Each order from the template is independent — no running total.

Part B — EDI Integration

Step 5: Go to Purchase App > New. Create a PO: Vendor = BeanMart, Product = Arabica Coffee Beans, Qty =

100 kg, Price = BDT 2,500/kg. Click Confirm Order.

Result: This generates a structured Purchase Order.

Step 6: BeanMart's representative logs into CafeBlend's Odoo Portal > Our Orders. Opens PO > Clicks

"Connect with your software" > Copies the provided URL. Pasting this URL in a browser downloads the XML

file.

Result: XML is preferred over PDF because it contains structured, machine-readable data.

Step 7: In BeanMart's Odoo, go to Sales App. In list view, click "Upload" (next to New). Select the XML file. A

new Sales Order is instantly created with: Customer = CafeBlend, Product = Arabica Coffee Beans, Qty = 100,

Price = BDT 2,500.

Result: The XML file is attached in the chatter for traceability.

Answers (উত্তর)

DOT BD Solutions Limited | Official Odoo Ready Partner

Page 12

ODOO PURCHASE & PROCUREMENT TRAINING

BUSINESS SOLUTIONS

A1. Purchase Template vs. Blanket Order: A Template is a reusable shortcut for creating independent,

recurring orders (no total quantity tracking). A Blanket Order is a contract for a specific total quantity over a time

period, with running totals.

A2. Yes! When you create an RFQ from a template, it copies the exact quantities from the template. (Blanket

Orders default to 0 and you specify per delivery.)

A3. XML format is used for EDI. XML is preferred over PDF because it is structured and machine-readable

— products, quantities, and prices can be auto-mapped. PDF is a visual format that cannot be automatically

parsed.

A4. Location: The XML file is attached in the Chatter (message log) of the newly created Sales Order for full

traceability.

DOT BD Solutions Limited | Official Odoo Ready Partner

Page 13

ODOO PURCHASE & PROCUREMENT TRAINING

BUSINESS SOLUTIONS

CASE 7

MASTER CASE — DBSL Furniture House: Complete
Procurement Cycle
মাস্টার কস — DBSL Furniture House: সম্পূর্দে ক্রয় চক্র

Hint / Topic Reference: ALL MODULES — 14.1, 14.2, 14.3, 14.4, 14.5, 14.6, 14.7, 14.8 (Full End-to-End
Workflow)

Step-by-Step Solution (ধাপে ধাপে সমাধান)

PHASE 1 — System Configuration

Step 1: Go to Inventory > Products > select each raw material > Purchase Tab > set Delivery Lead Time per

vendor (WoodMart=12, Forest Timber=18, SteelPro=10, ComfortFoam=15).

Result: Lead times now feed into Odoo's automatic scheduling.

Step 2: Inventory > Configuration > Settings > Advanced Scheduling. Set Security Lead Time for

Purchase = 3.00, Days to Purchase = 2.00. Save.

Result: Buffer days protect against unexpected delays.

Step 3: Purchase > Configuration > Settings > Orders. Enable Purchase Order Approval, set Minimum

Amount = 1,00,000. Also enable Warnings, Purchase Agreements, and Purchase Alternatives. Save.

Result: All required features are now active in one go.

Step 4: Settings > Manage Users > select Ms. Fatima > set Purchase = User (not Administrator). Save.

Result: Fatima can now create RFQs but cannot approve large orders.

Step 5: Purchase > Vendors > select ComfortFoam Ltd. > Internal Notes tab > Warning section > select

"Warning" > type the message. Save. For damaged variants, go to the product > Purchase tab > set "Blocking

Message".

Result: Warnings/blockers prevent costly mistakes.

PHASE 2 — Vendor Pricelist

Step 6: Open Teakwood Planks product > Purchase Tab. Add line 1: WoodMart BD, Price=850, Min Qty=1,

Lead Time=12. Add line 2: Forest Timber, Price=720, Min Qty=100, Lead Time=18. Drag WoodMart BD to the

TOP.

Result: The vendor at the top is the default for auto-reordering.

PHASE 3 — Call for Tender

Step 7: Orders > Purchase Agreements > New. Agreement Type = Call for Tenders. Add product Teakwood

Planks, Qty=500, Price=0.00. Confirm.

Result: Vendors will provide their own quotes.

DOT BD Solutions Limited | Official Odoo Ready Partner

Page 14

ODOO PURCHASE & PROCUREMENT TRAINING

BUSINESS SOLUTIONS

Step 8: Click New Quotation > select WoodMart BD > Send by Email. Repeat for Forest Timber. Update each

RFQ with quoted prices when received. Click Compare Product Lines on the tender. Decide based on price

AND timeline.

Result: Comparison view highlights the best offer in green.

Decision: WoodMart BD: 12+3+2 = 17 days planning window, fits 45-day deadline easily. Forest Timber:

18+3+2 = 23 days, also fits. Forest Timber saves 500x130=BDT 65,000. If quality is equal, choose Forest

Timber for cost savings.

Result: Always weigh cost vs. risk before deciding.

PHASE 4 — Approval Workflow

Step 9: Login as Ms. Fatima. Create RFQ: SteelPro Industries, 200 Steel Frames at BDT 600 = BDT 1,20,000.

Click Confirm Order > status changes to "To Approve".

Result: Fatima cannot proceed because amount exceeds 1,00,000.

Step 10: Login as Mr. Karim. Purchase > Orders > filter "To Approve" > open the order > click Approve

Order. Status becomes Purchase Order.

Result: Approval workflow ensures management oversight on large spends.

PHASE 5 — Blanket Order

Step 11: Orders > Purchase Agreements > New. Agreement Type = Blanket Order, Vendor = Daily Office

Supplies, Validity = full year. Add products with total annual quantity. Confirm.

Result: Locks in pricing for the whole year.

Step 12: Click New Quotation on the Blanket Order monthly. The Ordered column tracks running totals (e.g.,

1,000/12,000).

Result: Each delivery is a separate PO under the same agreement.

PHASE 6 — Purchase Template

Step 13: Orders > Purchase Agreements > New. Agreement Type = Purchase Template. Add products:

Paper (50), Pens (100), Ink (10). Confirm.

Result: Template is now reusable for weekly stocking.

Step 14: Click New Quotation on the template > Odoo pre-fills everything > customize as needed > Send &

Confirm.

Result: Saves significant time on recurring orders.

PHASE 7 — Alternative RFQs

Step 15: Create RFQ for 200 Foam Cushions with ComfortFoam (warning appears). Open the Alternatives tab

> Create Alternative > select Backup Vendor 1. Repeat for Backup Vendor 2.

Result: Three vendors are now competing for the same order.

DOT BD Solutions Limited | Official Odoo Ready Partner

Page 15

ODOO PURCHASE & PROCUREMENT TRAINING

BUSINESS SOLUTIONS

Step 16: After all quotes arrive, click Compare Product Lines. Click Choose on the winning vendor > Confirm

Order. Choose Cancel Alternatives in the popup.

Result: Losing RFQs are automatically cancelled.

PHASE 8 — 3-Way Matching

Step 17: Purchase > Configuration > Settings > Invoicing. Bill Control = Received Quantities. Enable 3-Way

Matching. Save.

Result: Now bills can only be created after physical receipt.

Step 18: On the Teakwood PO, click Receive Products. Set Done Quantity = 495 (5 damaged). Validate.

Return to PO > Create Bill. Check the "Should be Paid" field — it shows "Exception".

Result: Discrepancy flagged for accounts to investigate.

Step 19: Ms. Nazia (Accounts) sees the Exception, contacts vendor, agrees to replacement of 5 damaged

pieces. Bill is adjusted to 495 units. Payment processed only for what was received and verified.

Result: 3-Way Matching just saved BDT 4,250 (5 x 850).

PHASE 9 — EDI

Step 20: Once manufacturing is done, generate the customer invoice. SquareTech logs into DBSL's customer

portal > Our Orders > opens the relevant order > clicks "Connect with your software" > copies URL > pastes

in browser > downloads XML file.

Result: Structured data, no manual entry needed.

Step 21: SquareTech goes to their own Odoo > Sales App > Upload button > selects the XML > a new Sales

Order is auto-created with all data correctly mapped. The XML is attached to the Sales Order's chatter for

traceability.

Result: Zero data entry errors. Perfect for B2B partnerships.

PHASE 10 — Reporting

Step 22: Open the Purchase Dashboard. Review: Total RFQs sent, Average purchase lead time, Total spend

last 7 days. Use Reporting > Purchase Analysis to filter by vendor and identify top performers.

Result: Data-driven decisions for next quarter's vendor strategy.

Answers (উত্তর)

A1. Total Project Spend on Raw Materials:

• Teakwood (500 x 720 from Forest Timber) = BDT 3,60,000

• Steel Frames (200 x 600) = BDT 1,20,000

• Foam Cushions (200 x ~450 average) = BDT 90,000

Total = BDT 5,70,000 (excluding stationery, services, and damages adjustment).

DOT BD Solutions Limited | Official Odoo Ready Partner

Page 16

ODOO PURCHASE & PROCUREMENT TRAINING

BUSINESS SOLUTIONS

A2. Recommended: Forest Timber Co.

Calculation: 18 + 3 + 2 = 23 days planning window. Customer deadline = 45 days. Buffer = 22 days — plenty of

time. Savings = 500 x (850-720) = BDT 65,000. Choose Forest Timber unless quality is materially worse. Risk

mitigation: Place the order immediately to maximize the buffer.

A3. Approval Reason: Ms. Fatima has User-level access, so any order above the BDT 1,00,000 threshold

gets routed to "To Approve". Mr. Karim has Administrator access, so his orders bypass this check and confirm

directly. This is by design — segregation of duties ensures spending oversight.

A4. 3-Way Matching compares: (1) Purchase Order (what was ordered) ↔ (2) Warehouse Receipt (what was
physically received) ↔ (3) Vendor Bill (what the vendor is charging). Action: Accounts should NOT pay until

investigating: Why are 5 units missing? Was it shipping damage? Did the vendor short-ship? Should we deduct

BDT 4,250 from the bill or wait for replacement? Always resolve exceptions before payment.

A5. EDI Advantages over PDF:

1. Zero manual entry — products, quantities, prices auto-fill in the receiver's system.

2. 100% accuracy — no typos or transcription errors.

3. Speed — what took 30 minutes manually takes 30 seconds.

4. Traceability — XML file attached to chatter as audit trail.

5. Scalability — perfect for high-volume B2B relationships.

A6. All 8 modules are used in this Master Case:

• 14.1 (Purchase Basics): Phase 4 — creating RFQs, sending, confirming.

• 14.2 (Lead Times & Pricelists): Phases 1-2 — vendor lead times, planning windows, volume pricing.

• 14.3 (Approvals & Warnings): Phases 1, 4 — user roles, approval thresholds, vendor warnings.

• 14.4 (Call for Tenders): Phase 3 — competitive bidding for teakwood.

• 14.5 (Blanket Orders + Bill Control): Phases 5, 8 — annual stationery contract, 3-way matching.

• 14.6 (Alternative RFQs): Phase 7 — backup vendors for foam cushions.

• 14.7 (Purchase Templates): Phase 6 — weekly recurring stationery orders.

• 14.8 (EDI): Phase 9 — XML data exchange with the customer SquareTech.

This is what makes Odoo Purchase a complete procurement platform — every feature works together.

DOT BD Solutions Limited | Official Odoo Ready Partner

Page 17


