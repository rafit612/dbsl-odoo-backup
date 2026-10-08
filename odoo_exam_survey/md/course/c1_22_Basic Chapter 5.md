Chapter 5 - Inventory Management

Chapter 5: Inventory Management! This is often the "brain" of an
ERP system because it connects Buying (Procurement) and Selling (Sales).

Part 1: Warehouse Operations & Logistics (
লজি(cid:19)জি(cid:20)(cid:21)কস)

ওয়্যা(cid:3)(cid:4)রহা(cid:4)উস অপা(cid:4)রেরশন এবং(cid:16)

1. Learning Outcomes (জিশখনফল)

[Based on Slide Page 2]

By the end of this session, you will be able to:

• Comprehend Warehouse Networks: Understand how different
ওয়্যা(cid:3)(cid:4)রহা(cid:4)উস নে(cid:10)টওয়্যা(cid:4)র্ক(cid:13) নে(cid:14)(cid:4)ঝা(cid:4):

warehouses connect (Central vs. Local). *(
বি(cid:14)বি(cid:17)(cid:10)(cid:18) ওয়্যা(cid:3)(cid:4)রহা(cid:4)উস একের্ক অপকেরর স(cid:4)কে(cid:23) র্ক(cid:24) (cid:17)(cid:4)কে(cid:14) যু(cid:26)ক্ত তা(cid:4) জা(cid:4)(cid:10)(cid:4))*

• Master Inbound & Outbound: Know the steps for receiving goods

and shipping them out. *(
প(cid:4)ঠা(cid:4)কে(cid:10)(cid:4)র ধা(cid:4)পগুকে((cid:4) জা(cid:4)(cid:10)(cid:4))*

ই(cid:10)(cid:14)(cid:4)উন্ড এ(cid:14)  আউট(cid:14)(cid:4)উন্ড:

পণ্য(cid:3) গ্র$হাণ্য এ(cid:14)

• Analyze Picking Methods: Learn the difference between Batch,

Wave, and Cluster picking. *(
র্ক, (cid:4)স্ট(cid:4)র বিপবির্ক -

এর প(cid:4)(cid:23)(cid:13)র্ক(cid:3) নে(cid:14)(cid:4)ঝা(cid:4))*

বিপবির্ক  নে)(cid:23)ড বি(cid:14)কে+,ষণ্য: (cid:14)(cid:3)(cid:4)চ,

ওকেয়্যা(cid:17) এ(cid:14)

• Understand Strategies: Differentiate between Make-to-Stock

(Push) and Make-to-Order (Pull). *(
(cid:14)(cid:10)(cid:4)) অড(cid:13)(cid:4)কেরর পর তৈতাবির র্কর(cid:4) (Pull)

এর প(cid:4)(cid:23)(cid:13)র্ক(cid:3) জা(cid:4)(cid:10)(cid:4))*

