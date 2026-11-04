# Video scripts — eight short videos, in sequence

The client sends one short video for each issue, and a screenshot when something changes. We answer the
same way: **eight short videos, each sent on its own with one screenshot and a one-line message.** They
follow the flow the client wrote on 11 October, from the sales order to the last fabric delivery, and
each of their questions is answered inside the steps, at the moment the screen shows it.

**How to read a step:** the bold line is what you **do**. The blue line under it is what you **say** while
you do it, in a relaxed tutorial voice. Do not read it word for word if another wording feels more
natural; the meaning is what matters. Where a step answers one of their questions, it is marked
**(answers Q…)**.

| | |
|---|---|
| Videos | 8, about 2 to 4 minutes each (about 24 minutes in all) |
| Address | `http://localhost:8170` · login `admin` / `admin` |
| Database | `garment_video` — company **Crescent Knit Apparel Ltd** |
| Order used | **S00012** — Nordic Apparel AB — 600 Polo Shirts, Navy (ref NA-PO-2040) |
| Version shown | 19.0.3.51.0 (pushed to their test server branch) |

---

## The eight videos

Record them **in this order**. Each one starts where the one before stopped.

| Video | What it shows | Answers | Length |
|---|---|---|---|
| **1** Sales order → garment plan → yarn purchase | Their flow, step 1. Dates on yarn lines and T&A | Q4 (yarn dates) | 4 min |
| **2** Yarn delivery 1 of 3 | Part receipt, challan, bags | Q2 (challan lock) | 2 min |
| **3** Yarn to the knitter, trip 1 | Allotment, bags, the transfer, same challan | Q3 (Delivery to Knitter, each field) | 4 min |
| **4** Yarn deliveries 2 and 3, trips 2 and 3 | Each issue has its own value | Q5 (partial issue showed full, then zero) | 4 min |
| **5** Fabric back in 3 parts | Challan, lot, rolls per delivery | The special video asked for on 11 Oct | 3 min |
| **6** The final summary | Yarn required, purchased, sent; fabric required, received; every challan | Their flow, "in the end we would know…" | 2 min |
| **7** Order update: more pieces and a new colour | Create New Revision, Buy Extra Yarn, Knit Extra Fabric | Q1 and Q6 (remaining yarn, update button), "add new products" | 3 min |
| **8** The extra yarn goes to the knitter | Extra yarn in, sent on its own challan, extra fabric back | "Same as yarn sent to knitter for extra fabric" (13 Oct) | 3 min |

**How to send:** after each video, take the screenshot named in its box, then send the video, the
screenshot and the one-line message together.

**Their questions, numbered as in these scripts**

| Q | Their question | Date |
|---|---|---|
| 1 | After updating the sales order, how do we buy the remaining yarn? | 12 Oct |
| 2 | Challan No. and Date must be read-only once Done | 12 Oct |
| 3 | What is Delivery to Knitter / the Warehouse In-Out list? Explain each field; show required, issued, remaining | 12 Oct |
| 4 | Yarn dates do not show on the yarn lines or in T&A | 12 Oct |
| 5 | We issue yarn in parts; the first issue shows the full value and the second shows zero | 13 Oct |
| 6 | We do not understand the garment update button; the yarn did not change | 13 Oct |

---

## Read this first

**Prepared for you**

| Prepared | Why |
|---|---|
| Quotation **S00012** saved as a draft: Nordic Apparel AB, Polo Shirt PS-101 Navy, S 150 / M 300 / L 150 | Video 1 starts by confirming it. Typing order lines on camera adds nothing |
| Free stock of both yarns is 0 | **Check Stock** says "buy everything", so the numbers are clean |
| Quality checks on receipts are switched off in this database | Otherwise each receipt asks for a quality check first |
| Grey fabric is tracked by lot | Fabric comes back lot-wise |

**Rules while recording**

- **Do not create any other record first.** The numbers below (P00023, WH/IN/00027 …) are the next free
  numbers. If one is higher on your screen, carry on with the number you see.
- If a purchase order shows a **Confirm Order** button, press it. If it already says *Purchase Order*,
  do nothing.
- **Stop the recording between videos, but do not close the browser.** The next video continues on the
  same order.
- Dates: pick them in the calendar. The script uses October and November 2026.
- A second take needs the database reset. Tell me and I reset it in 1 minute.

---

## Every number on one page

| What | Number | Detail |
|---|---|---|
| Sales order | **S00012** | Nordic Apparel AB — 600 pcs Navy (S 150, M 300, L 150) |
| Garment plan | **GP/2026/0014** | |
| Yarn & Fabric Plan | **GFP/2026/0012** | Grey Pique 220 GSM — **249.46 kg** |
| Yarn | Cotton 30/1 Combed | 248.15 kg, **10 bags** · Spandex 40D 13.06 kg, **3 bags** |
| Yarn purchase | **P00023** | Premier Yarn Traders — Cotton 248.18 + Spandex 13.08 |
| Yarn delivery 1 | **WH/IN/00027** | Challan **73001** — Cotton 100 + Spandex 13.08 → **7 bags** |
| Yarn delivery 2 | **WH/IN/00028** | Challan **73002** — Cotton 100 → **bags 005–008** |
| Yarn delivery 3 | **WH/IN/00030** | Challan **73003** — Cotton 48.18 → **bags 009–010** |
| Knitting order | **P00024** | Knit Line Mills — 249.47 kg |
| Allotment 1 / trip 1 | **GYA/2026/0010** / **WH/RES/00014** | Challan 73001 — 113.08 kg, 7 bags |
| Allotment 2 / trip 2 | **GYA/2026/0011** / **WH/RES/00015** | Challan 73002 — 100.00 kg, 4 bags |
| Allotment 3 / trip 3 | **GYA/2026/0012** / **WH/RES/00016** | Challan 73003 — 48.18 kg, 2 bags |
| Fabric back 1 | **WH/IN/00029** | Challan **21101**, lot **KLM-4001** — 100 kg → rolls 001–005 |
| Fabric back 2 | **WH/IN/00031** | Challan **21102**, lot **KLM-4002** — 100 kg → rolls 006–010 |
| Fabric back 3 | **WH/IN/00032** | Challan **21103**, lot **KLM-4003** — 49.47 kg → rolls 011–013 |
| Revision | **GP/2026/0015** | Navy M 300 → 400, **Black M 100 added** (600 → 800 pcs) |
| Extra yarn | **P00025** | Cotton **82.19** + Spandex **4.33** only |
| Extra fabric | **P00026** | Grey Pique **82.62 kg** only |
| Extra yarn in | **WH/IN/00033** | Challan **73004** → bags 011–014 and spandex 004 |
| Allotment 4 / trip 4 | **GYA/2026/0013** / **WH/RES/00017** | Challan 73004 — 86.52 kg, 5 bags |
| Extra fabric back | **WH/IN/00034** | Challan **21104**, lot **KLM-4004** — 82.62 kg → rolls 014–018 |

