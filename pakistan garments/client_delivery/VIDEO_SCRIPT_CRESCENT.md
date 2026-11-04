# Video script — full flow from the start

One order, every step done live: yarn arrives in two parts, bags go to the knitter on the same challan,
fabric comes back in two lots with rolls, then the buyer increases the order and only the extra is
raised. Each step says **where to click**, **what to type**, **what you will see** and **what to say**.

| | |
|---|---|
| Length | about 15 minutes |
| Address | `http://localhost:8170` · login `admin` / `admin` |
| Database | `garment_video` — company **Crescent Knit Apparel Ltd** |
| Order used live | **S00009** — Berlin Fashion GmbH — 480 Polo Shirts, Black (ref BF-PL-610) |
| Garment Plan | **GP/2026/0011** · Yarn & Fabric Plan **GFP/2026/0009** |

---

## Read this first

**What the client asked for:** a video of yarn received in parts from the vendor, sent to the knitter in
bags, and fabric received in parts with rolls registered, all from the start. And: when we revise the
order, only the extra yarn and fabric should be raised.

**Prepared for you, so nothing is typed that does not matter:**

| Prepared | Why |
|---|---|
| S00009 is confirmed, its plan made, yarn purchase **P00022** confirmed (Cotton 198.55 kg, Spandex 10.46 kg) | The video starts at the first delivery from the spinner |
| Plan dates typed on GFP/2026/0009 (yarn 14–17 Oct, knitting 18–31 Oct) | They already show on the yarn lines and in T&A |
| Quality checks on receipts are switched off in this database | Otherwise each receipt asks for a quality check first |
| Grey fabric is tracked by lot | Fabric comes back lot-wise |

**Rules while recording**

- Do not create any other record first. The numbers below (WH/IN/00026, P00023 …) are the next free
  numbers. If one is higher on your screen, carry on with the number you see.
- If a purchase order shows a **Confirm Order** button, press it. If it already says *Purchase Order*,
  do nothing.
- For a second take, tell me and I reset the database in 1 minute.

---

## Every number on one page

| What | Number | Detail |
|---|---|---|
| Yarn purchase | **P00022** | Premier Yarn Traders — Cotton 198.55 + Spandex 10.46 |
| Yarn delivery 1 | **WH/IN/00026** | Challan **72001** — Cotton 100 + Spandex 10.46 → **7 bags** |
| Yarn delivery 2 | **WH/IN/00027** | Challan **72002** — Cotton 98.55 → **4 bags (005–008)** |
| Knitting order | **P00023** | Knit Line Mills — Grey Pique 199.58 kg |
| Allotment 1 | **GYA/2026/0010** | 7 bags, 110.46 kg, challan 72001 |
| Yarn to knitter 1 | **WH/RES/00014** | Challan **72001** (same) — Cotton 100 + Spandex 10.46 |
| Allotment 2 | **GYA/2026/0011** | 4 bags, 98.55 kg, challan 72002 |
| Yarn to knitter 2 | **WH/RES/00015** | Challan **72002** (same) — Cotton 98.55 |
| Fabric back 1 | **WH/IN/00028** | Challan **21001**, lot **KLM-3001** — 100 kg → **rolls 001–005** |
| Fabric back 2 | **WH/IN/00029** | Challan **21002**, lot **KLM-3002** — 99.58 kg → **rolls 006–010** |
| Revision | **GP/2026/0014** | Black M 240 → 300 (order 480 → 540) |
| Extra yarn | **P00024** | Cotton **24.65** + Spandex **1.30** only |
| Extra fabric | **P00025** | Grey Pique **24.78 kg** only |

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

## OPENING (20 seconds)

> "This is one order from start to finish, exactly as it happens in the factory. The yarn comes from
> the spinner in two parts. Each part is registered in bags and goes to the knitter on the same challan
> number. The fabric comes back in two lots, roll by roll. At the end the buyer increases the order, and
> you will see that only the extra yarn and fabric are raised."

---

## PART 1 — The order and its yarn (1 minute)

