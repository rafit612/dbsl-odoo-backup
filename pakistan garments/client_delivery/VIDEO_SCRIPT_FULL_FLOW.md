# Video script — yarn in parts, bags, knitter, fabric in parts, rolls, revision

One order, from the first click to the last. Every step says **where to click**, **what to type**,
**what you will see** and **what to say**. Follow it top to bottom; nothing needs to be searched for.

| | |
|---|---|
| Length | about 15 minutes |
| Database | `garment_demo` at `http://localhost:8170` |
| Module version | 19.0.3.45.0 |
| Order used | **S00077** — Nordic Apparel AB — 600 Polo Shirts, Navy |

---

## Read this first

### What the client asked for (11 October)

1. A special video for **yarn received in parts from the vendor, sent to the knitter in bags, and
   fabric received in parts with rolls registered**. Their words: *"Do it all from start. Follow all
   register challan, bags, rolls."*
2. A question: *if we revise the garment order, will only the extra yarn and fabric be raised, not
   what is already purchased and sent to the knitter?* You answered **yes** and promised to show it.

So this video has two halves: Parts 1 to 8 are the full flow from the start, Part 9 is the revision.

### What I prepared in the database, so you don't have to

| Prepared | Why |
|---|---|
| Quotation **S00077** is saved as a draft: Nordic Apparel AB, Polo Shirt PS-101 Navy, S 150 / M 300 / L 150 | You open it and press **Confirm**. Typing product lines on camera is slow and adds nothing. |
| Free stock of both yarns is **0** | So **Check Stock** says "buy everything" and the numbers are clean. |
| The three quality checks on receipts are **switched off in this database** | Otherwise every receipt asks for a quality check before it validates. That is a different feature and would double the clicks. |
| Grey fabric is tracked **by lot** | Requirement 6: fabric comes lot-wise. |

### Three things that are new since the last video

Say these when you reach them; they are marked **NEW** in the steps.

1. **Lot No.** on the fabric receipt — typed once at the top, next to Challan No. No need to open each line.
2. **Create RFQs** after a revision buys **only the extra yarn**. A new column, **Still to Order**, shows it.
3. **Knit Extra Fabric** — a new button that sends the knitter an order for **only the extra fabric**.

### Rules while recording

- **Do not create any other record** in this database before or during the recording. The document
  numbers below (P00106, WH/IN/00164 …) are the next free numbers. If you create something else
  first, your numbers will be one higher than this script. The steps still work; just read the
  number from your screen.
- If a purchase order shows a **Confirm Order** button, press it. If its status already says
  **Purchase Order**, it is confirmed; do nothing.
- Dates: where the script says a date, pick it in the calendar. Any date works; the script uses
  12, 15 and 25 October and 2 November 2026.
- A second take needs the database reset. Tell me and I will reset it (2 minutes).

---

## All the numbers on one page

Keep this page open on your phone or a second screen.

| What | Value |
|---|---|
| Customer | Nordic Apparel AB |
| Customer reference | PO-NORDIC-2026-21 |
| Sales order | **S00077** — 600 pcs (S 150, M 300, L 150) |
| Garment plan | **GP/2026/0135** |
| Yarn & Fabric Plan | **GFP/2026/0086** |
| Grey fabric | Grey Pique 220 GSM — **249.46 kg** needed |
| Yarn 1 | Cotton 30/1 Combed — 244.31 kg — **10 bags** of 25 kg |
| Yarn 2 | Spandex 40D — 12.86 kg — **3 bags** of 5 kg |
| Yarn vendor | Premier Yarn Traders |
| Knitter | Knit Line Mills |