---

## Before you press record

1. Start the server (skip if it is running):

```
bash /home/odoo-dbsl/Downloads/odoo/pg-start.sh
cd /home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-19.0+e.20260626
../venv/bin/python -m odoo -c ../odoo.conf -d garment_video --db_port=5433 --db-filter=garment_video \
  --addons-path="/home/odoo-dbsl/Downloads/odoo/pakistan garments/addons,./odoo/addons" \
  --data-dir=../data-dir --http-port=8170
```

2. Browser: `http://localhost:8170` → `admin` / `admin` → **Ctrl + Shift + R** once.
3. Zoom 110%, close other tabs.

---

## VIDEO 1 — Sales order, garment plan and yarn purchase (4 minutes)

| | |
|---|---|
| Answers | Their flow step 1 ("sale order → garment plan created"), and **Q4** yarn dates |
| Screenshot to send with it | Garment Plan **GP/2026/0014** → tab **Time & Action**, showing Yarn Procurement 14–20 Oct and Knitting 21 Oct–5 Nov |
| Message to send with it | *Video 1: sales order → garment plan → yarn purchase. The dates typed on the plan now show on the yarn lines and in T&A.* |

**Intro — home screen**

> "Assalamu alaikum. I am going to show you the full flow in eight short videos, one order from the
> sales order to the last fabric delivery, and I will answer your questions as we reach them. This is
> video one: the sales order, the garment plan and the yarn purchase."

**1 · Open the order** — **Sales** → click **S00012** (Nordic Apparel AB).

> "Let's start from the sales order. This is S00012, a customer order from Nordic Apparel."

**2 · Look at the lines** — point at Polo Shirt PS-101 Navy: **S 150, M 300, L 150**.

> "It is 600 polo shirts, navy, in three sizes: 150 small, 300 medium, 150 large."

**3 · Confirm** — press **Confirm**, then click the **Garment Plan** button (top right). You see
**GP/2026/0014**, Running.

> "I confirm the order. And see, a Garment Plan button appears. The system created the garment plan
> by itself. I did not create anything by hand."

**4 · Make the stage plans** — press **Generate Stage Plans** → tab **Yarn & Grey Fabric**: one row,
**GFP/2026/0012**, Grey Pique 220 GSM, **249.46 kg**.

> "Now I press Generate Stage Plans. This makes the plans for yarn, dyeing, cutting and the final BOM.
> Here is the fabric plan: we need 249 kilos of grey fabric for these 600 pieces."

**5 · Open the fabric plan** — **Garments → Yarn → Yarn & Fabric Plans → GFP/2026/0012**.

> "Let's open this yarn and fabric plan. This is where we plan the yarn and the knitting."

**6 · Choose the knitter** — tick **Subcontract Knitting** → **Knitter**: **Knit Line Mills**.

> "This fabric is knitted outside, so I tick Subcontract Knitting and choose the knitter, Knit Line
> Mills."

**7 · Type the dates** — Yarn Procurement Date **14 Oct**, Procurement Deadline **20 Oct**, Fabric
Production Date **21 Oct**, Required Completion Date **5 Nov** → **Save** (cloud icon).

> "Now the dates. We want the yarn from 14 October, at the latest by the 20th. Knitting starts on the
> 21st and must finish by 5 November. And I save."

**8 · Show the yarn and the bags** — tab **Yarn Lines** → press **Recalculate from Yarn Composition**.
Point at the column **Bags** (next to Required KG): Cotton **248.15 kg, 10**; Spandex **13.06 kg, 3**.
If you do not see **Bags**, scroll the list a little to the **left**.

> "Here are the yarn lines: 248 kilos of cotton, that is 10 bags, and 13 kilos of spandex, 3 bags."

**8a · Explain Bags Balance** — scroll right and point at **Bags Received 0.00** and **Bags Balance
−10.00 / −3.00** (in red).

| Column | Cotton | Spandex | Meaning |
|---|---|---|---|
| Bags | 10 | 3 | Bags the order needs |
| Bags Received | 0 | 0 | Bags that have arrived so far |
| Bags Balance | **−10** | **−3** | Received minus needed. Minus means bags **still to come** |

> "One thing so it does not confuse you. Bags is what we need: 10 and 3. Bags Received is zero, because
> nothing has arrived yet. And Bags Balance shows minus 10 and minus 3. Minus only means these bags are
> still to come. When all the yarn is received, it becomes zero. You will see that in the later videos."

**8b · Show the dates on the yarn lines (answers Q4)** — in the same list point at **Procurement Date
14 Oct** and **Deadline 20 Oct** on both rows.