1. **Garments → Planning → Garment Plans** → click **GP/2026/0011** (Berlin Fashion GmbH).
2. Point at the order lines: Black **S 120, M 240, L 120** = **480 pcs**.
3. Tab **Yarn & Grey Fabric**. Scroll to **Yarn needed for these fabrics**:

| Yarn | Required KG | Bags |
|---|---|---|
| Cotton 30/1 Combed | 195.45 | 8 |
| Spandex 40D | 10.29 | 3 |

> "480 polo shirts. The system worked out the grey fabric, 199.57 kilos, and the yarn: 195 kilos of
> cotton, 8 bags, and 10 kilos of spandex."

4. Click **GFP/2026/0009** → tab **Yarn Lines**. Point at **Procurement Date 14 Oct** and **Deadline
   17 Oct** on both lines, and **Ordered 198.55 / 10.46**.

> "The dates I typed on the plan are on every yarn line, and in the T&A. The yarn is already ordered:
> purchase order P00022 to Premier Yarn Traders."

---

## PART 2 — Yarn delivery 1: only part arrives (2 minutes)

> "The spinner's first truck brings 4 bags of cotton, 100 kilos, and all the spandex, on challan 72001."

1. Click **Purchases** (top right) → **P00022** → **Receive** (top left). Receipt **WH/IN/00026** opens.
2. Tab **Operations**: click the **Quantity** of **Cotton 30/1 Combed** (198.55) and type **100**.
   Leave Spandex at 10.46.
3. **Challan No.**: type **72001**. **Challan Date**: pick **14 Oct 2026**.
4. Press **Validate** → the box **Create Backorder?** → press **Create Backorder**.

> "I type only what came. The 98.55 kilos that did not come stay open as a backorder."

5. Press **Register Yarn Bags**. Message: *7 bags added for challan 72001.*
6. Click **Yarn Bags** (top right):

| Yarn | Bag No. | Challan | Standard KG | Status |
|---|---|---|---|---|
| Cotton 30/1 Combed | 001–004 | 72001 | 25.00 each | In Store |
| Spandex 40D | 001, 002, 003 | 72001 | 5.00, 5.00, 0.46 | In Store |

> "Bags only for what arrived, each carrying challan 72001. The store can type the real weight of each
> bag here; the difference is the claim to the spinner."

7. Go back to **WH/IN/00026** and point at **Challan No.**: it is now grey.

> "And the receipt is done, so its challan number and date are locked. Nobody can change them later."

---

## PART 3 — Send those bags to the knitter, on the same challan (3 minutes)

### 3a · The knitting order

1. Go to **GFP/2026/0009** (Garments → Planning → Garment Plans → GP/2026/0011 → Yarn & Grey Fabric).
2. Press **Generate Fabric BOM**, then **Start Knitting**. Message: *purchase order P00023 to Knit Line Mills.*
3. **Purchases** → **P00023** → press **Confirm Order** if it shows. Grey Pique **199.58 kg**.

> "The knitting order to Knit Line Mills. Confirming it creates the transfer that will carry our yarn."

### 3b · The allotment: which yarn and which bags go

4. Back on **GFP/2026/0009** → press **Allocate Yarn**. Allotment **GYA/2026/0010** opens.
5. Point at **Delivery to Knitter: WH/RES/00014**, already filled.

> "Delivery to Knitter is the stock transfer that physically takes the yarn to the knitter. It fills
> itself with the open transfer for this knitter."

6. Tab **Yarn**:

| Yarn | Required | Already Issued | Allocated KG | Remaining |
|---|---|---|---|---|
| Cotton | 198.55 | 0.00 | 198.55 → type **100** | **98.55** |
| Spandex | 10.46 | 0.00 | 10.46 (leave) | 0.00 |

> "Required, already issued, this trip, and what remains. 100 kilos of cotton go now; 98.55 remain."

7. Press **Select Bags**. Tick the box at the very top of the list (all 7 rows) → press **Issue to this
   Allocation**. Message: *7 bags attached to GYA/2026/0010, 110.46 kg.* Status → **Issued to Knitting**.
