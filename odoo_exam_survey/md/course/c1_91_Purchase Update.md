O D O O T R A I N I N G S E R I E S
Purchase &
Procurement
ক্রয় ও প্র(cid:5)কি(cid:7)উরমে(cid:11)ন্ট
Chapter 2: Core Concepts • 14.1–14.8: Practical Odoo Workflow
Total Module Time: 2:30 – 3 Hours

| A P P   O | V E R V I E | W   —   B | E F O R E   Y | O U   B E | G I N |
| --------- | ----------- | --------- | ------------- | --------- | ----- |
Odoo Purchase App: Feature Overview
What the app can do — read this first before diving into concepts and workflows.
Before learning the concepts and workflows, it helps to understand the full scope of what Odoo
Purchase can do. The feature set below is what you will be practising throughout this training.
| 🚀  Clean & Fast UI |     |     |     | 📋  Control Vendor Bills |     |
| ------------------ | --- | --- | --- | ----------------------- | --- |
Modern interface designed for inventory  Compare Purchase Order, Vendor Bill, and
management. Get more done with or without  Receipt (3-way matching) to ensure you pay the
| barcode scanners.   |     |     |     | correct amount.   |     |
| ------------------- | --- | --- | --- | ----------------- | --- |
| 📣  Purchase Tenders |     |     |     | 📅  Blanket Orders |     |
Launch tenders, collect vendor bids, compare  Buy goods from a supplier at a negotiated price
offers side-by-side, and send POs to the best  on a recurring basis over a specific time period.
supplier.
| 📧  Send RFQs by Email/Post |     |     |     | 🔄  Automate Ordering |     |
| -------------------------- | --- | --- | --- | -------------------- | --- |
Send Requests for Quotation by email directly  Set up rules to automatically send RFQs and
from the app, or print and send by post in one  create POs based on stock levels and minimum
| click.                      |     |     |     | quantities.            |     |
| --------------------------- | --- | --- | --- | ---------------------- | --- |
| 📦  Manage Incoming Products |     |     |     | 📊  Inventory Forecasts |     |
Track stock and determine quantity and storage  Get forecasts of product availability based on
locations for each batch of items you receive. confirmed sales, purchase, or manufacturing
orders.
| 🏷️  Product Variants Grid |     |     |     | 💱  Units of Measure |     |
| ------------------------- | --- | --- | --- | ------------------- | --- |
Add product variants (size, color, etc.) using a  Purchase in different units of measure — Odoo
matrix grid when creating purchase orders. automatically handles the conversion.
| 🏢  Multi-Company Rules |     |     |     | 📈  Dashboards & Reporting |     |
| ---------------------- | --- | --- | --- | ------------------------- | --- |
Automatically reconcile transactions across  Use predefined dashboards or build your own.
group companies. Mirror sales and purchase  Share filters and analyse vendor quality with
| orders in multi-company setups. |     |     |     | advanced reporting. |     |
| ------------------------------- | --- | --- | --- | ------------------- | --- |
Requests for Quotation — Feature Detail
The RFQ system is the heart of the Purchase module. Here is a breakdown of every capability:

Feature What it does
Create RFQs per Product Configure each product to auto-generate RFQs for its assigned
suppliers.
Multi-Item RFQs Send requests for multiple products in a single RFQ to any
supplier.
Personalised Messages Add a custom message to each supplier for every RFQ you send
out.
Automated RFQ Rules Define rules to auto-send RFQs when stock falls below a set
threshold.
Vendor Reference Tracking Record the supplier's own reference number on each product for
quick lookup.
Procurement Rules Rank suppliers by priority, record lead times and minimum
quantities per product.
Ideal Search Filters Search products using the supplier reference directly on the
Purchase Order.
Order Management Capabilities
• Monitor RFQs and Orders — Track status, order amounts, and expected delivery dates at a
glance.
• Auto-complete — When generating a draft invoice, relevant fields are filled automatically.
• Manage Incoming Products — Track stock and assign quantities and locations for each
incoming batch.
• Control Future Orders — Keep track of orders scheduled for a future date.
• Handle Internal Moves — Organise movement of items between two locations you own.
Product Management Capabilities
• Create Products — Define sale price, type, barcode, and reference for easy identification.
• Add Product Variants — Variations like colour, memory capacity etc. for a cleaner product
catalogue.
• Units of Measure — Purchase in any unit; Odoo handles the conversion automatically.
• Check Stock & Availability — Real-time tracking of stock, incoming orders, and availability.
• Specify Storage Location — Define exact position of a product within your warehouse.
• Include Accounting Rules — Set accounting categories, customer/supplier accounts, and
taxes.
Multi-Company & Analytics
• One Odoo environment for multiple companies — manage all entities from a single interface.
• Automatic inter-company reconciliation — transactions are mirrored across sales and purchase