| Document | Number | What it is |
|---|---|---|
| Yarn purchase order | **P00106** | Cotton 248.18 kg + Spandex 13.08 kg |
| Yarn receipt 1 | **WH/IN/00164** | Challan **61001** — Cotton 125.00 + Spandex 13.08 → **8 bags** |
| Yarn receipt 2 | **WH/IN/00165** | Challan **61002** — Cotton 123.18 → **5 bags** |
| Knitting purchase order | **P00107** | Grey Pique 249.47 kg |
| Yarn to knitter 1 | **WH/RES/00052** | Challan **61001** (same number) — 138.08 kg |
| Yarn to knitter 2 | **WH/RES/00053** | Challan **61002** (same number) — 123.18 kg |
| Allotment 1 | **GYA/2026/0023** | 8 bags |
| Allotment 2 | **GYA/2026/0024** | 5 bags |
| Fabric receipt 1 | **WH/IN/00166** | Challan **10201**, lot **KLM-1401** — 120.00 kg → **6 rolls** |
| Fabric receipt 2 | **WH/IN/00167** | Challan **10202**, lot **KLM-1402** — 129.47 kg → **7 rolls** |
| Revision plan | **GP/2026/0136** | Order 600 → 700 pcs |
| Extra yarn purchase | **P00108** | Cotton **41.09** + Spandex **2.16** only |
| Extra knitting purchase | **P00109** | Grey Pique **41.31 kg** only |

---

## Before you press record

1. Open a terminal and start the database and the server (skip if they are already running):

```
bash /home/odoo-dbsl/Downloads/odoo/pg-start.sh

cd /home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-19.0+e.20260626
../venv/bin/python -m odoo -c ../odoo.conf -d garment_demo \
  --db_port=5433 --db-filter=garment_demo \
  --addons-path="/home/odoo-dbsl/Downloads/odoo/pakistan garments/addons,./odoo/addons" \
  --data-dir=../data-dir --http-port=8170
```

2. Browser: `http://localhost:8170` → log in as **admin**.
3. Press **Ctrl + Shift + R** once (loads the newest screens).
4. Browser zoom **110%**, bookmarks bar hidden.
5. Close every other tab.

---

## OPENING (20 seconds)

Screen: the Odoo home screen with the app icons.

> "This video is one order from start to finish. Yarn arrives from the vendor in two parts. Each part
> is registered in bags and sent to the knitter on the same challan number. Fabric comes back in two
> parts, lot-wise, and each part is registered roll by roll. At the end I revise the order, and you
> will see that only the extra yarn and fabric are raised."

---

## PART 1 — Confirm the order, the plan is made (1 minute)

1. Click the **Sales** app icon.
2. The list shows **Quotations**. Click the row **S00077** (Nordic Apparel AB).
3. Point at the three lines: Polo Shirt PS-101 (Navy, S) **150**, (Navy, M) **300**, (Navy, L) **150**.

> "A customer order: 600 polo shirts, navy, three sizes."

4. Press **Confirm** (top left, purple button).
5. A new button appears at the top right of the order: **Garment Plan**. Click it.

**You will see:** the garment plan **GP/2026/0135**, status **Running**.

> "Confirming the order created the garment plan by itself. Nothing was typed."

6. Press **Generate Stage Plans** (top left, purple).
7. Click the tab **Yarn & Grey Fabric**.

**You will see:** one row — **GFP/2026/0086**, Grey Pique 220 GSM, about **249.46 kg**. Scroll down a
little: under **Yarn needed for these fabrics** there are two rows.

| Yarn | Required KG | Bags |
|---|---|---|
| Cotton 30/1 Combed | 244.31 | 10 |
| Spandex 40D | 12.86 | 3 |

> "The system worked out the fabric and the yarn from the order: 249 kilos of grey fabric, which needs
> 244 kilos of cotton, that is 10 bags, and about 13 kilos of spandex, 3 bags."

---

## PART 2 — Buy the yarn (1½ minutes)

1. In the **Yarn & Grey Fabric** tab, click the row **GFP/2026/0086**. The Yarn & Fabric Plan opens.
2. Tick the box **Subcontract Knitting** (left side of the form).
3. A field **Knitter** appears below it. Click it and choose **Knit Line Mills**.

