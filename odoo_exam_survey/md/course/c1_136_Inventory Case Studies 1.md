| D   | Dot BD Solutions Ltd. |     |     |     |
| --- | --------------------- | --- | --- | --- |
Odoo Ready Partner · Bangladesh
| O D O | O   U N I V | E R S I T Y |   C O U | R S E |
| ----- | ----------- | ----------- | ------- | ----- |
Inventory Management
Business Case Studies
Class 1 + Class 2 Video Practice Questions
| ইন  ভেন্ট                    | রি ম্যা  নজ  মন্ট -  | ভে  ডিও          | ভে  ত্তিক  | কস স্টা  ডি প্রশ্নপত্র   |
| ---------------------------- | -------------------- | ---------------- | ---------- | ------------------------ |
| Scenario > Tasks > Questions |                      | Bangla + English |            | Timestamp Hints Included |
TOTAL CASES SECTION
2 Applied Inventory Cases Inventory Management
VIDEO COVERAGE DIFFICULTY
Class 1: Warehouse & Receiving Beginner to Intermediate
Class 2: Delivery & Transfers
Student Workbook · Questions Only Version 2026.1
DOT BD Solutions Limited | Odoo University Course | Page 1

Instructions for Students
Read each scenario carefully. Complete the tasks in your Odoo practice database. Use the
Hint / Topic Reference box to find the related video timestamp and handbook topic. Answer
the questions after finishing the Odoo work.
প্র  তিটি ব্যবসা  য়িক প  রি  স্থি  তি ম  না  যাগ  দি  য়ি পড়ুন। Odoo practice database-এ ধা  প ধা  প কাজগু  লা করুন।
Hint box  থে  ক  ভে  ডিওরি timestamp  দি  খে সাহায্য  নন।
Table of Contents
Video
Case Title Level
Topic
Case Smart Gadget Stock Inbound - RFQ, Receipt, Warehouse & Class 1 Beginner /
1 Replenishment Intermediate
Case Electronics Delivery Operation - Delivery Order, Internal Class 2 Intermediate
2 Transfer, Category & Forecast
DOT BD Solutions Limited | Odoo University Course | Page 2

CASE 1 Beginner / Intermediate
Smart Gadget Stock Inbound - RFQ, Receipt, Warehouse &
Replenishment
স্মা  র্ট গ্যা  জ  স্টক ইনবাউন্ড - RFQ, পণ্য গ্রহণ, ওয়ি্যারিহাউস ও  রি-  প্লে  নশ  মন্ট
Hint / Topic Reference
Class 1 video: 00:30-25:30 Warehouse flow diagram; 31:00-34:30 Purchase/RFQ and product
example; 44:30-47:00 Warehouse configuration; 50:30-52:00 Inventory Overview and Reordering
Rules; 60:30-64:00 Custom filters.
Related guide topics: Receive and Store Stock, Replenishment, Warehouse Transfers.
Business Scenario
Company: GadgetPoint BD Ltd. - an electronics wholesaler in Motijheel, Dhaka.
Situation: GadgetPoint sells smart watches and accessories to retail stores. The stock of Casio
Wrist Watch is very low. The Sales team expects high demand before Eid, so the Inventory
Manager wants to purchase 100 units from vendor TimeTech Suppliers. The company uses a basic
inbound flow: Vendor -> Receive -> QC -> Shelf/Stock. They also want a reordering rule so the
product never falls below safe stock again.
বাংলা প  রি  স্থি  তি: GadgetPoint BD Ltd. ঈ  দিরি আ  গ Casio Wrist Watch-এরি চা  হদিা বাড়  ব ব  ল 100 ইউ  ন
কন  তি চায়ি। পণ্য আসারি পরি Receive, QC, তিারিপরি Stock/Shelf-এ রিাখো হ  ব। ভে  বষ্য  তি স্টক ক  ম  গ  ল  যন Odoo
reminder  দিয়ি, তিাই Reordering Rule  স  করি  তি হ  ব।
Your Tasks
1. Create or open product Casio Wrist Watch. Set Product Type = Storable Product.
2. Create a Vendor named TimeTech Suppliers.
3. Go to Purchase App and create a new RFQ for 100 units of Casio Wrist Watch at BDT 2,500 per
unit.
4. Confirm the RFQ as a Purchase Order.
5. Open the Receipt/Truck smart button and receive the goods.
6. Assume 95 units are okay and 5 units need QC review. Validate only 95 units and create a
backorder for 5 units.
7. Go to Inventory Overview and check the Receipts card/status.
8. Create a Reordering Rule: Minimum Quantity = 20, Maximum Quantity = 120, Route = Buy.
9. Use Inventory list/filter to find the product stock and verify On Hand / Forecasted Quantity.
DOT BD Solutions Limited | Odoo University Course | Page 3