modules.
• Dashboards — Use predefined views or build custom ones with the advanced reporting
engine.
• Inventory Forecasts — Forecast availability based on sales, purchase, and manufacturing
orders.
Training Note for Students
Every feature listed above will be demonstrated hands-on in Modules 14.1 through 14.8.
Keep this page as a reference — when you encounter a feature in the workflow sections,
you will already know where it fits in the bigger picture of the Purchase App.
P A R T 1 — C O R E C O N C E P T S
Purchase & Procurement
ক্রয় ও প্র(cid:5)কি(cid:7)উরমে(cid:11)ন্ট
1. Learning Outcomes
কি(cid:13)খনফল
By the end of this session, you will be able to:
• Understand Procurement: Know the difference between just "buying" and "procuring."
(প্রকি(cid:5)(cid:7)উরমে(cid:11)ন্ট বো(cid:14)(cid:15)ঝা(cid:15))
• Differentiate Concepts: How Procurement differs from Purchasing and Supply Chain.
(ধা(cid:15)রণা(cid:15)গু(cid:20)কি(cid:21)র প্র(cid:15)র্থ(cid:7)(cid:23) (cid:24))
• Know the Types: Identify Direct, Indirect, and Service Procurement. (প্র(cid:7)(cid:5) (cid:15)রমে(cid:25)দ জা(cid:15)না(cid:15))
• The Process: Visualize the flow from identifying a need to paying the vendor. (প্রকি(cid:5)ক্রয়(cid:15))
2. What is Procurement?
প্র(cid:5)কি(cid:7)উরমে(cid:11)ন্ট (cid:7)(cid:18)?
Definition
Procurement is the strategic process of sourcing and obtaining goods or services for a business.
It starts before you buy (identifying the need) and ends after you buy (payment and relationship
building).
(cid:14)(cid:15)(cid:29)(cid:21)(cid:15): প্র(cid:5)কি(cid:7)উরমে(cid:11)ন্ট হমে(cid:21)(cid:15) (cid:14)(cid:24)(cid:14)সা(cid:15)র জানা(cid:24) প্রণা(cid:24) (cid:14)(cid:15) বোসা(cid:14)(cid:15) সা(cid:29)গু(cid:5)মেহর এ(cid:7)কি! বো(cid:7)"শ(cid:21)গুত প্র(cid:5)কিক্রয়(cid:15)। একি! ক্রমেয়র আমেগু শ(cid:20)র' হয় এ(cid:14)(cid:29) বোপ্রমে(cid:11)ন্ট ও সাম্প্র(cid:7)(cid:23)

তৈতকিরর (cid:11)(cid:15)ধা(cid:24)মে(cid:11) বোশষ হয়।
Odoo Trainer Example — Dhaka Furniture Factory
Simply going to a shop to buy wood  =  Purchasing.
Procurement = deciding which wood is best, finding the best timber supplier in Chittagong,
negotiating a yearly contract for better prices, and ensuring on-time delivery every month.
3. Types of Procurement
প্র(cid:5)কি(cid:7)উরমে(cid:11)মেন্টর প্র(cid:5)(cid:7)(cid:19)রমে(cid:20)দ
There are three main types. The table below illustrates each using the Dhaka Furniture
example.
| Type | Definition |     | Dhaka Furniture Example |
| ---- | ---------- | --- | ----------------------- |
1. Direct  Acquiring raw materials essential for  Wood, Fabric, Foam, Glue
| Procurement | manufacturing. |     | Without these you cannot  |
| ----------- | -------------- | --- | ------------------------- |
(উৎপ্র(cid:15)দমেনার জানা(cid:24) (cid:11),(cid:21) সা(cid:29)গু(cid:5)হ) make a sofa.
2. Indirect  Buying items for internal use that  Office Laptops, AC, Pens,
Procurement support operations but aren't part of the  Coffee
(অন্তর/ণা (cid:14)(cid:24)(cid:14)হ(cid:15)মেরর জানা(cid:24)) final product. These keep the office running.
3. Service  Hiring people or companies for specific  Security Guards, Cleaning
| Procurement | tasks. |     | Service, Odoo Consultants. |
| ----------- | ------ | --- | -------------------------- |
(বোসা(cid:14)(cid:15) সা(cid:29)গু(cid:5)হ)
4. Procurement vs. Purchasing vs. Supply Chain
Think of it as zooming in and out — each concept operates at a different level of scope:
| Concept           | Focus             | Steps                 | Timeframe |
| ----------------- | ----------------- | --------------------- | --------- |
| Purchasing        | Short-term        | Receive Req → Create  | Immediate |
| (The Transaction) | Placing orders &  | PO → Pay Supplier     |           |
paying
| Procurement    | Mid-term         | Identify → Research →   | Weeks / Months |
| -------------- | ---------------- | ----------------------- | -------------- |
| (The Strategy) | Value, quality,  | Negotiate → Purchase →  |                |
|                | negotiation      | Evaluate                |                |