> "Now look at these two columns, Procurement Date and Deadline. This was your question: you typed the
> dates on the plan, but they stayed empty here. Before, the lines took the dates only once, when they
> were created. Now whatever you type on the plan comes to every yarn line."

**9 · Show the dates in T&A (answers Q4)** — **Garments → Planning → Garment Plans → GP/2026/0014** → tab
**Time & Action**: **Yarn Procurement 14 Oct → 20 Oct**, **Knitting 21 Oct → 5 Nov**.

> "And the same in the T&A. Yarn Procurement runs from the 14th to the 20th, and Knitting from the 21st
> to 5 November, exactly what I typed. Before, the T&A was not connected to these dates at all. Now you
> type them once and both places follow."

**10 · Check the stock** — back on **GFP/2026/0012** → **Check Stock**. Message: *Cotton required 248.15,
free stock 0.00, buy 248.18 · Spandex required 13.06, free stock 0.00, buy 13.08.*

> "Before buying, I check the stock. There is no free yarn in the store, so we have to buy all of it."

**11 · Approve and buy** — **Submit** → **Approve** → **Create RFQs**. Message: *RFQs created — P00023.*

> "I submit the plan, approve it, and press Create RFQs. The system makes the purchase order for the
> yarn."

**12 · Look at the purchase order** — **Purchases** (top right) → **P00023** → **Confirm Order** if shown.
Cotton **248.18**, Spandex **13.08**, expected arrival **20 Oct**.

> "Here it is, P00023, to Premier Yarn Traders: 248 kilos of cotton and 13 of spandex. And look at the
> expected arrival: 20 October, the deadline I typed."

**Outro — stop the recording after this**

> "So that is the start: order confirmed, plan made, dates set, yarn ordered. In the next video the
> first yarn arrives."

---

## VIDEO 2 — Yarn delivery 1 of 3: challan and bags (2 minutes)

| | |
|---|---|
| Answers | **Q2** challan lock |
| Screenshot to send with it | Receipt **WH/IN/00027**, status Done, Challan No. 73001 greyed out |
| Message to send with it | *Video 2: first yarn delivery, bags registered for what came. Once the receipt is Done, Challan No. and Date are read-only.* |

**Intro — on the purchase order P00023**

> "Video two. The spinner does not send all the yarn at once. Today the first truck arrives with 4 bags
> of cotton, 100 kilos, and all the spandex."

**1 · Open the receipt** — on **P00023** press **Receive**. Receipt **WH/IN/00027** opens.

> "From the purchase order I press Receive. This is the receipt."

**2 · Type what came** — **Operations**: Cotton **Quantity** 248.18 → type **100**. Leave Spandex 13.08.

> "The system shows the full quantity, 248 kilos. But only 100 came, so I type 100. The spandex came in
> full, so I leave it."

**3 · Type the challan** — **Challan No.** **73001**, **Challan Date** **14 Oct 2026**.

> "Here I write the challan number from the vendor's paper, 73001, and the date."

**4 · Validate** — **Validate** → **Create Backorder?** → **Create Backorder**.

> "I validate. The system asks what to do with the 148 kilos that did not come. I choose Create
> Backorder, so it stays open and waits for the next truck."

**5 · Register the bags** — **Register Yarn Bags**. Message: *7 bags added for challan 73001.* →
**Yarn Bags**: cotton **001–004** (25 kg each), spandex **001–003** (5, 5, 3.08).

> "Now I press Register Yarn Bags. Seven bags: four of cotton and three of spandex. Only for what came
> today, not for the whole order, and every bag carries challan 73001. The store can type the real
> weight of each bag here, and the difference is the claim to the spinner."

**6 · Show the challan is locked (answers Q2)** — go back to **WH/IN/00027**, click on **Challan No.**:
it is grey and cannot be changed.

> "Now your point about the challan. You showed me that after the receipt was done, you could still
> change the number. You were right, that should not happen. Look now: the receipt is Done, and I
> cannot click into Challan Number or Challan Date any more. Once a receipt, a delivery or an internal
> transfer is done, they are locked. So check the number before you press Validate. And if someone
> forgets to type it, it can still be typed once, and then it locks."

**Outro — stop the recording after this**

> "So the first delivery is in the store, in 7 bags, on challan 73001. Next video: we send it to the
> knitter."

---

## VIDEO 3 — Yarn to the knitter, trip 1 (4 minutes)

| | |
|---|---|
| Answers | **Q3** Delivery to Knitter, each field, required / issued / remaining |
| Screenshot to send with it | Allotment **GYA/2026/0010** → tab **Yarn**, showing Required / Already Issued / Allocated KG / Remaining |
| Message to send with it | *Video 3: yarn to the knitter. Delivery to Knitter is the stock transfer that moves the yarn; it fills itself, and you see Required, Already Issued and Remaining before issuing.* |

**Intro**

> "Video three. The yarn that came now goes to the knitter. This is where you asked about Delivery to
> Knitter and the Warehouse In and Out list, so I will go slowly."

**1 · Open the fabric plan** — **Garments → Yarn → Yarn & Fabric Plans → GFP/2026/0012**.

> "I go back to the yarn and fabric plan."

**2 · Start knitting** — **Generate Fabric BOM**, then **Start Knitting**. Message: *purchase order P00024
to Knit Line Mills.* → **Purchases** → **P00024** → **Confirm Order** if shown. Grey Pique **249.47 kg**.

> "First the knitter needs an order. I press Generate Fabric BOM, then Start Knitting. This creates the
> knitting order to Knit Line Mills for 249 kilos of fabric. One important thing: Start Knitting also
> creates the transfer that will carry our yarn to the knitter. So always press Start Knitting before
> you allocate yarn."

**3 · Create the allotment** — back on **GFP/2026/0012** → **Allocate Yarn**. **GYA/2026/0010** opens.

> "Now I press Allocate Yarn. This opens a yarn allotment."