> "This fabric is knitted outside, by Knit Line Mills."

4. Look at the **Yarn Lines** tab: the **Vendor** column already says **Premier Yarn Traders** on both
   rows. Leave it.
5. Press **Check Stock** (top).

**You will see** a green message: *Cotton 30/1 Combed: required 244.31 kg, free stock 0.00 kg, buy
248.18 kg · Spandex 40D: required 12.86 kg, free stock 0.00 kg, buy 13.08 kg.*

> "No yarn in the store, so everything is bought. The quantity to buy is a little above the
> requirement, because the system rounds up so the knitter's order is never short."

6. Press **Submit**. Then press **Approve**.
7. Press **Create RFQs**.

**You will see:** a green message *RFQs created — P00106*.

8. Click the **Purchases** button (top right of the form, shopping-cart icon). Click **P00106**.
9. If there is a **Confirm Order** button, press it. The status must read **Purchase Order**.

**You will see:** vendor Premier Yarn Traders; Cotton 30/1 Combed **248.18**; Spandex 40D **13.08**.

> "One purchase order to the spinner: 248 kilos of cotton and 13 of spandex."

---

## PART 3 — Yarn delivery 1: only part arrives (2 minutes)

This is the first thing the client said was not clear. Go slowly.

> "The vendor does not send everything at once. The first truck brings 5 bags of cotton, 125 kilos,
> and all the spandex. It comes with challan number 61001."

1. On **P00106**, press **Receive** (top left). The receipt **WH/IN/00164** opens.
   *(Other way: Garments → Planning → Garment Plans → GP/2026/0135 → **Transfers** button → WH/IN/00164.)*
2. In the **Operations** tab there are two rows. The **Quantity** column already shows the full
   amounts (248.18 and 13.08).
3. Click the **Quantity** cell of **Cotton 30/1 Combed** and type **125**. Leave Spandex at 13.08.
4. Above the table, find **Challan No.** and type **61001**.
5. **Challan Date**: pick **12 October 2026**.

> "I type what actually came: 125 kilos of cotton, not 248. And the challan number written on the
> vendor's paper."

6. Press **Validate** (top left).
7. A box asks **Create Backorder?** Press **Create Backorder**.

> "The system asks what to do with the 123 kilos that did not come. Create Backorder means: keep it
> open, it is still coming."

**You will see:** status **Done**. A new button **Register Yarn Bags** appears at the top.

8. Press **Register Yarn Bags**.

**You will see** a green message: *8 bags added for challan 61001.* And a button **Yarn Bags — 8** at
the top right.

9. Click **Yarn Bags**.

| Yarn | Bag No. | Challan No. | Standard KG | Status |
|---|---|---|---|---|
| Cotton 30/1 Combed | 001 to 005 | 61001 | 25.00 each | In Store |
| Spandex 40D | 001, 002, 003 | 61001 | 5.00, 5.00, 3.08 | In Store |

> "8 bags, only for what came on this challan. Not 13 bags for the whole order. Each bag carries the
> challan number 61001. The storekeeper can type the real weight of each bag here, and the difference
> is the claim against the spinner."

---

## PART 4 — Send those bags to the knitter, same challan (3 minutes)

> "Now this yarn goes to the knitter. First the knitter needs an order."

### 4a · The knitting order

1. Go back to the plan: **Garments → Planning → Garment Plans → GP/2026/0135 → Yarn & Grey Fabric →
   GFP/2026/0086**.
2. Press **Generate Fabric BOM** (top). A green message says *Fabric BOM ready*.
3. Press **Start Knitting** (top, purple).

**You will see:** *Knitting started — purchase order P00107 to Knit Line Mills.*

4. Click **Purchases** (top right) → click **P00107**. If there is a **Confirm Order** button, press it.

**You will see:** Knit Line Mills, Grey Pique 220 GSM **249.47 kg**.

