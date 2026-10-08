ODOO PURCHASE TRAINING (cid:127) TODAY'S CLASS WORKBOOK

Today's Tasks &
Business Case
Study

Topics Covered Today:

New Vendor / Contact

Auto-Complete

Multiple Vendors

Product Create

BD Tax Auto Add

Vendor Pricelist

Volume Discount

RFQ Creation

Print RFQ

Send by Email

Lead Time

Confirm Order

Validate Receipt

Vendor Bill

3-Way Match

nn 6 Practical Tasks

Hands-on Odoo exercises based on exactly what was taught

today.

n 1 Business Case
Study

ZaraPharm Trading Co. — 8 questions applying today's Odoo

skills.

n Total Est. Time

Tasks: ~2.5 hours | Case Study: ~45 minutes

n Note to Students

All tasks are based on exactly what was covered in today's class. Complete them in order in

your Odoo training environment. For the Case Study, write your answers in the spaces

provided — use specific Odoo feature names, menu paths, and settings in your responses.

SECTION 1 OF 2 (cid:127) TODAY'S PRACTICAL TASKS

6 Hands-On Odoo Tasks

Complete each task in your Odoo training environment. Every task maps directly to what was
demonstrated in today's session. Each has a Deliverable you must submit.

Task 1

Create New Vendors and Link Multiple Vendors to One Product

New Vendor / Contact

Auto-Complete

Multiple Vendors

n Est. Time: 20–25 min

n Objective: Add two new vendors as contacts in Odoo, then link both to a single product with
different prices and lead times.

Steps to Follow

1

2

3

4

5

6

7

8

9

Go to Purchase App ﬁ Orders ﬁ Vendors ﬁ click New.

Fill in Vendor 1: Company Name: 'Dhaka Medical Suppliers', Phone, Email, Billing
Address, and Tax ID (TIN). Save.

Click New again. Fill in Vendor 2: Company Name: 'Chittagong Trade Co.', same fields.
Save.

Now go to Purchase App ﬁ Products ﬁ select any existing product (e.g., Gloves Box-L).

Open the Purchase tab. Click 'Add a line' ﬁ select 'Dhaka Medical Suppliers'. Set price:
420 BDT, Lead Time: 5 days.

Click 'Add a line' again ﬁ select 'Chittagong Trade Co.'. Set price: 390 BDT, Lead Time: 8
days.

Notice the vendor order — drag Dhaka Medical Suppliers to the TOP (they are your
priority vendor).

Create a new RFQ ﬁ start typing 'Dhaka Med' in the Vendor field ﬁ observe the
auto-complete suggestion appear.

Select the vendor — observe that price (420 BDT) auto-fills from the pricelist.

n Deliverable: Screenshot of the product's Purchase tab showing both vendors +
screenshot of the RFQ with auto-filled price.

Task 2

Create an RFQ, Send by Email, and Download/Print It

RFQ Creation

Print RFQ

Send by Email

Download

n Est. Time: 20 min

n Objective: Create a complete RFQ for a vendor and practise both ways of sharing it: email and
print/download.

Steps to Follow

1

2

3

4

5

6

7

8

9

Go to Purchase App ﬁ click New to create a fresh RFQ.

Select Vendor: 'Dhaka Medical Suppliers' (created in Task 1). Observe address and
currency auto-fill.

Set Order Deadline: 7 days from today.

Go to Products tab ﬁ click 'Add a product' ﬁ select 'Gloves Box-L', Quantity: 100.

Observe the Unit Price auto-fills to 420 BDT from the vendor pricelist. Note the tax field.

Click 'Add a note' ﬁ type: 'Please confirm stock availability before delivery.'

Click 'Print RFQ' ﬁ a PDF downloads to your browser. Open it and verify all fields are
correct.

Click 'Send by Email' ﬁ review the auto-generated email template and the PDF attached.

Click Send. Observe the RFQ status changes from 'RFQ' to 'RFQ Sent'.

n Deliverable: Screenshot of the downloaded/printed RFQ PDF + screenshot showing
'RFQ Sent' status on the form.

Task 3

Create a New Product with BD Tax Auto-Applied on RFQs

Product Create

BD Tax Auto Add

Purchase Tab

n Est. Time: 20–25 min

n Objective: Create a new product, configure Bangladesh VAT (15%) to auto-add on purchase,
and verify it appears on a test RFQ.

Steps to Follow

1

2

3

4

5

6

7

8

9

Go to Purchase App ﬁ Products ﬁ click New.

Product Name: 'Surgical Mask Box (50pcs)'. Product Type: Storable Product.

Set Cost (purchase price): 350 BDT. Set Sales Price: 500 BDT.

Open the Purchase tab. Under 'Vendor Bills' section, find the Taxes field.

Click the Taxes field ﬁ search for and select 'Tax 15%' (or the BD VAT rate in your
system). Save.

Now add a vendor to this product: click 'Add a line' ﬁ select any vendor ﬁ Price: 350
BDT, Lead Time: 3 days.