নের্ক0+( নে(cid:14)(cid:4)ঝা(cid:4):

স্টর্ক তৈতাবির র্কর(cid:4) (Push)

2. What is a Supply Chain? (

স(cid:4)প্লা(cid:26)(cid:4)ই চে(cid:29)ইন ক(cid:30)?)

[Based on Slide Page 3 & 4]

Definition: A Supply Chain is the network connecting raw materials,
factories, warehouses, and finally, the customer. It flows like a river.

The Network Structure:

• Raw Material Warehouse: Where basic items (wood, steel) arrive.

• WIP (Work-in-Process) Warehouse: Where unfinished goods sit

during production.

• Finished Goods Warehouse: Where the final product is stored.

• Distribution Center: A hub that sends goods to local shops.

স(cid:4)প্লা(cid:26)(cid:4)ই চে(cid:29)ইন হারেল(cid:4) একজি(cid:31) চেন(cid:21)ওয়্যা(cid:4)ক  যা(cid:4) ক(cid:4)"(cid:29)(cid:4)মা(cid:4)ল চে$রেক শ%র& করের ফ(cid:3)(cid:4)ক্টজির

Bangla:
এবং(cid:16) ওয়্যা(cid:3)(cid:4)রহা(cid:4)উস হারেয়্যা ক(cid:4)(cid:20)(cid:21)মা(cid:4)রেরর ক(cid:4)রে( পাণ্য(cid:3) চেপা*"রে( চে+য়্যা। এজি(cid:31) একজি(cid:31) ন+(cid:30)র মারে-(cid:4) পা.বং(cid:4)জিহা-
হাযা/।

Odoo Trainer Example: Think of \"Pran Foods\".

• Farmers send mangoes to the Raw Material Warehouse.

• Factory turns them into Juice (WIP).

• Finished Goods Warehouse stores the juice bottles.

• Trucks take them to your local General Store.

3. Inbound Flows (

পাণ্য(cid:3) গ্র.হাণ্য পা.জি1য়্যা(cid:4))

[Based on Slide Page 11 - 15]

"Inbound" means goods coming INTO your warehouse. Odoo handles
this in 3 ways depending on your company size.

1. One-Step Inbound (Direct Receipt):

• Process: Vendor -\ Stock.

• Who uses it: Small shops (SMEs). You receive the goods and put

them directly on the shelf.

• Bangla:

চে2ন্ডর চে$রেক সর(cid:4)সজির (cid:20)(cid:21)রেক। চে((cid:4)(cid:21) চে+(cid:4)ক(cid:4)রেনর (cid:19)ন(cid:3) এজি(cid:31) পা.রেযা(cid:4)(cid:19)(cid:3)।

2. Two-Step Inbound (Input + Stock):

• Process: Vendor -\ Input Zone -\ Stock.

• Who uses it: Medium companies. Trucks unload fast at the \"Input

Zone,\" and later, staff moves items to the correct shelf.

• Bangla:

পা.$রেমা \"
স্টকের্ক স(cid:4)জা(cid:4)কে(cid:10)(cid:4) হাযু2।

ইনপা%(cid:21) চে(cid:19)(cid:4)ন\"-

এ পাণ্য(cid:3) ন(cid:4)মা(cid:4)রেন(cid:4) হাযা/,

পারের সমাযা/ করের -(cid:4)ক বং(cid:4)

3. Three-Step Inbound (Input + Quality + Stock):

• Process: Vendor -\ Input Zone -\ Quality Control (QC) -\

Stock.

• Who uses it: Critical industries (Pharmaceuticals, Electronics).
You must check if the product is broken before storing it.

• Bangla:

পাণ্য(cid:3) (cid:20)(cid:21)রেক র(cid:4)খ(cid:4)র আরেগ্র চেক(cid:4)য়্যা(cid:4)জিলজি(cid:31) চে(cid:29)ক (QC)

কর(cid:4) হাযা/। চেযামান:

ওষ(cid:26)কেধার নের্ক(cid:4)ম্প(cid:4)বি(cid:10)।

4. Outbound Flows (

পাণ্য(cid:3) পা(cid:4)ঠা(cid:4)রেন(cid:4) পা.জি1য়্যা(cid:4))

[Based on Slide Page 16 - 20]

"Outbound" means goods going OUT to the customer.

1. One-Step Outbound (Pick/Ship):

• Process: Stock -\ Customer.

• Scenario: You grab the item and hand it to the customer (or

delivery man).

2. Two-Step Outbound (Pick + Ship):

• Process: Stock -\ Output Zone -\ Customer.

• Scenario: You pick items and put them on a loading dock (Output

Zone) waiting for the truck.

3. Three-Step Outbound (Pick + Pack + Ship):

• Process: Stock -\ Packing Zone -\ Output Zone -\

Customer.

• Scenario: Amazon/Daraz style. You pick items, send them to a
table to be boxed and labeled (Packing), then send to the truck.

5. Picking Methods (

পাণ্য(cid:3) স(cid:16)গ্র.রেহার পাদ্ধজি-)

[Based on Slide Page 5 - 9 (File 3)]

How do workers grab items from the shelves efficiently?

• Single Order Picking: You take one order (Order A) and run

around the warehouse to find its items. Slow!

• Batch Picking: You take 3 orders at once. You go to the shelf
and grab *all* the items for Order A, B, and C together to save
walking time. *(
যু(cid:4)কেতা (cid:14)(cid:4)র(cid:14)(cid:4)র হা(cid:4)8টকেতা (cid:10)(cid:4) হাযু2)*

৪বি7 অড(cid:13)(cid:4)কেরর পণ্য(cid:3) স গ্র$হা র্কর(cid:4),

(cid:14)(cid:3)(cid:4)চ বিপবির্ক :

এর্কস(cid:4)কে(cid:23) ৩-

• Wave Picking: Grouping orders by factors like \"Delivery Time\"

or \"Truck Route\". *(
র্ককের পণ্য(cid:3) স গ্র$হা র্কর(cid:4))*

ওকেয়্যা(cid:17) বিপবির্ক :

নেডবি((cid:17)(cid:4)বির স)যু2 (cid:14)(cid:4) র9কেটর ওপর বি(cid:17)বি:

• Cluster Picking: You push a cart with 4 different boxes. You

pick an item and immediately put it into the correct box (Order A,
B, C, or D). No sorting needed later! *(
(cid:14)(cid:4)ক্স (cid:23)(cid:4)কের্ক। পণ্য(cid:3) বি(cid:10)কেয়্যা সর(cid:4)সবির সবিঠার্ক (cid:14)(cid:4)কেক্স র(cid:4)খা(cid:4) হাযু2,
র্করকেতা হাযু2 (cid:10)(cid:4))*

র্ক, (cid:4)স্ট(cid:4)র বিপবির্ক :
তা(cid:4)ই পকের আর (cid:14)(cid:4)ছা(cid:4)ই

ট$বি(কেতা ৪বি7

6. Production Approaches: Push vs. Pull

[Based on Slide Page 11 - 12 (File 3)]

1. Make to Stock (MTS) - "PUSH":

• Concept: You predict demand and build stock *before* anyone buys

it.

• Example: Coca-Cola cans in a supermarket. They are already there

waiting for you.

• Bangla:

ক(cid:4)(cid:20)(cid:21)মা(cid:4)র চেকন(cid:4)র আরেগ্রই পাণ্য(cid:3) তৈ-জির করের (cid:20)(cid:21)রেক র(cid:4)খ(cid:4)।

2. Make to Order (MTO) - "PULL":

• Concept: You wait for a confirmed order, *then* you buy

materials and build it.

• Example: A custom wedding suit or a specialized expensive

machine.

• Bangla:

অর্ডা (cid:4)র পা(cid:4)ওয়্যা(cid:4)র পার পাণ্য(cid:3) তৈ-জির কর(cid:4) শ%র& কর(cid:4)।

Trainer\'s Lab Exercise:

"Students, open your Odoo Inventory App.

Go to Configuration \> Warehouses.

Open your main warehouse.

Look at the \'Incoming Shipments\' option. Change it from \'1

step\' to \'2 steps\'.

Now create a Purchase Order and confirm it.

Check your Inventory Dashboard. Do you see a \'Receipt\' and an

\'Internal Transfer\' waiting? That is the 2-step flow!\"

That is great! Let's move on to Part 2 of Chapter 5. 🚀

In Part 1, we learned how to store goods (Warehousing). Now, in Part 2,
we will learn Advanced Logistics Strategies (how to sell without
storing) and Valuation (how to calculate the money value of your
stock).

Here is the Lecture Sheet for Part 2.

Part 2: Advanced Strategies & Valuation (

অ(cid:3)(cid:4)র্ডা2(cid:4)ন্সর্ডা চেক*শল এবং(cid:16) 2(cid:3)(cid:4)ল%রেয়্যাশন)

1. Learning Outcomes (জিশখনফল)

[Based on Slide Page 2]

By the end of this session, you will be able to:

• Differentiate Strategies: Understand the difference between

Dropshipping and Cross Docking.\
ড$ পবি+বিপ  এ(cid:14)  ক্রস ডবির্ক -
নের্ক0+( প(cid:4)(cid:23)(cid:13)র্ক(cid:3) র্কর(cid:4):
(

এর )কেধা(cid:3) প(cid:4)(cid:23)(cid:13)র্ক(cid:3) নে(cid:14)(cid:4)ঝা(cid:4))

• Optimize Flows: Learn when to use these strategies to reduce

handling time.\
(
প$(cid:14)(cid:4)হা অবি?ট)(cid:4)ইজা র্কর(cid:4):
জা(cid:4)(cid:10)(cid:4))

স)যু2 (cid:14)(cid:4)8চ(cid:4)কেতা র্কখা(cid:10) নের্ক(cid:4)(cid:10) নের্ক0+( (cid:14)(cid:3)(cid:14)হা(cid:4)র র্করকেতা হাকে(cid:14) তা(cid:4)

• Master Valuation: Understand how Odoo calculates stock value using

Standard, Average, or FIFO methods.\
(cid:17)(cid:3)(cid:4)((cid:26)কেয়্যা+(cid:10) আয়্যা: র্কর(cid:4):
(
স্টকের্কর দা(cid:4)) বিহাস(cid:4)(cid:14) র্ককের তা(cid:4) নে(cid:14)(cid:4)ঝা(cid:4))

ওড(cid:26) র্ক(cid:24) (cid:17)(cid:4)কে(cid:14) স্ট(cid:3)(cid:4)ন্ড(cid:4)ড(cid:13),

অ(cid:3)(cid:4)(cid:17)(cid:4)কেরজা (cid:14)(cid:4) FIFO পদ্ধবিতাকেতা

2. Advanced Logistics: Moving Faster

Sometimes, storing goods is too slow or expensive. Odoo supports two
smart alternatives found in your slides.

##### A. Dropshipping (র্ডা.পাজিশজিপা(cid:16))

[Based on Slide Page 3 - File 3]

Definition:

Dropshipping is a retail method where the store does not keep the
products in stock1. Instead, when you sell a product, you buy it from a
third party (Vendor) who ships it directly to the customer2.

Process:

Sales Order: You sell to the Customer^3^.

Dropship: The Vendor sends the item to the Customer (Skipping

your warehouse)^4^.

Bangla:

র্ডা.পাজিশজিপা(cid:16) হারেল(cid:4) এমান একজি(cid:31) পাদ্ধজি- চেযাখ(cid:4)রেন আপাজিন পাণ্য(cid:3) (cid:20)(cid:21)রেক র(cid:4)রেখন ন(cid:4)। ক(cid:4)(cid:20)(cid:21)মা(cid:4)র যাখন
 অর্ডা (cid:4)র করের,
পা(cid:4)জিঠারেয়্যা চে+য়্যা। আপান(cid:4)র ওয়্যা(cid:3)(cid:4)রহা(cid:4)উরেস পাণ্য(cid:3)জি(cid:31) আরেসই ন(cid:4)।

আপাজিন চে2ন্ডররেক বংরেলন এবং(cid:16) চে2ন্ডর সর(cid:4)সজির ক(cid:4)(cid:20)(cid:21)মা(cid:4)রেরর জিঠাক(cid:4)ন(cid:4)য়্যা পাণ্য(cid:3)

🏢

 Odoo Trainer Example:

>

Imagine you sell Heavy Generators.

• Storing them is expensive.

• Delivering them twice (Vendor -\ You -\ Customer) is double the

transport cost.

• Solution: Use Odoo Dropshipping. The Generator goes straight

from the Factory to your Client.

##### B. Cross Docking (

 1স র্ডাজিক(cid:16))

[Based on Slide Page 4 - File 3]

Definition:

Products are unloaded from an incoming truck, sorted, and directly
reloaded onto outbound trucks to continue their journey5.

Key Feature:

The goods spend almost zero time in storage. They just change trucks.

•

IN: Truck A arrives.

• Platform: Goods are moved across the dock.

• OUT: Truck B leaves^6^.

Bangla:

 1স র্ডাজিক(cid:16)-
এ পাণ্য(cid:3) চে(cid:20)(cid:21)(cid:4)রেররে(cid:19) বং(cid:4) -(cid:4)রেক র(cid:4)খ(cid:4) হাযা/ ন(cid:4)। একজি(cid:31) (cid:21).(cid:4)ক চে$রেক পাণ্য(cid:3) ন(cid:4)জিমারেয়্যা
স(cid:4)রে$ স(cid:4)রে$ অন(cid:3) (cid:21).(cid:4)রেক -%রেল চে+ওয়্যা(cid:4) হাযা/। এজি(cid:31) স(cid:4)ধা(cid:4)রণ্য- +;&- পা(cid:29)নশ(cid:30)ল পাণ্য(cid:3) বং(cid:4) ফ(cid:4)(cid:20)(cid:21)
চের্ডাজিল2(cid:4)জিরর (cid:19)ন(cid:3) বং(cid:3)বংহা(cid:4)র কর(cid:4) হাযা/।

3. Inventory Valuation (

ইনরে2ন্টজির 2(cid:3)(cid:4)ল%রেয়্যাশন)

[Based on Slide Page 13 - File 3]

Why is this important?

Your Stock is an Asset (সম্পা+). To know your company's value, you must
know the value of the stock you have on hand 7.

Odoo supports the 3 Legal Ways to calculate this^8^:

|                      |

+---------------+-------------------------------+----------------------+
| Method    | Concept                   | Example          |
+===============+===============================+===============
=======+
| 1. Standard | You fix the price manually.   | You decide: "This   |
| Cost        | It never changes              | Pen is always valued |
|               | automatically.                | at $1.00".         |
|               |                               |                      |
|               | (
আপাজিন জিনরে(cid:19)ই +(cid:4)মা জিঠাক করের
|               | চে+ন)                         |                      |
+---------------+-------------------------------+----------------------+
| 2. Average  | The system recalculates the   | Buy 1 @ $10.        |
| Cost (AVCO) | average price every time you  |                      |
|               | buy. ^9^                      | Buy 1 @ $12.        |
|               |                               |                      |
|               | (
|               |
+---------------+-------------------------------+----------------------+
| 3. FIFO     | The price of the stock        | Useful for           |
| (First In,    | leaving is the price of the   | perishable goods     |
| First Out)  | oldest stock entering.        | like food or         |
|               |                               | medicine.            |
|               | (
আরেগ্র আসরেল আরেগ্র যা(cid:4)রেবং)         |                      |
+---------------+-------------------------------+----------------------+

 গ্রড় মা?ল্য:
 কর(cid:4) হাযা/)                      | each.                |

চেকন(cid:4)র +(cid:4)মা অন%যা(cid:4)য়্যা(cid:30) গ্রড় | Stock Value = $11   |

4. Analyzing Your Supply Chain

[Based on Slide Page 14 - File 3]

As an Odoo Consultant or Manager, before setting up the system, ask
these questions:

What does the company do? Buy, Sell, or Create (Manufacture)?

^10^

Tracking: Do they track stock? How? (Lots/Serial Numbers) ^11^.

Warehouses: How many locations do they have?^12^.

Flows: What is the main path for items coming in (Inbound) and

going out (Outbound)? ^13^.

Trainer\'s Lab Exercise:

"Students, open your Odoo Inventory App.

Product: Create a product named \'Gaming Chair\'.

Routes: Go to the \'Inventory\' tab of the product. Check the

box \'Dropship\'.

Test: Create a Sales Order for the chair. Confirm it.

Check: Does it create a Delivery Order? NO! It creates a

Purchase Order for the Vendor. That is Dropshipping!\"