Questions to Answer
1. What is the total RFQ value before tax?
2. Why should the product type be set to Storable Product?
3. What happens when you validate 95 units instead of 100?
4. What is the difference between On Hand Quantity and Forecasted Quantity?
5. Why does the company need a Reordering Rule for this product?
Student Mini Business Case
A retail customer wants 40 watches tomorrow, but only 30 units are available after QC. What should
the inventory team do in Odoo before promising delivery?
Lab Exercise
1. Create another product: Smart Watch Strap.
2. Purchase 200 units, receive 200 units, and verify stock.
3. Create a filter that shows only Electronics products with On Hand Quantity greater than 50.
DOT BD Solutions Limited | Odoo University Course | Page 4

CASE 2 Intermediate
Electronics Delivery Operation - Delivery Order, Internal
Transfer, Category & Forecast
ই  লকট্র  নক্স  ডি  লভো  রি অপা  রিশন -  ডি  লভো  রি অডির্টারি, ইন্টারিনাল ট্রান্সফারি, ক্যা  াগ  রি ও  ফারিকাস্ট
Hint / Topic Reference
Class 2 video: 02:00-04:00 Inventory dashboard and operations; 04:00-10:00 Delivery Order / WH/
OUT; 11:00-13:00 Air Bud 500 product line; 15:00-21:00 Detailed Operations and quantity;
26:00-30:00 Inventory configuration; 30:00-38:00 Internal Transfer; 40:00-44:00 Product Category;
48:00-50:00 stock quantity review.
Related guide topics: Outgoing Shipments, Internal Transfers, Product Categories, Routes,
Forecasted Stock.
Business Scenario
Company: TechZone Electronics Ltd. - a Dhaka based electronics distributor with a central
warehouse and one retail outlet.
Situation: TechZone receives a customer order for Air Bud 500 and Sony TV. The products are
available in the Central Warehouse, but some quantity must be moved to the Banani Outlet before
final delivery. The manager also wants all electronics products grouped under an Electronics
category, with correct inventory settings and forecast visibility.
বাংলা প  রি  স্থি  তি: TechZone-এরি Central Warehouse-এ Air Bud 500 এবং Sony TV আ  ছে। Banani Outlet
থে  ক কাস্টমারি  ডি  লভো  রি যা  ব, তিাই আ  গ Internal Transfer ক  রি  কছেু পণ্য outlet-এ পাঠা  তি হ  ব। একই সা  থে
Electronics category ও forecast check করি  তি হ  ব।
Your Tasks
1. Create product category Electronics.
2. Assign Air Bud 500 and Sony TV to the Electronics category.
3. Create a Delivery Order/WH-OUT for customer Rahim Electronics Retail: Air Bud 500 = 10 units,
Sony TV = 2 units.
4. Open Detailed Operations and check available/reserved/done quantities.
5. If Banani Outlet does not have enough stock, create an Internal Transfer from Central
Warehouse to Banani Outlet: Air Bud 500 = 10, Sony TV = 2.
6. Validate the Internal Transfer when products are moved.
7. Return to the Delivery Order, check availability, set Done quantities, and validate delivery.
8. Open Forecast/Stock view and verify how quantity changes after internal transfer and delivery.
DOT BD Solutions Limited | Odoo University Course | Page 5

9. Review Inventory Settings and identify which options are useful for this workflow: Packages,
Batch Transfer, Scrap, Routes.
Questions to Answer
1. Why is Internal Transfer needed before delivery in this scenario?
2. What does WH/OUT mean in Odoo Inventory?
3. What is the purpose of Detailed Operations?
4. After validating the delivery, what happens to the stock quantity?
5. Why should Air Bud 500 and Sony TV be placed under the Electronics category?
Student Mini Business Case
The customer changes the order at the last moment: Air Bud 500 quantity becomes 12, but the
outlet has only 10. What should the inventory officer do in Odoo?
Lab Exercise
1. Create one more outlet location: Uttara Outlet.
2. Transfer 5 Sony TVs from Central Warehouse to Uttara Outlet.
3. Create a delivery from Uttara Outlet and validate it.
4. Check the product forecast before and after validation.
DOT BD Solutions Limited | Odoo University Course | Page 6