**4 · Explain the fields (answers Q3)** — point at each field on the left as you name it.

> "You asked what each field means, so let me go through them. Yarn and Fabric Plan: the fabric this
> yarn is for. Garment Plan: the order. Knitter: the knitting vendor who gets the yarn. Issued On: the
> date the yarn leaves for the knitter."

**5 · Explain Delivery to Knitter (answers Q3)** — point at **Delivery to Knitter: WH/RES/00014**.

> "And this one, Delivery to Knitter. There are two different things here. This allotment is only our
> record: which yarn, which bags, how many kilos, and how much fabric should come back. It does not
> move any stock. Delivery to Knitter is the real stock transfer that takes the yarn out of our store
> to the knitter. When we validate that transfer, the yarn is issued.
>
> Before, this list showed every transfer in the company, receipts and deliveries, and that is why you
> saw Warehouse In and Out. Now it fills by itself with the transfer for this knitter, and the list
> shows only this knitter's transfers."

**6 · Show the quantities (answers Q3)** — tab **Yarn**. Do not type anything. Cotton: Required
**248.18**, Already Issued **0.00**, Allocated **248.18**, Remaining **0.00**.

> "You also asked to see the quantities before issuing. Here they are. Required is what the knitter
> needs. Already Issued is what went on earlier trips, zero for now. Allocated is this trip. Remaining
> is what is left after it. It opens with everything, 248 kilos, but we only have 100 kilos in the
> store, so I will tick only the bags we have."

**7 · Tick the bags** — **Select Bags** → tick the box at the very top (all 7 rows) → **Issue to this
Allocation**. Message: *7 bags attached to GYA/2026/0010, 113.08 kg.*

> "I press Select Bags. These are the bags in the store. The storekeeper does not type kilos, he just
> ticks the bags going on the truck and presses Issue to this Allocation. Seven bags, 113 kilos."

**8 · See the allotment follow the bags** — breadcrumb **GYA/2026/0010** → tab **Yarn**: Cotton
**Allocated 100.00**, **Remaining 148.18**. Top: **Allocated 113.08**, **Expected Fabric 107.99**.

> "And look, the allotment changed by itself. Cotton allocated is now 100, not 248, and 148 kilos are
> remaining. I will come back to this in the next video, because it is your other question."

**9 · Issue** — press **Issue to Knitter**.

> "I press Issue to Knitter. The record is done. Now the yarn has to move."

**10 · Open the transfer** — click the arrow next to **WH/RES/00014**.

> "I open the Delivery to Knitter transfer."

**11 · Check the quantity** — look at the **Operations** table. Do not type anything if it matches.

| Yarn | Demand | Quantity | Meaning |
|---|---|---|---|
| Cotton 30/1 Combed | 248.18 | **100.00** | Demand is everything the knitter needs for the order. Quantity is what goes on **this trip**: the 100 kg we have in the store |
| Spandex 40D | 13.08 | **13.08** | All of it goes now |

The orange label **Exp …** next to cotton only means the rest is expected later; ignore it. If Cotton
Quantity does not show 100, click that cell and type **100**.

> "Here is what goes on this trip. Demand is the full yarn the knitter needs for the order, 248 kilos.
> Quantity is what we are sending now. The system already filled it with the 100 kilos we have in the
> store, and the spandex. So I do not need to type anything."

**12 · Pick the receipt** — **From Receipt**: choose **WH/IN/00027**. **Challan No.** fills with **73001**.

> "Now the challan. I do not type a new number. In From Receipt I pick the receipt the yarn came in on,
> and the challan fills by itself, 73001. So one number follows the yarn from the spinner's gate to the
> knitter's gate."

**13 · Validate** — **Challan Date** 14 Oct → **Validate** → **Create Backorder**.

> "I validate, and again Create Backorder, because 148 kilos are still to go."

**Outro — stop the recording after this**

> "So remember: the allotment is the record, Delivery to Knitter is the transfer that moves the yarn,
> and both carry the same challan. Next video: the rest of the yarn."

---

## VIDEO 4 — Yarn deliveries 2 and 3: each issue has its own value (4 minutes)

| | |
|---|---|
| Answers | **Q5** partial yarn issue showed the full value, then zero |
| Screenshot to send with it | Garment Plan **GP/2026/0014** → tab **Yarn Allotted to Knitter**, showing three allotments with their own Allocated and Expected Fabric |
| Message to send with it | *Video 4: partial yarn issue is fixed. Each allotment takes the weight of its own bags, so every trip shows its own yarn and expected fabric, and none is zero.* |

**Intro**

> "Video four. This is your point from 13 October: you issued part of the yarn, the allotment showed
> the full value, and the second one showed zero."

**1 · Show the first allotment (answers Q5)** — **GP/2026/0014 → Yarn Allotted to Knitter** →
**GYA/2026/0010**: **Allocated 113.08**, **Expected Fabric 107.99**, **Variance 0.00**.

> "Let's look at the allotment from the last video. In your test you issued 250 kilos out of 967, but
> the allotment kept showing the full 967 kilos and the full expected fabric. That was a mistake on my
> side: the allotment did not follow the bags.
>
> Now it takes the weight of the bags you tick. We sent 113 kilos, so Allocated is 113, not the whole
> order, and Expected Fabric is 108 kilos, the fabric that should come back from this trip only. And
> Variance is zero. It stays zero until fabric really comes back, so you no longer see a red minus on
> yarn you have just issued."

**2 · Open the second delivery** — **GP/2026/0014 → Transfers** → **WH/IN/00028** (challan blank,
148.18 kg).

> "Three days later the second truck comes. Here is the open receipt. See, its challan is blank. It
> does not copy the first one, because it is a different paper."

**3 · Receive 100 kg** — Cotton **Quantity** → **100**. **Challan No.** **73002**, date **17 Oct** →
**Validate** → **Create Backorder**.