> "A knitting order to Knit Line Mills for 249 kilos of fabric. Confirming it creates the transfer
> that carries our yarn to them."

### 4b · Which bags go — the allotment

5. Go back to **GFP/2026/0086** (click it in the breadcrumb at the top left).
6. Press **Allocate Yarn** (top). The allotment **GYA/2026/0023** opens, status **Draft**.
7. In the **Yarn** tab, the Cotton row shows **Allocated 244.31**. Click that number and type
   **125**. Leave Spandex at 12.86.

> "The allotment says how much yarn this trip carries: 125 kilos of cotton, and the spandex."

8. In the field **Delivery to Knitter** (left side), click and choose **WH/RES/00052**.
9. Press **Select Bags** (top). A list opens: **Bags in store for GYA/2026/0023**, 8 rows, all
   **In Store**.
10. Tick the **small box at the very top left of the list** (in the header row). All 8 rows are ticked.
11. Press **Issue to this Allocation** (above the list).

**You will see** a green message: *Bags issued — 8 bags attached to GYA/2026/0023, 138.08 kg by
weight.* The Status column changes to **Issued to Knitting**.

> "The storekeeper does not type kilos. He ticks the bags that go on the truck and presses one
> button. 8 bags, 138 kilos."

12. Click **GYA/2026/0023** in the breadcrumb (top left).
13. Press **Issue to Knitter** (top, purple). Status becomes **Issued**.
14. Click the tab **Bags Issued**: **8 bags, 138.08 kg**. Point at **Challan No. 61001** on the left.

### 4c · The transfer that moves the yarn

15. Click **WH/RES/00052** in the **Delivery to Knitter** field (the small arrow next to it), or go
    **GP/2026/0135 → Transfers → WH/RES/00052**.

**You will see:** a transfer to **Knit Line Mills**. Cotton: Demand 248.18, **Quantity 125.00**.
Spandex: Demand 13.08, Quantity 13.08. The system already filled in what is in the store.

16. Check the Cotton **Quantity** is **125**. If it shows anything else, click it and type **125**.
17. Click the field **From Receipt** and choose **WH/IN/00164**.

**You will see:** **Challan No.** fills itself with **61001** and turns grey (it cannot be typed over).

> "This is the challan rule you asked for. I do not type a new number. I pick the receipt the yarn
> came in on, and the same challan number, 61001, follows the yarn to the knitter. One number, from
> the vendor's gate to the knitter's gate."

18. **Challan Date**: pick **12 October 2026**.
19. Press **Validate** → **Create Backorder**.

**You will see:** status **Done**.

> "125 kilos of cotton and the spandex have left for the knitter. The other 123 kilos stay open on a
> new transfer, waiting for the second delivery."

---

## PART 5 — Yarn delivery 2: the rest arrives (2 minutes)

> "A few days later the second truck comes with the remaining cotton. A different paper, so a
> different challan number: 61002."

1. **Garments → Planning → Garment Plans → GP/2026/0135 → Transfers** button.

**You will see** the list of this order's transfers. (The row **WH/OUT/00081** is the delivery to the
customer, made when the order was confirmed. Ignore it.) Point at **WH/IN/00165**: status **Ready**,
**Challan No. blank**.

> "The remaining delivery is waiting here, and its challan number is blank on purpose. It must not
> copy the first one."

2. Click **WH/IN/00165**. Cotton Quantity already shows **123.18**. Leave it.
3. **Challan No.**: type **61002**. **Challan Date**: **15 October 2026**.
4. Press **Validate**. No question this time, because everything has now arrived. Status **Done**.
5. Press **Register Yarn Bags**.

**You will see:** *5 bags added for challan 61002.*

6. Click **Yarn Bags**: bags **006, 007, 008, 009, 010**. Four of 25.00 kg, the last one **23.18 kg**.