8. Click **GYA/2026/0010** in the breadcrumb → press **Issue to Knitter**.

### 3c · The transfer that moves the yarn

9. Click the arrow next to **WH/RES/00014**.
10. **Quantity**: Cotton — type **100**. Spandex — **10.46**.
11. **From Receipt**: choose **WH/IN/00026**. **Challan No.** fills itself with **72001**.

> "I do not type a new challan. I pick the receipt the yarn came on, and the same number, 72001,
> follows the yarn from the spinner to the knitter."

12. **Challan Date** 14 Oct → **Validate** → **Create Backorder**.

> "100 kilos of cotton and the spandex have gone. 98.55 kilos wait for the second delivery."

---

## PART 4 — Yarn delivery 2 and the second trip (2½ minutes)

> "Three days later the rest of the cotton comes, on a different paper: challan 72002."

1. **GP/2026/0011 → Transfers** → click **WH/IN/00027** (challan blank, 98.55 kg).

> "The rest is waiting here, and its challan is blank on purpose. It must not copy the first one."

2. **Challan No.** **72002**, **Challan Date** 17 Oct → **Validate**.
3. **Register Yarn Bags** → *4 bags added for challan 72002.* → **Yarn Bags**: bags **005, 006, 007**
   (25 kg) and **008 (23.55 kg)**.

> "The numbers carry on from 005. The last bag is a part bag, and it is kept as that."

4. **GFP/2026/0009** → **Allocate Yarn** → **GYA/2026/0011**, Delivery to Knitter **WH/RES/00015**.
5. Tab **Yarn**: Cotton — Required 198.55, **Already Issued 100.00**, Allocated **98.55**, Remaining
   **0.00**. Spandex — Already Issued 10.46, Allocated 0, Remaining 0.

> "The system already knows 100 kilos went on the first trip, so it proposes only the 98.55 that
> remain. Nothing is left to send after this."

6. **Select Bags** → tick bags **005 to 008** (the bright rows) → **Issue to this Allocation** →
   *4 bags attached, 98.55 kg.* → breadcrumb **GYA/2026/0011** → **Issue to Knitter**.
7. Open **WH/RES/00015** → Cotton Quantity **98.55** → **From Receipt WH/IN/00027** → challan **72002**
   → **Validate**.
8. **GP/2026/0011** → tab **Yarn Allotted to Knitter**: **2 allotments, 11 bags, 209.01 kg**.

> "Total yarn issued to the knitter for this order: 11 bags, 209 kilos, on two challans."

---

## PART 5 — Fabric back in parts, lot-wise, rolls registered (2½ minutes)

> "The knitter sends the first fabric: 100 kilos, challan 21001, lot KLM-3001."

1. **GP/2026/0011 → Transfers** → **WH/IN/00028** (from Knit Line Mills, 199.58 kg).
2. **Quantity** → type **100**. **Challan No.** **21001**. **Challan Date** 25 Oct.
   **Lot No.** **KLM-3001** (just below the date).

> "The lot number is typed once, here, next to the challan."

3. **Validate** → **Create Backorder**. Press **Register Fabric Rolls** → *5 rolls added for challan 21001.*
4. **Fabric Rolls**: rolls **001–005**, 20 kg each, lot KLM-3001, challan 21001.

> "Rolls only for the 100 kilos that came, each with its lot and challan. The inspector records GSM,
> width and shade on each roll here, and passes it or holds it."

### The balance

5. **GFP/2026/0009** → tab **Challans**:

| | |
|---|---|
| Yarn Sent to Knitter | **209.01 kg** |
| Fabric Expected | **199.58 kg** |
| Fabric Received | **100.00 kg** |
| **Balance** | **99.58 kg** (still at the knitter) |

Below: 6 rows — 72001 in, 72002 in, 21001 in, 72001 out, 72002 out, and the fabric still to come.

6. **GP/2026/0011 → Yarn Allotted to Knitter**: **Actual Fabric** filled by itself — GYA/2026/0010
   **52.84**, GYA/2026/0011 **47.15**.