> "This time 100 kilos again, on challan 73002. Validate, and Create Backorder for what is left."

**4 · Register the bags** — **Register Yarn Bags** → *4 bags added for challan 73002* → bags **005–008**.

> "Register Yarn Bags. Four bags, and look at the numbers: 005 to 008. They carry on, they never start
> again from 001."

**5 · Second allotment** — **GFP/2026/0012** → **Allocate Yarn** → **GYA/2026/0011**, Delivery to Knitter
**WH/RES/00015**. Tab **Yarn**: Cotton **Already Issued 100.00**.

> "Back on the plan, Allocate Yarn again. A new allotment, and Delivery to Knitter is filled again.
> Look at Already Issued: 100. It knows what went on the first trip."

**6 · Tick the bags** — **Select Bags** → tick **005–008** (the bright rows) → **Issue to this
Allocation** → *4 bags, 100.00 kg*.

> "Select Bags. The grey rows are bags already gone. I tick the four new ones and issue."

**7 · Show the second issue is not zero (answers Q5)** — breadcrumb **GYA/2026/0011**: Cotton
**Allocated 100.00**, **Remaining 48.18**, **Expected Fabric 95.50** → **Issue to Knitter**.

> "And this is the second half of your question. In your test the second allotment was zero. Here it is
> not: 100 kilos allocated, 95 kilos of fabric expected, and 48 kilos still remaining. So for every
> trip you know how much yarn went and how much fabric should come back against it."

**8 · Open the transfer** — on **GYA/2026/0011**, move the mouse over **WH/RES/00015** (next to Delivery
to Knitter) and click the small **arrow** that appears at its right. Other way: **GP/2026/0014 →
Transfers → WH/RES/00015**.

> "Now the yarn has to move, so I open the Delivery to Knitter transfer."

**8a · Check the quantity** — Cotton: Demand **148.18**, **Quantity 100.00**. Do not type anything. (If it
is not 100, press **Check Availability**, or type **100**.)

> "Demand is what is still to go to the knitter, 148 kilos. Quantity is this trip, the 100 kilos we just
> received."

**8b · Pick the receipt** — **From Receipt** → choose **WH/IN/00028**. **Challan No.** fills with **73002**.
**Challan Date** → **17 Oct**.

> "In From Receipt I pick the second receipt, and the challan becomes 73002 by itself."

**8c · Validate** — **Validate** → **Create Backorder**.

> "Validate, and Create Backorder, because 48 kilos are still to go on the last trip."

**9 · Third delivery** — **Transfers** → **WH/IN/00030** (48.18 kg) → **Challan No.** **73003**, date
**20 Oct** → **Validate** → **Register Yarn Bags** → bags **009** (25 kg) and **010** (**23.18 kg**).

> "The last truck: the remaining 48 kilos, challan 73003. No backorder question this time, because
> everything has now arrived. Two bags, and the last one is a part bag, 23 kilos. The system keeps it
> as it is."

**10 · Third allotment** — **GFP/2026/0012** → **Allocate Yarn** → **GYA/2026/0012**: Cotton **Already
Issued 200.00**, Allocated **48.18**, Remaining **0.00** → **Select Bags** → tick **009, 010** → **Issue
to this Allocation** → back → **Issue to Knitter**.

> "Third allotment. Already issued 200, this trip 48, remaining zero. Tick the two bags, issue."

**11 · Send it** — **WH/RES/00016** → Cotton **Quantity 48.18** already filled → **From Receipt
WH/IN/00030** → challan **73003** → **Validate**.

> "And the last transfer, on challan 73003."

**12 · Show all three** — **GP/2026/0014** → tab **Yarn Allotted to Knitter**:

| Allotment | Challan | Bags | Allocated | Expected Fabric |
|---|---|---|---|---|
| GYA/2026/0010 | 73001 | 7 | 113.08 | 107.99 |
| GYA/2026/0011 | 73002 | 4 | 100.00 | 95.50 |
| GYA/2026/0012 | 73003 | 2 | 48.18 | 46.01 |
| **Total** | | **13** | **261.26** | |

> "Now on the garment plan, Yarn Allotted to Knitter. Three trips, each with its own challan, its own
> bags, its own kilos and its own expected fabric. In total 13 bags, 261 kilos."

**Outro — stop the recording after this**

> "So partial issue works now: each trip shows its own value. Next video: the fabric coming back."

---

## VIDEO 5 — Fabric back in 3 parts: challan, lot, rolls (3 minutes)

| | |
|---|---|
| Answers | The special video asked for on 11 October (fabric received in parts with rolls registered) |
| Screenshot to send with it | **Garments → Knitting → Fabric Roll Register**, filtered on GP/2026/0014, showing rolls with Lot and Challan |
| Message to send with it | *Video 5: fabric received in three parts. Each delivery has its own challan and lot, and rolls are registered only for what came.* |

**Intro**

> "Video five. Now the knitter sends the fabric back, also in parts. Each part has its own challan and
> its own lot number."

**1 · Open the fabric receipt** — **GP/2026/0014 → Transfers** → **WH/IN/00029** (Knit Line Mills,
249.47 kg).

> "In Transfers there is a receipt from Knit Line Mills for the whole fabric, 249 kilos."

**2 · Type what came** — in the **Operations** table click directly on the number **249.47** under
**Quantity** (not on the product name, and not on **Details**). The cell opens; type **100**. Then
**Challan No.** **21101**, date **25 Oct**.

If the number does not open when you click it, press **Ctrl + Shift + R** once and click it again.

> "The first delivery is 100 kilos, on the knitter's challan 21101."

**3 · Type the lot** — **Lot No.** **KLM-4001** (just below Challan Date).

There are two places a lot can be typed. Use the first one in the video.