Concept Focus Steps Timeframe
Supply Chain Long-term Procurement → Months / Years
(The Ecosystem) Raw material to Manufacturing →
customer Warehousing → Delivery
Analogy
Purchasing: Using your credit card at the checkout counter.
Procurement: Comparing prices online, reading reviews, choosing the best store before going.
Supply Chain: Growing the wheat, baking the bread, buying it, and eating the sandwich.
5. The Procurement Process Flow
In Odoo, we follow a logical, step-by-step flow. Here is how the manual process maps to Odoo:
1. Identification — Need arises (e.g., low stock of Wood) | প্রমে(cid:5) য়(cid:15)জানা কি0কি1ত(cid:7)রণা
2. RFQ — Request for Quotation: asking suppliers for prices | দরপ্রমে2র জানা(cid:24) অনা(cid:20)মের(cid:15)ধা
3. Vendor Selection — Comparing prices and quality | বো(cid:25)ন্ডর কিনা(cid:14)(cid:23)(cid:15)0না
4. Purchase Order (PO) — Officially confirming the order | ক্রয় আমেদশ কিনাকি40ত(cid:7)রণা
5. Receipt — Receiving goods in the warehouse | প্রণা(cid:24) গু(cid:5)হণা
6. Bill & Payment — 3-way matching (PO + Receipt + Bill) and paying | কি(cid:14)(cid:21) ও বোপ্রমে(cid:11)ন্ট
6. Key Features of the Purchase App
Three Pillars of the Purchase App
• Request for Quotations (RFQs) — Send to suppliers by email or print; auto-send based on
stock levels (Replenishment).
• Manage Orders — Track purchase status (Draft → Sent → Order) and manage expected
delivery dates.
• Manage Invoicing — Draft invoices based on orders; 3-Way Matching ensures you pay only for
what you received.
7. The 6-Step Practical Workflow
Scenario: Dhaka Furniture — Buying Wood from a Vendor
Follow these six steps in your Odoo dashboard to complete a full purchase cycle.

Phase A — The Order (অর্ডা(cid:23)(cid:15)র প্রকি(cid:5)ক্রয়(cid:15))
Create New RFQ
Step 1 Go to the Purchase App and click New.
Phase A This initiates a Draft request for quotation.
(cid:14)(cid:15)(cid:29)(cid:21)(cid:15): Purchase অ(cid:24)(cid:15)মেপ্র যা(cid:15)না এ(cid:14)(cid:29) New (cid:14)(cid:15)টমেনা কি(cid:7)8(cid:7) (cid:7)র'না।
Fill In Information
Step 2 Select your Vendor (e.g., Wood Corner), add the Product and set the Quantity.
Phase A Critical: Note the "Order Deadline" and "Expected Arrival" dates.
(cid:14)(cid:15)(cid:29)(cid:21)(cid:15): বো(cid:25)ন্ডর কিসামে(cid:21)ক্ট (cid:7)র'না, প্রণা(cid:24) বোযা(cid:15)গু (cid:7)র'না এ(cid:14)(cid:29) প্রকির(cid:11)(cid:15)ণা কিদনা।
Send & Confirm
Click "Send by Email" — status changes to RFQ Sent.
Step 3
Once the vendor replies with final price, update the Unit Price in Odoo.
Phase A
Click "Confirm Order" — status changes to Purchase Order.
(cid:14)(cid:15)(cid:29)(cid:21)(cid:15): "Send by Email"-এ কি(cid:7)8(cid:7) (cid:7)র'না, দ(cid:15)(cid:11) আপ্রমের্ডাট (cid:7)র'না, ত(cid:15)রপ্রর "Confirm Order" (cid:7)র'না।
Phase B — Receiving (প্রণা(cid:24) গু(cid:5)হণা)
Receive Products
Step 4 A Receipt smart button (Truck icon) appears at the top right of the order.
Phase B Click "Receive Products" or the Truck icon.
(cid:14)(cid:15)(cid:29)(cid:21)(cid:15): অর্ডা(cid:23)(cid:15)মেরর উপ্রমের ট(cid:5)(cid:15)(cid:7) আই(cid:7)না আসামে(cid:14) — বোসাখা(cid:15)মেনা (cid:14)(cid:15) "Receive Products"-এ কি(cid:7)8(cid:7) (cid:7)র'না।
Validate Inventory
Step 5 Check the quantity — did you order 10 and receive 10?
Phase B Click "Validate". The goods are now officially in your warehouse stock.
(cid:14)(cid:15)(cid:29)(cid:21)(cid:15): প্রকির(cid:11)(cid:15)ণা যা(cid:15)0(cid:15)ই (cid:7)র'না। সা(cid:14) কি<(cid:7) র্থ(cid:15)(cid:7)মে(cid:21) "Validate"-এ কি(cid:7)8(cid:7) (cid:7)র'না।
Phase C — Payment (বোপ্রমে(cid:11)ন্ট)
Step 6 Vendor Bill
Phase C
Go back to the Purchase Order. Click "Create Bill".
Odoo creates a draft bill — verify it and pass to the Accounting team for
payment.