Create a new RFQ ﬁ select the same vendor ﬁ add product 'Surgical Mask Box (50pcs)',
Qty: 10.

Observe the Taxes column on the product line — 15% tax should appear automatically.

Check the bill total: 10 × 350 = 3,500 BDT + 15% tax (525 BDT) = Total: 4,025 BDT.

n Deliverable: Screenshot of the product's Purchase tab showing the 15% tax +
screenshot of the RFQ showing auto-added tax on the line.

Task 4

Configure Vendor Pricelist with a Volume Discount

Vendor Pricelist

Volume Discount

Auto Price Update

n Est. Time: 20 min

n Objective: Set up two price tiers for a vendor so Odoo auto-switches price when order quantity
crosses the threshold.

Steps to Follow

1

2

3

4

5

6

7

8

9

Go to Products ﬁ select 'Gloves Box-L' ﬁ open Purchase tab.

Edit the 'Dhaka Medical Suppliers' line. Standard price: 420 BDT (any quantity).

Click the arrow icon on the vendor line (or edit inline) to add a second price rule.

Second rule: Minimum Quantity = 50, Price = 380 BDT (approx 10% discount for bulk).

Save the product.

Create a new RFQ ﬁ Vendor: Dhaka Medical Suppliers ﬁ add Gloves Box-L, Qty: 10.

Verify Unit Price = 420 BDT (below threshold).

Change Qty to 50. Verify Odoo auto-updates Unit Price to 380 BDT.

Calculate and note the saving: 50 × 420 = 21,000 vs 50 × 380 = 19,000 — saving: 2,000
BDT.

n Deliverable: Two screenshots: Qty 10 showing 420 BDT price + Qty 50 showing 380
BDT auto-applied.

Task 5

Set Lead Times and Complete Full Order Confirmation + Validation

Lead Time

Confirm Order

Validate

Receipt

n Est. Time: 25–30 min

n Objective: Configure vendor lead time, confirm a purchase order, receive goods, and validate
stock entry.

Steps to Follow

1

2

3

4

5

6

7

8

9

Go to Purchase ﬁ Configuration ﬁ Settings ﬁ Advanced Scheduling.

Set Security Lead Time for Purchase: 2 days. Days to Purchase: 1 day. Click Save.

Go to Products ﬁ Gloves Box-L ﬁ Purchase tab ﬁ Dhaka Medical Suppliers ﬁ set Lead
Time: 5 days.

Create a new RFQ ﬁ Vendor: Dhaka Medical Suppliers ﬁ Gloves Box-L, Qty: 50.

Note the auto-calculated dates: Order Deadline = Today +1 day. Expected Arrival =
Deadline +5 days.

Manually verify: write down the dates and check they match what Odoo shows.

Click 'Confirm Order'. Status changes to 'Purchase Order'. A Receipt (truck icon) appears
top-right.

Click the Truck icon ﬁ 'Receive Products' screen opens. Verify Qty = 50. Click 'Validate'.

Return to the Purchase Order. Check the Receipt status shows 'Done'. Stock has been
updated.

n Deliverable: Screenshots of: (a) RFQ showing auto-calculated dates, (b) confirmed
PO status, (c) validated receipt screen.

Task 6

Create Vendor Bill with Auto-Applied Tax and Verify 3-Way Match

Vendor Bill

BD Tax

Create Bill

3-Way Match

n Est. Time: 20 min

n Objective: Generate a vendor bill from a confirmed and validated PO, verify BD tax auto-applies,
and check the Should Be Paid status.

Steps to Follow

1

2

3

4

5

6

7

8

Open the Purchase Order confirmed in Task 5 (Gloves Box-L, Qty 50, Dhaka Medical
Suppliers).

Confirm the receipt is validated (status: Done). The PO status should now show 'Waiting
Bills'.

Click 'Create Bill'. Odoo auto-fills the bill with product, quantity, price, and taxes.

Verify on the bill: Quantity = 50, Unit Price = 380 BDT, Tax = 15% auto-applied.

Check the bill total: 50 × 380 = 19,000 + 15% (2,850) = 21,850 BDT total.

Look for the 'Should Be Paid' field on the bill (3-Way Matching indicator). It should show
'Yes'.

Click 'Confirm Bill'. Status changes from Draft to Posted.

Observe the bill is now linked to the PO — go back to the PO and count the Bills smart
button (should show 1).

n Deliverable: Screenshot of the confirmed vendor bill showing auto-tax + 'Should Be
Paid: Yes' + bill total amount.

SECTION 2 OF 2 (cid:127) TODAY'S BUSINESS CASE STUDY

ZaraPharm Trading Co.

n ZaraPharm Trading
Co.

Today's Class — Business Case Study

Background & Scenario
ZaraPharm  Trading  Co.

is  a  pharmaceutical  product  distributor  operating

from  Dhaka,

Bangladesh.  They  supply  hospitals,  clinics,  and  pharmacies  across  the  country  with  medicines,

medical consumables, and lab equipment.