| Where | When to use it |
|---|---|
| **Lot No.** on the receipt (below Challan Date) | The delivery is **one lot**. Typed once, it goes on every fabric line that has no lot yet |
| **Details** on a line → *Detailed Operations* window | Standard Odoo. Use it when **one delivery has several lots**, or two fabrics with different lots: one row per lot, each with its own quantity |

If you opened **Details** by mistake, press **Discard** (or leave the lot empty and Save) and carry on.

> "And here is the lot number. Fabric comes lot-wise, so I type the lot once, here, next to the
> challan. No need to open each line."

**4 · Validate and register rolls** — **Validate** → **Create Backorder** → **Register Fabric Rolls** →
*5 rolls added for challan 21101* → **Fabric Rolls**: rolls **001–005**, 20 kg each, lot KLM-4001.

> "Validate, Create Backorder, and Register Fabric Rolls. Five rolls, only for the 100 kilos that came.
> Each roll has its lot and its challan. The inspector writes GSM, width and shade on each roll here,
> and passes it or puts it on hold."

**5 · Second delivery** — **Transfers** → **WH/IN/00031** → Quantity **100**, Challan **21102**, date
**30 Oct**, Lot **KLM-4002** → **Validate** → **Create Backorder** → **Register Fabric Rolls** → rolls
**006–010**.

> "Second delivery, same steps: 100 kilos, challan 21102, a new lot. And the rolls carry on from 006."

**6 · Third delivery** — **Transfers** → **WH/IN/00032** (49.47 kg) → Challan **21103**, date **5 Nov**,
Lot **KLM-4003** → **Validate** → **Register Fabric Rolls** → rolls **011–013** (last one **9.47 kg**).

> "And the last one, the remaining 49 kilos, challan 21103, lot 4003. Three rolls, the last one is a
> small roll of 9 kilos."

**7 · Show the roll register** — **Garments → Knitting → Fabric Roll Register** → search **GP/2026/0014**:
13 rolls, three lots, three challans.

> "And here is the roll register for this order: 13 rolls, three lots, three challans. If a roll has a
> problem in cutting, you can go straight back to its lot and its challan."

**Outro — stop the recording after this**

> "So fabric comes back in parts, with challan, lot and rolls for each delivery. Next video: the
> summary of the whole order."

---

## VIDEO 6 — The final summary (2 minutes)

| | |
|---|---|
| Answers | Their flow: "in the end we would know how much yarn required, purchased, sent to knitter, how much fabric required and received, with all challan numbers" |
| Screenshot to send with it | Yarn & Fabric Plan **GFP/2026/0012** → tab **Challans** |
| Message to send with it | *Video 6: the summary on one plan — yarn required, purchased, received and sent; fabric required, received and balance; every challan in and out.* |

**Intro**

> "Video six. You wrote that at the end you want to know how much yarn was required, purchased and
> sent to the knitter, and how much fabric was required and received, with all the challan numbers.
> It is all on one plan. Let me show you."

**1 · Yarn: required, purchased, received** — **GFP/2026/0012** → tab **Yarn Lines** (scroll right for
Ordered and Received).

| Yarn | Required | Ordered | Received | Bags | Bags Received |
|---|---|---|---|---|---|
| Cotton 30/1 Combed | 248.15 | 248.18 | 248.18 | 10 | 10 |
| Spandex 40D | 13.06 | 13.08 | 13.08 | 3 | 3 |

Bags Balance is now **0.00** on both rows.

> "First the yarn. Required 248 kilos of cotton, ordered 248, received 248, 10 bags needed and 10 bags
> received. Same for the spandex. And remember Bags Balance, which was minus 10 in the first video? It
> is zero now, because every bag has arrived."

**2 · Yarn sent, fabric received, balance** — tab **Challans**: Yarn Sent to Knitter **261.26 kg**,
Fabric Expected **249.47 kg**, Fabric Received **249.47 kg**, **Balance 0.00**.

> "Now the knitter side. Yarn sent to the knitter 261 kilos. Fabric expected 249, fabric received 249.
> And the balance is zero: nothing is left at the knitter."

**3 · Every challan** — same tab, the list below: 9 rows, all Done. Yarn in **73001, 73002, 73003**;
yarn out **73001, 73002, 73003**; fabric in **21101, 21102, 21103**.

> "And underneath, every delivery with its challan number. Three in from the spinner, three out to the
> knitter on the same numbers, and three back from the knitter. The whole story of this order on one
> screen."

**4 · Actual fabric per trip** — **GP/2026/0014** → tab **Yarn Allotted to Knitter**: Actual Fabric
**107.98**, **95.49**, **46.01**.

> "And for each trip, the fabric that actually came back against it. Nobody typed these numbers. They
> come from the knitter's receipts."

**5 · All orders together (optional)** — **Garments → Planning → Challan Register**.

> "If you want every challan of every order in one list, it is here, in the Challan Register."

**Outro — stop the recording after this**

> "So that is the full order, start to finish. Next video: what happens when the buyer changes the
> order."

---

## VIDEO 7 — Order update: more pieces and a new colour (3 minutes)

| | |
|---|---|
| Answers | **Q1** buying the remaining yarn, **Q6** the garment update button, and "add new products after the initial order" |
| Screenshot to send with it | Garment Plan **GP/2026/0015** with the blue bar *"The revision needs more yarn than was bought"* and the **Buy Extra Yarn** button |
| Message to send with it | *Video 7: order update. Change the order → Create New Revision → Buy Extra Yarn. Only the extra is raised. The bug that counted only the last colour is fixed.* |

**Intro (answers Q6)**