(cid:14)(cid:15)(cid:29)(cid:21)(cid:15): প্র(cid:15)রমে0জা অর্ডা(cid:23)(cid:15)মের কি=মের "Create Bill"-এ কি(cid:7)8(cid:7) (cid:7)র'না। র্ডা(cid:5)(cid:15)=ট কি(cid:14)(cid:21) তৈতকির হমে(cid:14)।
8. Important Configurations
As a manager, configure these rules to maintain control and accuracy:
| Setting | Purpose | Example |
| ------- | ------- | ------- |
Purchase Order Approval Require manager sign-off  Orders over 50,000 BDT need
|     | above a threshold | approval |
| --- | ----------------- | -------- |
Bill Control Decide basis for payment Pay by Ordered Qty or Received
Qty

P A R T 2 — O D O O P U R C H A S E : D E T A I L E D M O D U L E G U I D E
14.1 – 14.8: Odoo Purchase In Depth
(cid:11)কি(cid:22)উল কি(cid:23)স্তা(cid:19)কিরত গা(cid:19)ই(cid:22)
14.1 Purchase Basics & Your First RFQ
1. Introduction to the Purchase App
Purchase App Dashboard — Overview
The dashboard provides an at-a-glance view of your purchase activity:
• Total RFQs (Request for Quotations) and Purchase Orders (POs)
• RFQ Status: To Send (not yet sent) | Waiting (sent, awaiting reply) | Late (past deadline)
• Summary statistics: Average order value, Average purchase lead time,
Total purchases in the last 7 days, Number of RFQs sent in the last 7 days.
2. Creating a New RFQ
Click New at the top left corner. The RFQ Form appears with key fields:
• Vendor: Select a vendor from the list (e.g., Hasan Surgical).
• Vendor Reference: Input the reference number from the vendor's sales/delivery order.
• Order Deadline: Set a deadline for the vendor to confirm the order (e.g., one week from
today).
• Expected Arrival: Automatically calculated based on the vendor's lead time.
3. Adding Products to the RFQ
7. Click on the "Products" tab → then "Add a Product".
8. Choose a product from the list or create a new one.
9. Adjust quantity and unit price based on vendor pricing (e.g., Gloves Box-L: 420 BDT/unit).
10. Check vendor pricing: Click the product name → open the Purchase tab to compare
vendor prices.
11. Use breadcrumbs to return to the RFQ.
4. Creating a New Product (if needed)

If ordering a new product (e.g., a Teakwood Lamp):
– Click "Add a Product" → Type a new product name → Select "Create and Edit".
– In the pop-up: Set Product Name, define the Cost Price, configure other details, then Save.
5. Adding Notes and Special Codes
If you receive a special code or detail from the vendor, add it as a note:
– Click "Add a Note" → Type the code or detail directly on the RFQ line.
6. Sending the RFQ to the Vendor
There are two ways to send the RFQ:
• Send by Email: Click "Send by Email". Odoo generates an email with a PDF attachment
of the RFQ. Click "Send".
• Print RFQ: Click "Print RFQ" to download and print it. Hand it to the vendor manually.
7. Confirming the RFQ to a Purchase Order
Once the vendor approves the RFQ:
– Click "Confirm Order".
– The RFQ status changes to Purchase Order (PO).
– The order deadline is updated to the confirmation date.
8. Receiving the Ordered Products
12. Click "Receive Products" — the receipt form opens.
13. Verify the quantities received against what was ordered.
14. Click "Validate". Products are now added to inventory.
Final Thoughts — 14.1 Complete
This process ensures the purchase workflow in Odoo is fully tracked, with clear visibility of:
• RFQs and their statuses • Vendor prices and lead times • Received products and inventory
updates