> "Actual Fabric fills itself from the knitter's receipt. Nobody types it."

### The rest of the fabric

7. **Transfers** → **WH/IN/00029** (99.58 kg) → Challan **21002**, date 1 Nov, Lot **KLM-3002** →
   **Validate** → **Register Fabric Rolls** → rolls **006–010** (last one 19.58 kg).
8. **Challans** tab: Received **199.58**, **Balance 0.00**.

> "Everything is back. 11 bags out, 10 rolls in, two lots, and every one traceable to its challan."

---

## PART 6 — The buyer increases the order: only the extra (3 minutes)

> "Now the question you asked. After all this, the buyer increases the order. What happens?"

1. **Sales → Orders → S00009** → line **Black, M**: **240 → 300** → **Save** (cloud icon).
2. A yellow bar shows *Polo Shirt PS-101 (Black, M): 240 → 300 pcs* and the button
   **Create New Revision** → press it.
3. **Garment Plan** button → **GP/2026/0014**, revision 1. In the chatter:

| | |
|---|---|
| Order | 480 → 540 pcs |
| Grey Pique 220 GSM | 199.57 → 224.35 kg |
| Cotton 30/1 Combed | 195.45 → 223.17 kg (8 → 9 bags) |
| Spandex 40D | 10.29 → 11.75 kg |

4. A blue bar: *The revision needs more yarn than was bought* — **Cotton 24.65 kg**, **Spandex 1.30 kg**.
5. Press **Buy Extra Yarn** (top). Message: *P00024 for the extra yarn only.*
6. **Purchases**: **P00024** = Cotton **24.65** + Spandex **1.30**. **P00022** still 198.55 + 10.46.

> "A new purchase order for the difference only. The first one is exactly as it was."

7. **Yarn & Grey Fabric** → **GFP/2026/0009** → press **Knit Extra Fabric** →
   *P00025 to Knit Line Mills for the extra 24.78 kg only.*
8. **Purchases** → **P00025** (Confirm Order if shown) = Grey Pique **24.78 kg**. **P00023** still 199.58,
   all received.
9. **GP/2026/0014 → Yarn Allotted to Knitter**: both earlier allotments are still here.
10. **Transfers**: the old ones all **Done** with their challans, and three new open ones — **WH/IN/00030**
    (extra yarn in), **WH/IN/00031** (extra fabric in), and the transfer for the extra yarn to the knitter.

> "So the answer is yes. What was bought, received and sent stays as it is, with its challans, bags and
> rolls. The revision raised only the extra yarn and the extra fabric, and they follow the same steps
> you just saw."

---

## OPTIONAL — other orders already in the database (1 minute)

| Order | Shows |
|---|---|
| **S00005** Nordic Apparel AB (GP/2026/0005) | The same full flow, finished: 13 bags, 13 rolls, two lots |
| **S00006** Berlin Fashion GmbH (GP/2026/0007) | An increase after everything was done, extra yarn and fabric received too |
| **S00007** Tokyo Street Co (GP/2026/0009) | A colour added and another cut, second spinner (Al-Noor) and knitter (Prime Knitwear) |

---

## CLOSING (20 seconds)

> "That is the whole flow: yarn received in parts with bags per challan, bags issued to the knitter on
> the same challan, fabric received in parts with rolls and lots, the balance at the knitter on one
> screen, and a revision that raises only the extra. Thank you."

---

## If something goes wrong

| You see | Do |
|---|---|
| A number one higher than the script | Something else was created first. Carry on with the number on screen. |
| The Quantity on WH/RES shows less than 100 (e.g. 56.17) | The store's stock is shared with other orders. Type **100**. |
| "Quality checks" asked before Validate | Tell me — they were switched off for this database. |
| **Select Bags** shows no buttons | You are on the plain bag list. Go back to the allotment and press Select Bags. |
| "No bag is ticked" | Tick the box at the left of the row first. |
| "This challan number is already recorded against this partner" | That number was used before for this vendor. Use the next one. |
| Create New Revision not shown | Save the sales order first. |