> "5 more bags, and the numbers carry on from 006. Bag 006 is never confused with bag 001. The last
> bag is a part bag, 23 kilos, and the system keeps it as that."

### Send the second lot to the knitter

7. Go to **GP/2026/0135 → Yarn & Grey Fabric → GFP/2026/0086** → press **Allocate Yarn**.
   Allotment **GYA/2026/0024** opens.
8. **Yarn** tab: Cotton **Allocated** → type **123.18**. On the **Spandex** row, click the small
   **bin icon** at the right end of the row to delete it (all spandex went on the first trip).
9. **Delivery to Knitter**: choose **WH/RES/00053**.
10. Press **Select Bags**. The list shows 13 rows: 8 greyed (already issued) and **5 In Store**.
11. Tick the boxes of bags **006 to 010** only (the five bright rows).
12. Press **Issue to this Allocation**. Message: *5 bags attached to GYA/2026/0024, 123.18 kg.*
13. Breadcrumb → **GYA/2026/0024** → press **Issue to Knitter**.
14. Open **WH/RES/00053** (arrow next to Delivery to Knitter).
15. Cotton **Quantity**: type **123.18** if it is not already there.
16. **From Receipt**: choose **WH/IN/00165**. Challan No. fills with **61002**.
17. **Challan Date**: **15 October 2026**. Press **Validate**. Status **Done**.

> "Second trip: 5 bags, 123 kilos, on challan 61002. Each trip to the knitter has its own allotment,
> its own bags and its own challan number."

### Show the yarn side is complete

18. **GP/2026/0135 → Yarn Allotted to Knitter** tab.

**You will see:** two rows, GYA/2026/0023 and GYA/2026/0024. Total **13 bags, 261.04 kg**.

> "Total yarn issued to the knitter for this order: 13 bags, 261 kilos, on two challans."

---

## PART 6 — Fabric delivery 1: part of the fabric comes back (2 minutes)

This is the second thing the client said was not clear.

> "Now the knitter starts sending fabric. Not all of it: the first delivery is 120 kilos, on the
> knitter's challan 10201, lot number KLM-1401."

1. **GP/2026/0135 → Transfers** → click **WH/IN/00166** (from Knit Line Mills, Grey Pique 220 GSM).
2. **Quantity** shows 249.47. Click it and type **120**.
3. **Challan No.**: **10201**. **Challan Date**: **25 October 2026**.
4. **NEW — Lot No.**: type **KLM-1401** (the field is just below Challan Date).

> "Fabric comes lot-wise. The lot number is typed once, here, next to the challan."

5. Press **Validate** → **Create Backorder**. Status **Done**.
6. Press **Register Fabric Rolls**.

**You will see:** *6 rolls added for challan 10201.*

7. Click **Fabric Rolls** (top right).

| Roll No. | Lot | Challan No. | Net KG |
|---|---|---|---|
| 001 to 006 | KLM-1401 | 10201 | 20.000 each |

> "6 rolls, only for the 120 kilos that came. Every roll carries its lot and its challan. The
> inspector records GSM, width and shade on each roll here, and passes it or puts it on hold."

*(Optional, 15 seconds: on roll 001 type GSM **220**, Width **60**, and press the ✔ at the end of the row.)*

---

## PART 7 — The balance: what is still at the knitter (1 minute)

1. **GP/2026/0135 → Yarn & Grey Fabric → GFP/2026/0086 → Challans** tab.

| | |
|---|---|
| Yarn Sent to Knitter | **261.26 kg** |
| Fabric Expected | **249.47 kg** |
| Fabric Received | **120.00 kg** |
| **Balance** | **129.47 kg** (red) |

Below the figures: **6 rows**, one per delivery. Five have a challan — 61001 in, 61001 out, 61002 in,
61002 out, 10201 in. The sixth, **WH/IN/00167**, is the fabric still to come: open, challan blank.