The company currently has 18 regular vendors — some local, some from Chittagong and Sylhet.

They have just subscribed to Odoo and you, as the Odoo Purchase consultant, have been asked

to set up their procurement system from scratch.

Today  you  covered  the  core  building  blocks:  creating  vendors  and  contacts,  building  products,

setting  up  vendor  pricelists,  configuring  BD  tax,  creating  and  sending  RFQs,  setting  lead  times,

confirming orders, receiving goods, and creating vendor bills. The business owner, Mr. Karim, has

given you a list of his immediate problems and needs.

Company Profile

Company

ZaraPharm Trading Co.

Location

Dhaka, Bangladesh

Team

25 staff, 3 in purchasing

Vendors

18 active vendors (local + outstation)

Key Products

Medicines, consumables, lab equipment

Tax Rate

BD VAT 15% applicable on most purchases

Problem

Everything is manual — WhatsApp orders, Excel sheets, zero

tracking

Current Problems — Mr. Karim's Pain Points

1

2

3

4

5

6

Mr. Karim has 5 vendors supplying the same product (Surgical Gloves) at different prices.
He has no way to see who is cheapest without calling each one manually.

Tax (15% VAT) is added manually to every invoice — mistakes happen and sometimes tax
is forgotten entirely.

New vendors are added to a WhatsApp group — no formal vendor record exists anywhere
with their address, TIN, or bank details.

When goods arrive, the team has no idea if the quantity matches what was ordered — they
just unbox and put on the shelf.

Two vendors offer a discount if ZaraPharm orders 100+ units — but the team never tracks
this and always misses the discount.

There is no record of expected delivery dates — goods arrive whenever and the team is
caught off guard.

n Instructions

Read the ZaraPharm scenario carefully. For each question, apply today's Odoo skills to give

a practical answer. Use specific Odoo menu paths, feature names, and field names in your

responses. All questions are based on what was taught in today's class.

Case Study Questions

Q1

Mr. Karim wants to store all 18 vendor records properly in Odoo with their name, phone,

email, address, and TIN number. Which Odoo feature handles this, and what is the

correct menu path to create a new vendor? What fields would you make sure to fill in for

each vendor?

n Hint: Think about the Contacts/Vendor form and what fields are available.

Your Answer:

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

Q2

Five vendors supply the same Surgical Gloves product at different prices. How would

you set up Odoo so that when a staff member selects a vendor on an RFQ, the correct

price auto-fills automatically? Describe the configuration steps on the product form.

n Hint: Think about the Purchase tab on the product form and the Vendor Pricelist feature.

Your Answer:

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

Q3

ZaraPharm needs 15% BD VAT to auto-apply every time a purchase order line is created

for any medicine product. What is the exact setting in Odoo that makes this happen

automatically? Describe the steps to configure it and what it looks like on an RFQ.

n Hint: Consider where tax is set on a product and how it flows to the RFQ line and vendor bill.

Your Answer:

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

Q4

Two vendors offer ZaraPharm a 12% discount when they order 100 or more units of

Surgical Gloves. How would you configure this in Odoo's vendor pricelist so the

discount applies automatically when the quantity threshold is met? Show the price

rules you would set up.

n Hint: Think about volume-based price breaks in the vendor pricelist (multiple price lines per vendor).

Your Answer:

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

Q5

Mr. Karim wants to send a formal RFQ to a new vendor via email AND also print a

physical copy to keep in the office file. Describe both steps in Odoo — what happens to

the RFQ status after each action, and what does the auto-generated email contain?

n Hint: Consider the 'Send by Email' and 'Print RFQ' buttons and what status changes they trigger.

Your Answer:

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

Q6

Vendor A takes 6 days to deliver Surgical Gloves after a PO is confirmed. ZaraPharm

needs a 2-day safety buffer, and the vendor needs 1 day to review RFQs. Calculate the

Total Planning Window. Then describe which three Odoo settings you would configure

and where to find them.

n Hint: Use: Vendor Lead Time + Security Lead Time + Days to Purchase = Total Planning Window.

Your Answer:

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

Q7

A shipment of 200 boxes of lab equipment arrives. The team needs to verify the received

quantity matches the Purchase Order, and then officially add the goods to warehouse

stock. Describe the exact steps in Odoo from the confirmed PO to the validated stock

entry.

n Hint: Think about the Receive Products button, the receipt screen, quantity verification, and Validate.

Your Answer:

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

Q8 — Open Ended

Mr. Karim asks: 'After today's setup — vendors, products, tax, pricelists, lead times,

RFQs and receipts — what can my team now do in Odoo that they couldn't do before?'

Write a summary (5–6 points) as if you are presenting to Mr. Karim at the end of today's

training session.

n Hint: Think about each topic covered in today's class and the real-world benefit it delivers to ZaraPharm.

Your Answer:

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

___________________________________________________________________________________________

_____

Odoo Purchase Training (cid:127) Today's Tasks & Business Case Study (cid:127) ZaraPharm — ZaraPharm Trading Co.