14.2 Purchase Lead Times & Scheduling
1. What are Purchase Lead Times?
Definition
Purchase Lead Times automate the timing of your RFQs. They calculate two critical dates:
• When to confirm the RFQ so the vendor has enough time to process it.
• When stock should arrive to prevent running out while avoiding excess inventory costs.
(cid:14)(cid:15)(cid:29)(cid:21)(cid:15): প্র(cid:15)রমে0জা কি(cid:21)র্ডা ট(cid:15)ই(cid:11) আপ্রনা(cid:15)র RFQ-এর সা(cid:11)য় কিনাধা(cid:23)(cid:15)রণামে(cid:7) স্বয়? (cid:29)কিক্রয় (cid:7)মের। একি! দকি(cid:20)! অত(cid:24)ন্ত গু(cid:20)র'ত্বপ্র? ,ণা (cid:23)ত(cid:15)কিরখা গুণানা(cid:15) (cid:7)মের।
2. The Three Types of Lead Times
These three lead times work together to create your Planning Window:
Lead Time Type Definition Where to Configure
Vendor Lead Time Days for vendor to deliver after PO Product → Purchase Tab →
is confirmed (transit time). Vendor Pricelist
Purchase Security Company-wide buffer for Purchase/Inventory →
Lead Time unforeseen delays (e.g., shipping Configuration → Settings →
issues). Advanced Scheduling
Days to Purchase Days the vendor needs to review Purchase/Inventory →
your RFQ before confirming. Configuration → Settings →
Advanced Scheduling
Example Calculation
Vendor Lead Time: 7 days (transit time)
Purchase Security Lead Time: +2 days (buffer for delays)
Days to Purchase: +1 day (vendor review time)
─────────────────────────────────────────────────────
Total Planning Window: 10 days
Odoo will prompt you to order 10 days before you run out of stock.
(cid:14)(cid:15)(cid:29)(cid:21)(cid:15) উদ(cid:15)হরণা: ৩০ জা(cid:15)নায়(cid:20) (cid:15)কির প্রণা(cid:24) প্র(cid:5)মেয়(cid:15)জানা হমে(cid:21) → ৩০ - ৩ (কিনার(cid:15)প্রত্তা(cid:15)) = ২৭ (আগু(cid:11)মেনার (cid:21)ক্ষ্য(cid:24))
২৭ - ১০ (কিশকিপ্র(cid:29)) = ১৭ → ১৭ - ২ (প্র(cid:5)মেসাকিসা(cid:29)) = ১৫ জা(cid:15)নায়(cid:20) (cid:15)কির — এই কিদনা RFQ তৈতকির (cid:7)রমেত হমে(cid:14)।

3. Setting Vendor Lead Time
15. Go to Inventory App → Products.
16. Select a product (e.g., Ergonomic Chair).
17. Open the Purchase Tab.
18. Under Vendor Pricelist section, find the Delivery Lead Time column.
19. Set the number of days (e.g., 7) for that specific vendor.
4. Setting Security & Days to Purchase (Global Settings)
20. Go to Inventory (or Purchase) → Configuration → Settings.
21. Scroll to the Advanced Scheduling section.
22. Security Lead Time for Purchase: Check the box and enter buffer days (e.g., 2.00 days).
23. Days to Purchase: Enter the number of days for vendor confirmation (e.g., 1.00 day).
24. Click Save.
5. How Odoo Calculates Dates
When an RFQ is created (automatically via replenishment or manually):
• Order Deadline: Created Date + Days to Purchase (e.g., Today + 1 Day)
• Expected Arrival: Order Deadline + Vendor Lead Time (e.g., Deadline + 7 Days)
Note: The Security Lead Time is used internally for the replenishment trigger to ensure the RFQ
is generated early enough.
6. Confirming & Receiving with Lead Times
• Confirm Order: Expected Arrival date is locked once confirmed.
• Early Confirmation: Even if you confirm early, Odoo retains the original arrival schedule.
• Receipts: The receipt document shows a Scheduled Date matching your calculations.
• Validation: The Effective Date records when goods actually arrived — allowing planned
vs. actual comparison.

14.2 Vendor Pricelists
1. Introduction to Vendor Pricelists
What are Vendor Pricelists?
Vendor Pricelists store your suppliers' prices, deals, and lead times.
When you create an RFQ, Odoo automatically fills in the correct price based on the selected
vendor and quantity.
(cid:14)(cid:15)(cid:29)(cid:21)(cid:15): বো(cid:25)ন্ডর প্র(cid:5)(cid:15)ইসাকি(cid:21)স্ট সার(cid:14)র(cid:15)হ(cid:7)(cid:15)র/মেদর প্রমেণা(cid:24)র দ(cid:15)(cid:11), কি(cid:14)মেশষ অ=(cid:15)র এ(cid:14)(cid:29) কি(cid:21)র্ডা ট(cid:15)ই(cid:11) সা(cid:29)রক্ষ্যণা (cid:7)মের।
RFQ তৈতকির (cid:7)রমে(cid:21) Odoo স্বয়? (cid:29)কিক্রয়(cid:25)(cid:15)মে(cid:14) সাকি<(cid:7) দ(cid:15)(cid:11) (cid:14)কিসামেয় বোদয় — (cid:14)(cid:15)র(cid:14)(cid:15)র (cid:11)(cid:24)(cid:15)নায়(cid:20) (cid:15)কি(cid:21) ট(cid:15)ইপ্র (cid:7)রমেত হয় না(cid:15)।
Example: Buying Office Chairs
Vendor A: $50 per chair (any quantity).
Vendor B: $45 per chair — minimum order of 10 chairs required.
→ If you order 1 chair from Vendor A, Odoo auto-sets $50.
→ If you order 10+ chairs from Vendor B, Odoo auto-sets $45 (volume discount trigger).
2. Configuring Vendor Prices on the Product Form
25. Go to Purchase App → Products.
26. Select a product (e.g., Cabinet with Doors) → open the Purchase Tab.
27. Add/Edit vendor: update Price, Delivery Lead Time.
28. Order Matters: The vendor at the TOP of the list is the default for automatic reordering.
Drag and drop to reorder priority.
3. Setting Up Volume Discounts & Price Breaks
Configure special pricing for bulk orders directly in the vendor line:
• Net Price Method: Type the discounted net price directly in the Price field (e.g., $90 for
10+ units).
• Percentage Discount Method: Enable the Discount column in settings, then enter the
percentage (e.g., 10%).
4. Bulk Importing Vendor Pricelists