> "One screen, both directions. Yarn sent to the knitter 261 kilos. Fabric expected 249, received
> 120, so 129 kilos are still at the knitter. And underneath, every delivery with its challan: yarn
> in, yarn out, fabric in. The last row is the fabric that has not come yet."

2. Go to **GP/2026/0135 → Yarn Allotted to Knitter** → click **GYA/2026/0023**.

**You will see:** **Actual Fabric 63.37** — filled by itself.

> "And Actual Fabric on the allotment fills itself from the receipt. Nobody types it. The 120 kilos
> are shared between the two allotments by the yarn each one carried."

---

## PART 8 — Fabric delivery 2: the rest (1 minute)

1. **GP/2026/0135 → Transfers** → click **WH/IN/00167**. Quantity shows **129.47**. Leave it.
2. **Challan No.**: **10202**. **Challan Date**: **2 November 2026**. **Lot No.**: **KLM-1402**.
3. Press **Validate**. Status **Done**.
4. Press **Register Fabric Rolls**. Message: *7 rolls added for challan 10202.*
5. Click **Fabric Rolls**: rolls **007 to 013**, lot **KLM-1402**. Six of 20 kg, the last **9.47 kg**.

> "Second fabric delivery: 7 rolls, a new lot, a new challan, and the roll numbers carry on from 007."

6. **GFP/2026/0086 → Challans** tab: Fabric Received **249.47**, Balance **0.00**. 6 rows below, all
   **Done**, all with a challan.

> "Everything is back. Balance zero. 13 bags went out, 13 rolls came back, and every one of them can
> be traced to its challan."

---

## PART 9 — Revision: only the extra is raised (3 minutes)

> "Now your question from yesterday. The customer increases the order after we have bought the yarn,
> sent it to the knitter and received the fabric. What happens?"

### 9a · Change the order

1. **Sales** app → **Orders → Orders** → click **S00077**.
2. On the line **Polo Shirt PS-101 (Navy, M)**, click the Quantity **300** and type **400**.
3. Press the **save icon** (small cloud at the top left, next to the order number).

**You will see:** a yellow bar: *Polo Shirt PS-101 (Navy, M): 300 → 400 pcs*, and a purple button
**Create New Revision**.

4. Press **Create New Revision**.
5. Click the **Garment Plan** button (top right). The plan is now **GP/2026/0136**, Revision 1.
6. Scroll to the message area at the bottom (or the right side). Point at the note:

| | |
|---|---|
| Order | 600 → 700 pcs |
| Grey Pique 220 GSM | 249.46 kg → 290.76 kg |
| Cotton 30/1 Combed | 244.31 kg → 289.24 kg (10 → 12 bags) |
| Spandex 40D | 12.86 kg → 15.22 kg (3 → 4 bags) |

> "100 more pieces. The plan recalculated: fabric from 249 to 290 kilos, cotton from 10 bags to 12."

### 9b · Only the extra yarn is bought — NEW

7. Tab **Yarn & Grey Fabric** → click **GFP/2026/0086** → tab **Yarn Lines**.

| Yarn | Required KG | Ordered | **Still to Order** |
|---|---|---|---|
| Cotton 30/1 Combed | 289.24 | 248.18 | **41.09** (red) |
| Spandex 40D | 15.22 | 13.08 | **2.16** (red) |

> "The requirement is the new total. Ordered is what we already bought. And Still to Order is the
> difference: 41 kilos of cotton, 2 of spandex. Only the extra."

8. Press **Create RFQs** (top).

**You will see:** *RFQs created — P00108.*

9. Click **Purchases** (top right). Four orders are listed. Click **P00108**: Cotton **41.09**,
   Spandex **2.16**. Go back and click **P00106**: still **248.18** and **13.08**.

> "A new purchase order for 41 kilos only. The first purchase order is exactly as it was."

### 9c · Only the extra fabric goes to the knitter — NEW

10. Back on **GFP/2026/0086**, press **Knit Extra Fabric** (top, purple).