> "Video seven. This one is about updating an order: how the update button works, and how to buy the
> remaining yarn.
>
> First let me be honest about what happened on your side. You increased your order from 400 to 900
> pieces, and later from 14,200 to 29,200, and the fabric and yarn did not change. That was a bug in
> the module, not something you did wrong. Your dyed fabric is one product for all colours, and the
> system was counting only the last colour of the order. That was Red, which you did not change, so
> nothing moved. It is fixed now, every colour is counted, and when you upgrade the module your old
> plans are corrected by themselves.
>
> Now let me show you how it works. It is three steps."

**1 · Open the order** — **Sales → Orders → S00012**.

> "Step one, change the sales order. The buyer wants more."

**2 · Increase a quantity** — line **Navy, M**: **300 → 400**.

> "100 more pieces of navy medium, so 300 becomes 400."

**3 · Add a new colour** — **Add a product** → type **Polo Shirt PS-101** and choose it. A grid opens with
colours and sizes → type **100** in **Black / M** → **Confirm**.

> "And the buyer also wants a new colour. You asked if a new product can be added after the order is
> confirmed. Yes. I add the product, and in this grid I type 100 for black, medium."

**4 · Save** — **Save** (cloud icon). Yellow bar: *Black, M: new, 100 pcs · Navy, M: 300 → 400 pcs ·
Total: 600 → 800 pcs.*

> "I save. And look at this yellow bar: the order no longer matches its plan. It tells me exactly what
> changed. Black medium is new, navy medium went from 300 to 400, the total from 600 to 800."

**5 · Create the revision (answers Q6)** — press **Create New Revision** → **Garment Plan** →
**GP/2026/0015**, revision 1. Chatter: Grey Pique **249.46 → 332.07 kg**; Cotton **248.15 → 330.33 kg
(10 → 14 bags)**; Spandex **13.06 → 17.39 kg**; Dyeing: Black added.

> "Step two, Create New Revision. This is the update button you asked about. It makes a new revision of
> the plan and recalculates everything. Here in the notes you can read it: fabric from 249 to 332
> kilos, cotton from 10 bags to 14, and the dyeing for the new black colour is added."

**6 · See the shortage (answers Q1)** — the blue bar at the top: **Cotton 82.19 kg**, **Spandex 4.33 kg**
still to buy. A second bar: **82.62 kg** more grey fabric to knit.

> "Now your question: how do we buy the remaining yarn? The plan tells you. This blue bar says we need
> 82 more kilos of cotton and 4 of spandex than we bought. And this one says the knitter needs to make
> 82 more kilos of fabric."

**7 · Buy the extra yarn (answers Q1)** — press **Buy Extra Yarn**. Message: *P00025 for the extra yarn
only.*

> "Step three, Buy Extra Yarn, right here on the garment plan. One click."

**8 · Compare the two purchase orders** — **Purchases**: **P00025** = Cotton **82.19** + Spandex **4.33**
(Confirm Order if shown). **P00023** still 248.18 + 13.08.

> "Here is the new purchase order: 82 kilos of cotton and 4 of spandex. Only the difference. And the
> first purchase order is exactly as it was, 248 and 13. Nothing we already bought is touched."

**9 · Order the extra fabric** — **Yarn & Grey Fabric** → **GFP/2026/0012** → **Knit Extra Fabric** →
*P00026 for the extra 82.62 kg only* → **Purchases** → **P00026** (Confirm Order if shown). **P00024**
still 249.47.

> "The same for the knitter. On the fabric plan I press Knit Extra Fabric, and the knitter gets a new
> order for the extra 82 kilos only. The first knitting order is not changed."

**10 · Old records are still there** — **GP/2026/0015 → Yarn Allotted to Knitter**: the three earlier
allotments.

> "And everything we did before is still here on the new plan: the three allotments, the bags, the
> challans. A revision never changes what was already bought, received or sent."

**Outro — stop the recording after this**

> "So, three steps: change the order, Create New Revision, Buy Extra Yarn. Last video: the extra yarn
> going to the knitter."

---

## VIDEO 8 — The extra yarn goes to the knitter (3 minutes)

| | |
|---|---|
| Answers | "And same as yarn sent to knitter for extra fabric" (13 October) |
| Screenshot to send with it | Yarn & Fabric Plan **GFP/2026/0012** → tab **Challans** after the extra, Balance 0.00 |
| Message to send with it | *Video 8: the extra yarn is received on its own challan, sent to the knitter, and the extra fabric comes back. Same steps as before.* |

**Intro**

> "Video eight, the last one. You asked if the extra yarn goes to the knitter the same way, for the
> extra fabric. Yes, exactly the same steps. Let me show you quickly."

**1 · Receive the extra yarn** — **GP/2026/0015 → Transfers** → **WH/IN/00033** (Cotton 82.19, Spandex
4.33) → **Challan No.** **73004**, date **8 Nov** → **Validate**.

> "The extra yarn arrives on its own challan, 73004. I validate."

**2 · Register the bags** — **Register Yarn Bags** → *5 bags*: cotton **011–014** (last one 7.19 kg),
spandex **004**.

> "Register the bags. And look, cotton bags 011 to 014. The numbering carries on even after the
> revision. It is still the same order."

**3 · Allot it** — **GFP/2026/0012** → **Allocate Yarn** → **GYA/2026/0013**, Delivery to Knitter
**WH/RES/00017**: Cotton Required **330.37**, **Already Issued 248.18**, Allocated **82.19**, Remaining
**0.00**.

> "Allocate Yarn. Required is now the new total, 330 kilos. Already issued 248, so this trip is the
> extra 82, and remaining becomes zero."

**4 · Tick and issue** — **Select Bags** → tick the 5 bright rows → **Issue to this Allocation** → *5 bags,
86.52 kg* → back → **Issue to Knitter**.

> "Tick the five new bags, issue."

**5 · Send it** — **WH/RES/00017** → Quantity already filled (Cotton 82.2, Spandex 4.33) → **From Receipt
WH/IN/00033** → challan **73004** → **Validate**.

> "And the transfer, with the same challan 73004. The extra yarn is at the knitter."