29. Go to Configuration → Vendor Pricelists.
30. Export Template: Select records → Actions → Export to get an Excel/CSV template.
31. Fill the spreadsheet with vendor names, product variants, prices, and lead times.
32. Import: Cog Icon → Import Records → Upload File → Validate and Import.
5. Seeing It in Action on an RFQ
• Auto-Fill: Create a New RFQ and select the vendor — Odoo automatically sets the Unit
Price.
• Volume Discount: Change the Quantity to the threshold (e.g., 10 units) — Odoo auto-
updates the price or discount.
Pro Tip: Order Priority in Vendor Pricelists
If you use the "Buy" route or Reordering Rules, Odoo always generates the draft PO for the
vendor at the
very TOP of the Purchase Tab. Drag and drop the vendor lines to change priority.

14.3 Approvals & Warnings
1. Enabling Purchase Order Approvals
33. Go to: Purchase App → Configuration → Settings.
34. Orders Section: Check the box for "Purchase Order Approval".
35. Set Minimum Amount: Define the monetary threshold (e.g., $500 or 50,000 BDT).
36. Click Save. Any order above this amount will require Administrator approval.
2. Configuring User Access Rights
Ensure the approval flow works by setting correct access levels:
37. Go to: Settings → Manage Users → Select a User (e.g., the Intern).
38. Find the Purchase field in the Inventory Section.
39. Change role from "Administrator" to "User".
40. Result: Users can create RFQs but cannot confirm orders over the limit without Admin
approval.
3. Setting Up Vendor Warnings
41. Enable Feature: Purchase → Configuration → Settings → check "Warnings".
42. Configure Vendor: Orders → Vendors → Select a Vendor → Internal Notes tab.
43. Warning Section: Select "Warning" and type message (e.g., "Vendor is unresponsive, do
not use if in a rush").
44. Result: A pop-up message appears when this vendor is selected on any RFQ.
4. Setting Up Blocking Messages for Products
45. Go to Products → Select a Product (e.g., Cabinet with Doors).
46. Open the Purchase tab → Warning Section → Select "Blocking Message".
47. Type Message (e.g., "Not in stock until further notice").
48. Result: Odoo blocks the action and shows the error message if a user tries to add this
product.
5. The Approval Workflow in Action

• User's View: When a User creates an RFQ above the limit and clicks "Confirm Order",
status changes to "To Approve" instead of "Purchase Order".
• Manager's View: Filter orders by "To Approve" → open the order → click "Approve Order"
→ the RFQ converts to a confirmed Purchase Order.

14.4 Call for Tenders
1. What is a Call for Tender?
Definition
A Call for Tender is a procurement method used to solicit competitive bids from multiple
suppliers for the same order.
Goal: Get the best price, delivery time, or payment terms by comparing offers side-by-side.
Workflow: Create one tender document → invite multiple vendors to quote → select the best
offer (or split the order).
2. Configuration — Enable Purchase Agreements
49. Go to Purchase App → Configuration → Settings.
50. Under Orders section, check the box for "Purchase Agreements".
51. Click Save.
3. Creating a New Call for Tender
52. Navigate to Orders → Purchase Agreements → click New.
53. Agreement Type: Select "Call for Tenders".
54. Set Purchase Representative, Agreement Deadline.
55. Add Products: add items needed, set quantity (e.g., 50 Desks), leave Unit Price as 0.00
— vendors will provide pricing.
56. Click Confirm. The tender is now active.
Note: Select "Select only one RFQ (exclusive)" in the agreement type settings if you want Odoo
to automatically cancel losing bids when you pick a winner.
4. Inviting Vendors — Creating RFQs
57. On the Tender form, click "New Quotation".
58. Select Vendor A — Odoo auto-fills the products from the tender. Click Send by Email.
59. Return to the Tender → click New Quotation again → Select Vendor B → Send Email.
60. Repeat for as many vendors as needed. All RFQs are now linked to the main Call for
Tender.

5. Selecting the Best Offer
61. Open each RFQ → update the Unit Price with the vendor's quoted price.
62. Return to the main Call for Tender → click the RFQs/Orders smart button.
63. Click "Compare Product Lines" to see all bids side-by-side (green highlights = best
price/delivery date).
64. Confirm the Winner: Click Confirm Order on the best RFQ.
65. Handle Losers: If "Exclusive" mode is on, Odoo auto-cancels other RFQs. Otherwise,
cancel manually.

14.5 Blanket Orders
1. Why Use a Blanket Order?
What is a Blanket Order?
A Blanket Order is a long-term purchase agreement with a vendor. It allows you to:
• Secure Bulk Discounts: Commit to buying a large quantity (e.g., a year's supply) to get a better
price.
• Split Deliveries: Schedule smaller shipments over time (e.g., monthly or quarterly) instead of
one large receipt.
• Simplify Reordering: The agreement pre-fills pricing and terms for all future orders against the
contract.
2. Creating a Blanket Order
66. Navigate to Orders → Purchase Agreements → click New.
67. Agreement Type: Select "Blanket Order" (crucial step!).
68. Vendor: Choose your supplier (e.g., Fantastic Plastic).
69. Agreement Validity: Set start and end dates (e.g., Jan 1st to Dec 31st).
70. Add Products: Enter Total Quantity for the entire agreement (e.g., 30,000 units) and
Negotiated Unit Price (e.g., $0.25).
71. Click Confirm. The agreement is now active.
3. Scheduling Deliveries — Creating RFQs Against the Blanket Order
72. Click "New Quotation" at the top of the Blanket Order.
73. Set Order Deadline and Expected Arrival for this specific shipment.
74. Update Quantity for this shipment (e.g., 10,000 of 30,000 total).
75. Click Confirm Order.
76. Repeat this process for future shipments (e.g., July and December).
4. Tracking Progress & Billing
• RFQs/Orders Smart Button: Shows all scheduled shipments linked to the agreement.
• Ordered Column: Updates the running total (e.g., 10,000/30,000) so you know how much
remains on the contract.
• Billing: Bill each specific Purchase Order individually as goods are received — pay only
for what has been delivered.

14.5 Bill Control & 3-Way Matching
1. What is Bill Control?
Bill Control defines when you are allowed to create a vendor bill:
Policy When Bill is Created Best For
Ordered Quantities As soon as PO is confirmed Services or pre-payment scenarios.
(before receipt).
Received Quantities Only after goods are physically Physical goods — prevents
(Recommended) received in warehouse. overpayment.
2. Configuring the Default Policy
77. Go to Purchase App → Configuration → Settings.
78. Scroll to the Invoicing section.
79. Bill Control: Select either "Ordered quantities" or "Received quantities" (recommended
for physical goods).
80. 3-Way Matching: Check this box to enable advanced verification.
81. Click Save.
3. Setting a Product-Specific Policy
You can override the company default for specific items (e.g., Services = Ordered; Goods =
Received):
82. Go to Products → Select a product.
83. Open the Purchase Tab → under Vendor Bills, change the Control Policy.
84. Click Save.
4. Workflow A: Received Quantities (The Safe Way)
• Observation: PO status shows "Nothing to Bill". Creating a bill before receipt is blocked.
• Action: Click "Receive Products" and validate the transfer. Return to PO — status
changes to "Waiting Bills".
• Create Bill: Click "Create Bill". Odoo populates the bill with the exact quantity received.

5. Workflow B: Ordered Quantities (Pre-payment)
• Observation: Even though Received = 0, the "Create Bill" button is immediately available.
• Action: Click "Create Bill" to generate the invoice immediately → Confirm the Bill →
Receive products later when they arrive.
6. Using 3-Way Matching
3-Way Matching adds a "Should be Paid" field to the Vendor Bill. Odoo compares three
documents:
Purchase Order  ↔  Warehouse Receipt  ↔  Vendor Bill
| Status | Meaning                          | Action       |
| ------ | -------------------------------- | ------------ |
| Yes    | Goods received and bill matches  | Safe to pay. |
PO price.
No Goods not yet received OR  Hold payment — investigate before
|     | discrepancy found. | paying. |
| --- | ------------------ | ------- |
Exception Bill price or quantity differs from  Escalate to accounting team for
|     | PO/Receipt. | review. |
| --- | ----------- | ------- |
Pro Tip: Why Use 3-Way Matching?
Even with "Received Quantities" policy, mistakes happen.
Before registering payment, your Accounting team should check the "Should be Paid" field.
If it says "No" or "Exception", they know to investigate why the bill doesn't match the warehouse
receipt.

14.6 Alternative RFQs
1. What are Alternative RFQs?
Definition
Alternative RFQs allow you to send requests to multiple vendors for similar goods or services
simultaneously.
Goal: Create a competitive environment to minimize costs and increase profitability.
Function: Compare bids side-by-side and select the best offer based on price or delivery time.
Use Case: Public sector organizations legally required to tender, or private companies seeking
the best deal.
2. Configuration
85. Go to Purchase App → Configuration → Settings.
86. Under Orders section, check the boxes for Purchase Agreements AND Purchase
Alternatives.
87. Click Save.
3. Creating the First RFQ
88. Navigate to Orders → Request for Quotation → New.
89. Select your first vendor (e.g., Wood Corner).
90. Add products (e.g., Acoustic Bloc Screens, Office Chairs).
91. Tip: Enable the "Expected Arrival" column via the slider icon to see delivery dates.
92. Click Send by Email to invite the vendor.
4. Creating Alternatives
Method A — Direct Way
93. On the original RFQ, click the Alternatives tab.
94. Click "Create Alternative" → select second vendor (e.g., Azure Interior).
95. Copy Products: keep checked to duplicate the request, or uncheck to customize per
vendor.
96. Click Create Alternative → send to the second vendor.

Method B — Link Existing RFQs
97. Open a separately created RFQ → go to the Alternatives tab.
98. Click "Link to Existing RFQ" → select the related RFQs.
99. Click Select. All three are now grouped together.
5. Comparing & Selecting the Best Offer
100.Go to the Alternatives tab on any linked RFQ → click "Compare Product Lines".
101.Odoo displays all vendors side-by-side with green highlights on best price and fastest
delivery date.
102.Click "Choose" for the vendor you want to award. You can split the order (e.g., Screens
from Vendor A, Chairs from Vendor B).
6. Confirming & Cleaning Up
103.Click Confirm Order on the winning RFQ.
104.Pop-up: "What about the alternative requests?"
– Cancel Alternatives: Auto-reject the losing bids (recommended for exclusive tenders).
– Keep Alternatives: Keep open if you might still buy from others.
105.The winning RFQ becomes a Purchase Order; others are set to Cancelled.

14.7 Purchase Templates
1. What is a Purchase Template?
Definition
A Purchase Template is a reusable blueprint for Request for Quotations (RFQs). Useful for:
• Recurring Orders: Quickly ordering a standard list of items (e.g., daily fresh groceries, office
supplies).
• Efficiency: Copies over the vendor, products, and quantities — you tweak before sending.
• Flexibility: Unlike Blanket Orders (which track a total agreed quantity over time),
Purchase Templates are just a shortcut for creating new standalone orders.
Purchase Template vs. Blanket Order
Blanket Order: One huge contract (e.g., 1,200 boxes of cereal) split into multiple deliveries.
Default quantity on new RFQs = 0 (specify what you need today).
Purchase Template: Frequent, independent orders (e.g., weekly restocking).
Default quantity copies the exact template amount (e.g., 25 units) to save entry
time.
2. Creating a Purchase Template
106.Navigate to Orders → Purchase Agreements → click New.
107.Vendor: Select a supplier or leave blank for use with various vendors.
108.Agreement Type: Select "Purchase Template" (crucial step!).
109.Add Products: standard items (e.g., Carrots 25 units, Milk 1 unit).
110.Click Confirm.
3. Using the Template to Create an Order
111.Open the active Purchase Template → click "New Quotation".
112.Odoo creates a new RFQ pre-filled with vendor, products, and quantities.
113.Customize: change quantities, remove or add items as needed.
114.Proceed with the standard flow: Send by Email → Confirm Order.
4. Tracking History
• RFQs/Orders Smart Button: Shows a history of every order created from this template.

• Analysis: View total value of all orders generated and track expected arrival dates.

14.8 EDI — Purchase to Sales Order
1. What is EDI in Odoo?
EDI: Electronic Data Interchange
EDI streamlines the process of sending orders between two companies using Odoo.
Workflow: Buyer exports their Purchase Order (PO) as a structured XML file.
Seller imports this file directly into their Odoo Sales App.
Benefit: Eliminates manual data entry for the seller — 100% accuracy in products, quantities,
and prices.
2. The Buyer's Perspective — Creating the PO
115.Go to the Purchase App → click New.
116.Select the vendor (e.g., Joel Willis). Add products and quantities.
117.Click "Confirm Order". Status changes from RFQ to Purchase Order.
3. The Vendor's Perspective — Getting the Data
118.Vendor logs into the Buyer's Odoo Portal and clicks "Our Orders".
119.Opens the specific Purchase Order (e.g., P00012).
120.Clicks "Connect with your software" → a pop-up appears with a URL.
121.Copies the URL and pastes it into a new browser tab — automatically downloads the
XML file.
Note: The XML format is preferred over PDF for structured data interchange.
4. The Seller's Perspective — Importing as Sales Order
122.Vendor logs into their own Odoo database → goes to the Sales App.
123.Clicks the "Upload" button (next to New in list view).
124.Selects the XML file downloaded in the previous step.
125.Result: A new Sales Order is instantly created with all data auto-mapped:
– Customer name, Products, Quantities, and Prices — all correctly filled.
– The original XML file is attached to the chatter for full traceability.
Module Complete — EDI Summary
EDI in Odoo eliminates double data entry between buyer and seller systems.

The XML export/import ensures 100% accuracy and full traceability.
This is especially valuable for organizations with high-volume, recurring inter-company orders.
Odoo Purchase & Procurement Training • Chapter 2 + Modules 14.1–14.8