**You will see:** *Knitting started — purchase order P00109 to Knit Line Mills for the extra 41.31 kg
only.*

11. **Purchases** → **P00109**: Grey Pique **41.31 kg**. Then **P00107**: still **249.47**, all received.

> "The same for fabric. The knitter gets a new order for 41 kilos. The first order, the yarn we sent
> and the fabric we received are not touched."

### 9d · Nothing old was changed

12. **GP/2026/0136 → Transfers**.

**You will see:** the six old transfers, all **Done**, each with its challan (61001, 61001, 61002,
61002, 10201, 10202). (WH/OUT/00081 is the customer delivery; ignore it.) And three new ones, open, challan blank: **WH/IN/00168** (extra yarn in),
**WH/RES/00054** (extra yarn to the knitter), **WH/IN/00169** (extra fabric in).

> "So the answer is yes. What was purchased, received and sent to the knitter stays as it is, with its
> challans, bags and rolls. The revision raised only the extra: one yarn purchase, one knitting order,
> and their transfers. They are handled exactly the way you just saw."

---

## CLOSING (20 seconds)

> "That is the full flow: yarn received in parts and registered in bags per challan, bags issued to
> the knitter on the same challan number, fabric received in parts and registered roll by roll with
> its lot, the balance at the knitter on one screen, and a revision that raises only the extra.
> Farhan can run the same steps on your server once it is updated. Thank you."

---

## If something goes wrong

| What you see | What to do |
|---|---|
| A document number is one higher than the script | Another record was created first. Keep going and read the number from your screen. |
| **Validate** shows "You still need to do the quality checks" | The quality checks came back on. Stop and tell me; I switch them off again (1 minute). |
| **Select Bags** list has no buttons above it | You are on the plain Bag Register. Go back to the allotment and press **Select Bags** again. |
| "No bag is ticked" | Tick the small box at the left of the row first, then press the button. |
| **From Receipt** list does not show the receipt | The receipt has no challan number yet. Open it and check Challan No. was typed and saved. |
| "This challan number is already used" | You typed a number already used for that vendor. Use the next one (61003, 10203). |
| **Lot No.** field is not on the receipt | It only shows on receipts of lot-tracked products (the fabric). Yarn receipts do not have it. |
| **Create RFQs** is not visible after the revision | Press **Ctrl + Shift + R** and reopen GFP/2026/0086. |
| Cotton Quantity on WH/RES/00052 is not 125 | Type 125. The system only suggests what it finds in store. |

---

## Message for Farhan (to run it on their server)

Send this only after the new version is on their server. It is not pushed yet.

> Hi Farhan, the module is updated to version 19.0.3.45.0. Please upgrade it, then follow the video
> on a new order:
> 1. Confirm a sales order, open its Garment Plan, press Generate Stage Plans.
> 2. On the Yarn & Fabric Plan: tick Subcontract Knitting, choose the knitter, Check Stock, Submit,
>    Approve, Create RFQs, confirm the purchase order.
> 3. Receive part of the yarn: type the quantity and the Challan No., Validate, Create Backorder,
>    then Register Yarn Bags.
> 4. Generate Fabric BOM, Start Knitting, confirm the knitting order. Allocate Yarn, Select Bags,
>    tick the bags, Issue. On the transfer to the knitter choose From Receipt, then Validate.
> 5. Receive the rest of the yarn the same way with its own challan.
> 6. Receive part of the fabric: quantity, Challan No., Lot No., Validate, Create Backorder, then
>    Register Fabric Rolls.
> 7. The Challans tab of the Yarn & Fabric Plan shows yarn sent, fabric received and the balance.
> 8. For a revision: change the sales order, press Create New Revision, then Create RFQs and Knit
>    Extra Fabric on the Yarn & Fabric Plan. Only the extra is raised.
> If quality checks are set up on receipts, each receipt asks for them before Validate.