**6 · Extra fabric back** — **Transfers** → **WH/IN/00034** (82.62 kg) → Challan **21104**, date **15 Nov**,
Lot **KLM-4004** → **Validate** → **Register Fabric Rolls** → rolls **014–018**.

> "Then the extra fabric comes back: 82 kilos, challan 21104, a new lot. Five rolls, and they also
> carry on, 014 to 018."

**7 · Final balance** — **GFP/2026/0012** → tab **Challans**: Yarn Sent **347.79**, Fabric Expected
**332.09**, Fabric Received **332.09**, **Balance 0.00**. 12 rows, all Done.

> "And the final picture. Yarn sent 347 kilos, fabric expected 332, received 332, balance zero. Twelve
> challans, all done."

**8 · All four trips** — **GP/2026/0015 → Yarn Allotted to Knitter**: **4 allotments, 18 bags, 347.78 kg**.

> "Four trips to the knitter, 18 bags in total."

**Outro — stop the recording after this**

> "So that is everything: the order, the yarn in parts, the knitter, the fabric in parts, the summary,
> and the order update with only the extra raised. If anything is still not clear, or if I missed
> something, please tell me and I will explain it. Thank you."

---

## Questions and answers

All six in one place, for when they ask again.

| Q | Question | Answer | Video |
|---|---|---|---|
| 1 | After we update the sales order, how do we buy the remaining yarn? | Change the order → **Create New Revision** → the Garment Plan shows the shortage in a blue bar → **Buy Extra Yarn**. One new purchase order for the difference only; earlier ones are not touched. **Knit Extra Fabric** does the same for the knitter. | 7 |
| 2 | Can the challan be changed after the receipt is done? | No. Once a receipt, delivery or internal transfer is Done, Challan No. and Challan Date are read-only. If the challan was left empty, it can be typed once and then locks. | 2 |
| 3 | What is Delivery to Knitter, and why did it show Warehouse In/Out? | The allotment (GYA) is the record of which yarn and bags go. Delivery to Knitter (WH/RES) is the stock transfer that moves the yarn; validating it issues the yarn. It fills itself and lists only that knitter's transfers. It is empty until **Start Knitting** is pressed, because the transfer does not exist before that. | 3 |
| 4 | Why do the dates not show on the yarn lines and T&A? | They do now. Procurement date and deadline go to every yarn line and to T&A *Yarn Procurement*; fabric production and completion dates go to T&A *Knitting*. | 1 |
| 5 | We issued part of the yarn, the allotment showed the full value, and the second showed zero. | Fixed. The allotment takes the weight of the bags ticked, so each issue shows its own yarn and expected fabric. Your existing allotments are corrected by the upgrade (250 kg and 717.58 kg). | 4 |
| 6 | How does the garment update button work? It did not change the yarn. | It is **Create New Revision**. It failed because of a bug: a fabric that is one product for all colours was counted for the last colour only. Fixed; your existing plans are corrected by the upgrade. | 7 |

**Other questions they may ask**

| Question | Answer |
|---|---|
| Can we add a new product after the order is confirmed? | Yes. Add the line on the sales order, save, Create New Revision. The plan adds its dyeing line and yarn (video 7). |
| Does a revision change what we already bought or sent? | No. Purchase orders, receipts, bags, allotments, transfers and rolls stay as they are. Only the requirement changes, and the extra is raised separately. |
| Why is *Bags Balance* negative? | It is bags received minus bags needed. Negative means bags are still to come. |
| Why is the Quantity on the knitter transfer less than what I received? | The store's stock is shared with other orders, so the system suggests only what it finds free. Type the quantity you are sending. |
| Why does a new allotment already show Actual Fabric and a Variance? | Fabric received so far is shared between all the allotments by the yarn each carried. It settles when the rest of the fabric comes back. |
| Can we enter the lot in the Details window instead of Lot No.? | Yes, that is the standard Odoo way and it still works. Lot No. on the receipt is a shortcut for the usual case, one lot per delivery. It only fills lines that have no lot, so a lot typed in Details is kept. |
| What if one delivery has several fabrics or several lots? | Type the quantity on each line. If they are all one lot, Lot No. on the receipt covers them all. If the lots differ, open **Details** on each line and add one row per lot with its quantity. Rolls are then registered per lot. |
| What if a colour is removed from the order? | Set its quantity to 0 and create a revision. Its dyeing line is removed; nothing already bought is cancelled. |
| Is yarn bought for one order used for another? | No. Yarn received for an order and not yet sent to its knitter is kept for that order. |
| We pushed the update but nothing changed. | The module must also be **upgraded** on the server (Apps → the module → Upgrade). A push alone does not apply it. |

---

## If something goes wrong

| You see | Do |
|---|---|
| A number one higher than the script | Something else was created first. Carry on with the number on screen. |
| The Quantity on a WH/RES transfer is not what the script says | Press **Check Availability** (top left). If it still differs, click the Quantity cell and type the number from the script. |
| The Quantity on a fabric receipt does not open when clicked | Press **Ctrl + Shift + R** and click the number again. Still locked: click **Details**, change the quantity there to the number from the script, and save. |
| "Quality checks" asked before Validate | Tell me — they were switched off for this database. |
| **Delivery to Knitter** is empty on a new allotment | **Start Knitting** was not pressed yet. Press it, then Allocate Yarn again. |
| **Select Bags** shows no buttons | You are on the plain bag list. Go back to the allotment and press Select Bags. |
| "No bag is ticked" | Tick the box at the left of the row first. |
| The grid does not open when adding the product (video 7) | Choose the product line **Polo Shirt PS-101 (Black, M)** directly and type quantity 100. |
| "This challan number is already recorded against this partner" | That number was used before for this vendor. Use the next one. |
| Create New Revision not shown | Save the sales order first. |
