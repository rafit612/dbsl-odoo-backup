# Demo video script — six updating requirements

**Version 19.0.3.44.0** · about 18 minutes

Everything in **quotes** is what you say. Everything else is what you click.

Each requirement starts with a box saying **what was already in the module** and **what was added
now** — so the client hears plainly which parts they already had.

Two rules:
1. **Show the old problem before the fix.** Otherwise they see a screen, not a solution.
2. **Say the number out loud, then point at it.**

---

## Sticky note — three orders

**ORDER B · Requirement 1 only** (four revisions)

| | |
|---|---|
| Customer / their PO | **City Uniforms (local)** / **PO-UNIFORM-77** |
| Sales order | **S00074** · Garment Plan **GP/2026/0128** · Yarn & Fabric Plan **GFP/2026/0082** |
| Product | Polo Shirt PS-101 Navy — **M 240, L 120 = 360 pcs** |
| Start | fabric **153.91 kg** · Cotton 30/1 Combed **150.74 kg / 7 bags** |

**ORDER A · Requirements 2, 3, 4, 5, 6**

| | |
|---|---|
| Customer / their PO | **Nordic Apparel AB** / **PO-NORDIC-2026-14** |
| Sales order | **S00075** · Garment Plan **GP/2026/0133** · Yarn & Fabric Plan **GFP/2026/0083** |
| Product | Polo Shirt PS-101 Navy — **600 pcs** · fabric **Grey Pique 220 GSM** |
| Spinner / yarn PO | **Premier Yarn Traders** / **P00102** |
| Knitter | **Knit Line Mills** |
| Yarn delivery 1 | **WH/IN/00154** · challan **59002** · 125.00 kg cotton + spandex · **8 bags registered** |
| Yarn delivery 2 | **WH/IN/00155** · challan **59003** · 75.00 kg · **bags not registered — you press it live** |
| Yarn delivery 3 | **WH/IN/00156** · **challan blank** · 48.40 kg still to come |
| Allotment | **GYA/2026/0022** · allotted **257.17 kg** · **8 bags / 137.86 kg** issued |
| Yarn sent to knitter | **WH/RES/00044** · challan **59002** — **the same number as yarn delivery 1** · 137.86 kg |
| Yarn still to send | **WH/RES/00047** · challan blank until you pick its receipt · 123.47 kg |
| Fabric delivery 1 | **WH/IN/00157** · challan **9985** · lot **KLM-1315** · 70.00 kg · **4 rolls registered** |
| Fabric delivery 2 | **WH/IN/00158** · challan **9986** · lot **KLM-1316** · 50.00 kg · **rolls not registered — you press it live** |
| Still at knitter | **WH/IN/00159** · 129.47 kg |

**ORDER C · Requirement 5, many fabrics**

| | |
|---|---|
| Customer | **Berlin Fashion GmbH** |
| Sales order | **S00076** · Garment Plan **GP/2026/0134** |
| Product | Fleece Hoodie HD-303 Black — two fabrics |

---

## How to get to every record — start from the Garment Plan

You never need to search. **Garments → Planning → Garment Plans** → click the plan. Everything else in
the video is one or two clicks from there.

**For Order A, open GP/2026/0133. Then:**

| To reach | Click | It is |
|---|---|---|
| The sales order **S00075** | **Sales Order** button at the top of the plan | the buyer's order |
| The fabric plan **GFP/2026/0083** | **Yarn & Grey Fabric** tab → click the row | yarn, bags, rolls, challans for this fabric |
| The allotment **GYA/2026/0022** | **Yarn Allotted to Knitter** tab → click the row | yarn issued to the knitter |
| Any receipt or delivery (**WH/IN/00154**, **WH/IN/00155**, **WH/IN/00156**, **WH/RES/00044**, **WH/RES/00047**, **WH/IN/00157**, **WH/IN/00158**) | **Transfers** button at the top of the plan → click the one you want | all 600-piece order's transfers in one list |
| Bags of a receipt | open the receipt → **Yarn Bags** button | |
| Rolls of a receipt | open the receipt → **Fabric Rolls** button | |

**The same records also have their own menus**, if you prefer:

| Record | Menu |
|---|---|
| Garment Plans (GP/…) | **Garments → Planning → Garment Plans** |
| Yarn & Fabric Plans (GFP/…) | **Garments → Yarn → Yarn & Fabric Plans** |
| Allotments (GYA/…) | **Garments → Yarn → Yarn Allocation** |
| Bags | **Garments → Yarn → Yarn Bag Register** |
| Rolls | **Garments → Knitting → Fabric Roll Register** |
| Transfers by challan number | **Garments → Planning → Challan Register** |
| Sales orders (S…) | **Sales → Orders** |
| Receipts and deliveries (WH/IN/…, WH/RES/…) | **Inventory** → search the number |

**To go back** to the plan from anywhere, use the breadcrumb at the top left, or the browser's Back.

---

## Before recording

```
bash /home/odoo-dbsl/Downloads/odoo/pg-start.sh

cd /home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-19.0+e.20260626
../venv/bin/python -m odoo -c ../odoo.conf -d garment_demo \
  --db_port=5433 --db-filter=garment_demo \
  --addons-path="/home/odoo-dbsl/Downloads/odoo/pakistan garments/addons,./odoo/addons" \
  --data-dir=../data-dir --http-port=8170
```

`http://localhost:8170` → **Garments** · zoom **110%** · bookmarks bar hidden · **Ctrl+Shift+R** once

**There are only two live button presses in the whole video:** Register Yarn Bags on **WH/IN/00155**, and
Register Fabric Rolls on **WH/IN/00158**. Plus one selection you then **discard** (picking a receipt on
**WH/RES/00047**, to show the challan number filling in). Everything else is opening records. Nothing
to type.

For a second take, rebuild and regenerate this script (all numbers change together):
```
cd "/home/odoo-dbsl/Downloads/odoo/pakistan garments"
bash tools/shell.sh garment_demo < tools/seed_video_story.py
python3 tools/render_demo_script.py
```

---

## OPENING (30 sec)

> "You sent six updating requirements. All six are done. For each one I'll tell you honestly which
> part was already in the module and which part I added now — because some of what you asked for was
> already there, just not where you were looking. I'll go in your order, one to six."

---

## REQUIREMENT 1 — the revision recalculates, however the order changes (4 min)

| Already there | Added now |
|---|---|
| Create New Revision existed and moved purchase orders and stage plans onto the new revision. | The revision now **recalculates** yarn, fabric, dyeing and cutting by itself — up, down, a new colour, a removed colour. Generate Stage Plans **updates** instead of duplicating. Recalculate no longer skips purchased yarn lines. The **Sales Order itself now warns you** the moment it changes and offers **Create New Revision** right there. The **chatter records what each revision changed**, and every later revision **keeps the earlier ones** — nothing is overwritten. |

**Order B · S00074 · GP/2026/0128**

> "You wrote that you pressed Create New Revision, the order went from 48 to 84 pieces, and the yarn
> requirement stayed at the 48-piece figure. You were right, and the fault was mine. And a buyer
> doesn't only increase — they cut a size, add a colour, drop a colour. So I'll do all four."

**Garments → Planning → Garment Plans** → open **GP/2026/0128** → **Yarn & Grey Fabric** tab.

- **Top list** (the fabric plan): **Fabric Requirement 153.91** · **Yarn Required** = cotton +
  spandex added together.
- **Scroll down a little** to the heading **YARN NEEDED FOR THESE FABRICS**. It sits just below the edge
  of the screen — scroll **before** you start talking. You will see:

| Yarn | Share (%) | Required KG | Bags | Bags Balance |
|---|---|---|---|---|
| Cotton 30/1 Combed | 95 | **150.74** | **7** | −7 (red) |
| Spandex 40D | 5 | **7.93** | **2** | −2 (red) |

> **The red numbers are not an error — don't point at them.** This order's yarn is on order but none
> has arrived yet, so every bag is still owed. Received yarn and balances are shown later, on Order A.

> "360 pieces. Fabric 153.91 kilos. And the yarn, right here on the order: cotton
> 150.74 kilos, 7 bags — spandex 7.93 kilos, 2 bags."

### 1 of 4 — INCREASE

1. On **GP/2026/0128** press the **Sales Order** button at the top → it opens **S00074** → change size
   **M: 240 → 480**. **Stop and look** — before you even
   save, a yellow banner appears at the top of the order:

   > **This order no longer matches its garment plan.** Press Create New Revision so the yarn, fabric,
   > dyeing and cutting follow the new quantities.
   > Polo Shirt PS-101 (Navy, M): 240 → 480 pcs
   > Total: 360 → 600 pcs

   …and a **Create New Revision** button appears in the order's header.

> "I've only changed the quantity — and the order already knows its plan is out of date. It tells me
> which line changed, and it gives me the button right here, where I made the change. It only does
> this when a plan already exists and the order really is different."

2. Press **Create New Revision** on the **sales order**. It opens the new revision. Go to **Yarn & Grey
   Fabric** → **scroll down** to **Yarn needed for these fabrics**

| | Before | After |
|---|---|---|
| Pieces | 360 | **600** |
| Fabric | 153.91 kg | **253.04 kg** |
| Cotton | 150.74 kg / 7 bags | **247.83 kg / 10 bags** |
| Spandex | 7.93 kg / 2 bags | **13.04 kg / 3 bags** |

Scroll down to **YARN NEEDED FOR THESE FABRICS** on the new revision:

| Yarn | Required KG | Bags |
|---|---|---|
| Cotton 30/1 Combed | **247.83** | **10** |
| Spandex 40D | **13.04** | **3** |

> "600 pieces. Fabric 253.04. Cotton 247.83 — 10 bags, up from
> 7. Spandex 13.04 — 3 bags, up from 2. I didn't press a
> recalculate button. The revision did it."

3. **Point at the chatter on the right.** It now reads:

   > **Revision 1 replaces GP/2026/0128 — order 360 → 600 pcs.**
   > **Order changed** · Polo Shirt PS-101 (Navy, M): 240 → 480 pcs
   > **Requirement recalculated** · Grey Pique 220 GSM: 153.91 kg → 253.04 kg ·
   > Cotton 30/1 Combed: 150.74 kg → 247.83 kg (7 → 10 bags) ·
   > Spandex 40D: 7.93 kg → 13.04 kg (2 → 3 bags)
   > *Purchase orders already placed were not changed.*

> "And the chatter records exactly what changed — which line, the new total, the fabric, and every yarn
> with its bags. Months from now, when someone asks why the cotton went from 7 bags to
> 10, the answer is right here. The sales order's chatter has the same note, and so does the
> old plan, with a link to this revision."

4. **Show the arithmetic once, so they trust it:**

| Step | Working | Result |
|---|---|---|
| Grey fabric for 600 pcs | dyed fabric ÷ (1 − 8% dyeing loss) | **253.04 kg** |
| Yarn | grey ÷ (1 − 3% knitting loss), split 95% cotton / 5% spandex | |
| Cotton | | **247.83 kg** |
| Cotton bags | 247.83 ÷ 25 kg bag, **rounded up** | **10 bags** |

> "Dyeing loss, knitting loss, the yarn split and the bag size all come from your configuration — none
> of it is typed on the order. Change a loss percentage and every new revision follows it."

### 2 of 4 — DECREASE

5. Sales order **S00074** → size **L: 120 → 60** → the banner shows *(Navy, L): 120 → 60 pcs* →
   **Create New Revision**

| | Before | After |
|---|---|---|
| Pieces | 600 | **540** |
| Fabric | 253.04 kg | **225.65 kg** |
| Cotton | 247.83 kg / 10 bags | **221.00 kg / 9 bags** |
| Spandex | 13.04 kg / 3 bags | **11.63 kg / 3 bags** |

> "540 pieces, and it comes **down** — 225.65, 9 bags. It works both ways. If
> an order is cut and the old requirement stays, you over-buy."

**Now point at the chatter of this revision — it shows BOTH changes:**

   > **Revision 2 replaces … — order 600 → 540 pcs.** · (Navy, L): 120 → 60 pcs · cotton
   > 247.83 → 221.00 kg (10 → 9 bags)
   > **Revision 1 replaces GP/2026/0128 — order 360 → 600 pcs.** · (Navy, M): 240 → 480 pcs ·
   > cotton 150.74 → 247.83 kg (7 → 10 bags)

> "This is revision two, and it still shows revision one underneath. Each revision is a new plan, but
> the history travels with it — the increase is not overwritten by the decrease. Open the sales order
> and its chatter has the same history, in one place, for the life of the order."

### 3 of 4 — ADD a colour

6. Sales order → **add a line**: Polo PS-101 **Black / M**, qty **120** → the banner shows
   *(Black, M): new, 120 pcs* → **Create New Revision**

| | Before | After |
|---|---|---|
| Pieces | 540 | **660** |
| Fabric | 225.65 kg | **275.22 kg** |
| Cotton | 221.00 kg / 9 bags | **269.54 kg / 11 bags** |
| Spandex | 11.63 kg / 3 bags | **14.19 kg / 3 bags** |
| Dyeing lines | 1 (Navy) | **2 (Black + Navy)** |
| Cutting lines | 2 | **3** |

> "A colour the order never had. The revision creates the Black dyeing line and the Black cutting line
> by itself — 2 dyeing lines now, 3 cutting lines."

7. Open the **Dyeing** tab → show the new Black line — and the chatter says *Dyeing: … (Black) added*.

### 4 of 4 — REMOVE a colour

8. Sales order → **Black / M** quantity **0** → the banner shows *(Black, M): 120 → 0 pcs (dropped)* →
   **Create New Revision** — and the chatter now lists all four revisions.

| | Before | After |
|---|---|---|
| Pieces | 660 | **540** |
| Fabric | 275.22 kg | **225.65 kg** |
| Cotton | 269.54 kg / 11 bags | **221.00 kg / 9 bags** |
| Spandex | 14.19 kg / 3 bags | **11.63 kg / 3 bags** |

> "Back exactly where we were before Black was added — 225.65, 9 bags. To the kilo."

> "You'll notice the Black row is still there, at zero. That's deliberate. You dropped that colour,
> and the record shows you dropped it. It adds nothing to the requirement — but if it vanished, nobody
> could tell later whether Black was ever ordered."

9. **Own the mistakes from your message:**

> "Three things were wrong on my side. Recalculate from Yarn Composition skipped any yarn line already
> on a purchase order. Generate Stage Plans on a revision created a second fabric plan instead of
> updating the first. And my answer document, point 8, told you to press Generate Stage Plans to
> recalculate — that advice was wrong. All three are fixed, and the document is corrected."

10. Press **Purchases**

> "Through all four changes, the purchase orders already with the spinner are untouched. What you
> bought stays bought. Check Stock asks only for the difference."

---

## REQUIREMENT 2 — Actual Fabric fills itself from the knitter's receipt (2 min)

| Already there | Added now |
|---|---|
| The allotment, Expected Fabric and Variance existed. The fabric receipt already carried the Garment Plan. | **Actual Fabric now fills itself** from the knitter's receipts. Before, it was a hand-typed field — receiving the fabric changed nothing on the allotment. |

### Their question, answered

> *"Where should we record the Actual Fabric Received quantity/weight after the fabric is received from
> the Knitter? We need to compare the planned/required quantity with the actual quantity received."*

**The answer: you record it once — on the knitter's receipt — and nowhere else.**

| Step | Where | What you do |
|---|---|---|
| **1. Record the weight** | The knitter's receipt (Garment Plan → **Transfers** button → the receipt) | Type the kilos that arrived in **Quantity**, write the knitter's **Challan No.**, press **Validate** |
| **2. Roll by roll** (optional) | The same receipt → **Register Fabric Rolls** | Type each roll's **Net KG** |
| **3. That's all** | — | Nothing is typed on the Garment Plan or the allotment. They read the receipt. |

**Where you then SEE it, and compare planned with actual — all inside the Garment Plan:**

| On the Garment Plan | Planned / required | Actual received | Difference |
|---|---|---|---|
| **Yarn & Grey Fabric** tab — one row per fabric | Fabric Requirement **249.46 kg** | Fabric Received **120.00 kg** | Balance **129.47 kg** still to come |
| **Yarn Allotted to Knitter** tab — one row per allotment | Expected Fabric **245.60 kg** | Actual Fabric **120.00 kg** | Variance **-125.60 kg** |

- **Balance** answers *"how much fabric is the knitter still holding?"*
- **Variance** answers *"did the yarn I gave him produce the fabric it should have?"*
- With several fabrics, each has its own row, so each has its own received and balance.

> "Your question was: where do we record the actual fabric received? The answer is — on the knitter's
> receipt, once, when the fabric arrives. You don't record it anywhere on the plan. The plan reads the
> receipt. And the comparison you asked for is right here on the Garment Plan: required 249.46,
> received 120.00, balance 129.47. And on the allotment: expected 245.60,
> actual 120.00."

**Order A · GYA/2026/0022**

> "Your test: GP/2026/0080, Knit Line Mills, the allotment made itself, 7.05 kilos of fabric received —
> and Actual Fabric still said zero. Because Actual Fabric was a field somebody had to type. Every step
> you did was right; the module never read the receipt."

1. **Garments → Planning → Garment Plans** → open **GP/2026/0133** → **Yarn Allotted to Knitter** tab →
   click the row **GYA/2026/0022**. (Or: **Garments → Yarn → Yarn Allocation** → **GYA/2026/0022**.)

| Field | Value |
|---|---|
| Allotted | **257.17 kg** |
| Expected Fabric | **245.60 kg** |
| **Actual Fabric** | **120.00 kg** |
| Variance | **-125.60 kg** |

> "Nobody typed 120.00. Two fabric deliveries came back from Knit Line Mills — 70.00 and
> 50.00 — and this added them up by itself."

2. Back to **GP/2026/0133** → **Yarn & Grey Fabric** tab → click the row **GFP/2026/0083** → **Fabric Received:
   120.00 kg**

> "Same number, two screens, nothing typed in between."

3. **Say this, or they'll misread the minus:**

> "That -125.60 is not a loss. The rest of the fabric is still at the knitter. When it arrives,
> this closes."

4. > "If a figure ever needs correcting, type over it — your correction holds until more fabric
> arrives. And when you upgrade, your existing allotments are refreshed from their receipts too."

5. > "If one fabric goes to two knitters, each allotment gets only its own knitter's fabric. One
> knitter's delivery can never land on another's. I tested that specifically."

---

## REQUIREMENT 3 — Challan number everywhere, and in the reports (3 min)

| Already there | Added now |
|---|---|
| Nothing — there was no challan field anywhere. | **Challan No. and Challan Date** on every receipt and delivery. Yarn sent on to the knitter carries **the same challan number it arrived on** — pick the receipt under **From Receipt** and the number follows. Smart buttons, a **Challan Register**, a **Yarn Allotted to Knitter** tab on the Garment Plan, and the challan printed on the allotment, bag register and roll register. |

> "You asked for a challan number in three places — receipts from the yarn vendor, deliveries to the
> knitter, and yarn allotted to the knitter — and in the reports. I'll take them in that order."

### 3a · Inventory → Receipts from the yarn vendor
1. On **GP/2026/0133** press the **Transfers** button at the top → the list shows every receipt and delivery
   of this order → click **WH/IN/00154** → **Challan No. 59002**, **Challan Date**

> "Typed by hand, the way the storekeeper reads it off the paper. On a receipt it's the spinner's
> number. The date is the challan's date, not the day it was keyed in."

2. **Your own file corrected me — say this:**

> "I first made the challan number unique across the whole company. Then I read your Ellesse JOB-24
> register and found AA Grade numbering challans two, fifty-one, sixteen — while TATA was on
> one-three-five-six-four-eight-five. My rule would have refused your real paperwork on day one. So
> it's unique **per supplier**. Two spinners can both use 51. The same spinner's challan entered twice
> is still caught — that's the mistake that counts one delivery twice."

3. Point at the smart buttons: **Yarn Bags**, **Onward**

> "And what's connected to this challan — its bags, and where the yarn went next."

### 3b · Inventory → Deliveries to the knitter — **the same challan number**
4. Back to the **Transfers** list → click **WH/RES/00044** (yarn sent to Knit Line Mills)

| Field | Value |
|---|---|
| From Receipt | **WH/IN/00154** |
| **Challan No.** | **59002** — the same as the receipt |

> "This is the yarn going to the knitter. Look at the challan number: 59002. That is not a new
> number. It is the **same** challan the yarn arrived on from the spinner. One number follows the yarn
> — from the spinner, to us, to the knitter. That's what makes it a trace number."

5. **Show how it gets there — live, one selection.** Back to **Transfers** → click **WH/RES/00047**
   (the yarn still to send, 123.47 kg; its Challan No. is blank). In **From Receipt** choose
   **WH/IN/00155**. **Challan No. fills in by itself: 59003.** Then press **Discard** — don't save,
   it's only to show.

> "Here is the rest of the yarn, not sent yet. I don't type a challan number. I pick the receipt this
> yarn came in on — and the number comes with it: 59003. Nobody can mistype it, and nobody invents
> a second number for the same yarn."

6. **Garments → Planning → Challan Register** → search **59002**

> "And the trace: I search 59002 once, and I get two lines — the receipt from Premier Yarn Traders, and the
> delivery to Knit Line Mills. Same number, both steps."

### 3c · Garment Plan → Yarn Allotted to Knitter
7. Back to the plan **GP/2026/0133** → **Yarn Allotted to Knitter** tab

> "You asked for it on the Garment Plan itself. Every allotment, its challan — 59002 again, the
> same number — the bags, the kilos allotted, what came back, the variance. And the totals:
> **8 bags, 257.17 kilos** allotted."

### 3d · The register
8. **Garments → Planning → Challan Register** (clear the search)

> "And this is every transfer that has a challan, across all orders, in one list — the register you
> keep on paper today."

### 3e · In the reports
9. Plan **GP/2026/0133** → **Yarn Allotted to Knitter** tab → click **GYA/2026/0022** → **PDF** button → challan
   **59002** on it
10. Plan **GP/2026/0133** → **Yarn & Grey Fabric** tab → **GFP/2026/0083** → the **gear icon ⚙** next to the record name → **Print** → **Yarn Bag Register** →
   Challan column

> "And in the reports: the allotment, the bag register and the roll register all print it."

---

## REQUIREMENT 4 — Bags for what actually arrived, and bags issued to the knitter (3 min)

| Already there | Added now |
|---|---|
| A **Bag Register** existed — each bag with its standard and actual weight, and the difference to claim from the spinner. | Bags are now registered **from the actual receipt**, only for what that challan brought, with the challan, date, spinner and lot on each. **Select Bags** issues named bags to the knitter, and the allotment shows the bag count and weight. Before, bags were laid out from the **plan** — every bag expected, whether it had arrived or not. |

> "Your fourth message: register bags only for the quantity actually received — not all — tied to the
> challan. And when you issue yarn to the knitter, record the bags too: ten bags out, the system says
> ten bags."

### 4a · Delivery 1 — already registered
1. Plan **GP/2026/0133** → **Yarn & Grey Fabric** tab → click **GFP/2026/0083** → **Bag Register** tab:
   **8 bags**, all challan **59002**

> "8 bags from delivery one, challan 59002. The store types the actual weight of each, and
> the difference is your claim against the spinner."

### 4b · Delivery 2 — **LIVE: one button**
2. Plan **GP/2026/0133** → **Transfers** button → click **WH/IN/00155** — challan **59003**, already received,
   **no bags yet**
3. Press **Register Yarn Bags**

> "Delivery two, challan 59003, 75.00 kilos. One press — and **3 bags** appear,
> for this delivery only. Not the whole order, just what came on this paper."

4. Press the **Yarn Bags** button that has now appeared on the receipt (or go back to **GFP/2026/0083** →
   **Bag Register** tab): numbers continue **006 … 008**

> "And the numbering carries on from where delivery one stopped. Bag 006 is a different
> physical bag from bag 001, whichever delivery it came on — so you never have two bags called 001."

### 4c · Bags issued to the knitter
5. Plan **GP/2026/0133** → **Yarn Allotted to Knitter** tab → click **GYA/2026/0022** → **Bags Issued** tab:
   **8 bags, 137.86 kg**
6. Press **Select Bags** (button at the top of the allotment). A list opens, titled
   **Bags in store for GYA/2026/0022**. This is what you do there — step by step:

**Check you are on the right screen.** Above the list there are two buttons — **Issue to this
Allocation** and **Take Back** — and the list has an **Issued On** column. Reloading the browser on this
screen is safe: it comes back as the same screen for the same allotment. (If you ever see this list with
no buttons, you are on the plain Bag Register — go back to **GYA/2026/0022** and press **Select Bags**.)

**What you see: 11 rows** — every bag of this order's yarn.

| Yarn | Bag No. | Challan No. | Standard KG | Status |
|---|---|---|---|---|
| Cotton 30/1 Combed | 001 … 005 | 59002 | 25.00 each | **Issued to Knitting** |
| Spandex 40D | 001 … 003 | 59002 | 5.00, 5.00, 2.86 | **Issued to Knitting** |
| Cotton 30/1 Combed | **006 … 008** | **59003** | 25.00 each | **In Store** |

> "This is the store, bag by bag. 8 bags say Issued to Knitting — they came on challan
> 59002 and they've gone to Knit Line Mills. 3 bags say In Store — those are the ones I
> registered a minute ago from challan 59003. They're in our store, not yet sent."

**(a) Issue a bag — tick, then one button**

   1. **Tick the small square box at the far left** of bag **006** (the first In Store
      row — the In Store rows are the bright ones; the already-issued rows are greyed). Tick the box,
      don't click the row text. This screen is for ticking only: clicking a row does nothing here.
   2. Two buttons are above the list: **Issue to this Allocation** and **Take Back**.
   3. Press **Issue to this Allocation**. (If you press it with no box ticked, a message says *No bag
      is ticked* and nothing happens — tick the box and press again.)
   4. A green message appears: **Bags issued — 1 bag attached to GYA/2026/0022, 25.00 kg by weight.**
   5. Bag 006's Status changes from *In Store* to **Issued to Knitting**.

> "The storekeeper doesn't type kilos. He ticks the bags that are physically going on the truck and
> presses one button. The system says: one bag, 25.00 kilos, attached to this allotment."

**(b) Check the allotment** — click **GYA/2026/0022** in the breadcrumb at the top left → **Bags Issued** tab:
it now shows **9 bags, 162.86 kg** (it was 8 bags, 137.86 kg).

> "And the allotment counted it straight away: 9 bags, 162.86 kilos. Ten bags
> out, the system says ten bags — that's your requirement four."

**(c) Take it back — the wrong-tick example**

   1. Press **Select Bags** again.
   2. **Tick** bag **006** again → press **Take Back**.
   3. Its Status goes back to **In Store**, and the allotment is back to **8 bags,
      137.86 kg**.

> "Say the storekeeper ticked the wrong bag — it was meant for tomorrow's trip. Take Back, and it's in
> the store again. Nothing is lost and nothing has to be re-typed."

   **Do step (c) — don't skip it.** Bag 006 belongs to challan 59003, the second trip.
   Taking it back leaves this allotment clean, on one challan (59002), which is what 4d prints.

**(d) Two things to say, without clicking**

> "A bag can only go out once. If I try to issue a bag that's already on another allotment, the system
> refuses and tells me which one. And when the second trip goes to the knitter — the yarn of challan
> 59003 — it gets its own allotment with its own bags, so each allotment stays on one challan
> number."

> "Why does this matter? When fabric comes back short, I don't guess. I open the allotment, I see the
> exact bags, and each bag tells me its spinner, its challan and its lot."

### 4d · The paper the knitter signs
7. **GYA/2026/0022** → **PDF**

> "Bags Issued: 8. And every bag by number with the challan it came in on. The knitter signs
> for named bags, not a total."

### 4e · Yarn balance, in bags and kilos
8. Plan **GP/2026/0133** → **Yarn & Grey Fabric** tab → scroll down to **Yarn needed for these fabrics** →
   **Bags Received / Bags Balance**

> "Cotton: needed 244.31 kilos, 10 bags. After delivery two's bags were registered:
> **8.00 bags** received, balance **-2.00** — still owed. Your
> register counts cotton in bags and polyester in kilos, so both are here. And bags can be fractional —
> your receipts say 30.7 and 71.16 — because rounding up would hide a part-bag shortfall."

9. Same plan → **Yarn Allotted to Knitter** tab → **8 Bags Allotted, 257.17 kg**

> "And your last line — total yarn issued to the knitter for this fabric development. Bags and kilos."

---

## REQUIREMENT 5 — Yarn sent vs fabric received, roll-wise, each fabric its own balance (3 min)

| Already there | Added now |
|---|---|
| **Yarn Sent, Fabric Expected, Fabric Received and Balance** were already calculated on the Yarn & Fabric Plan from the real transfers. And **one Yarn & Fabric Plan per fabric** — so with several fabrics, each already had its own record. You were looking on the allotment, where they weren't shown. | **Rolls registered per delivery** — only the rolls that actually came, not a set sized from the plan. A **Challans** tab putting yarn sent and fabric received side by side with every delivery. Actual Fabric on the allotment (requirement 2). |

> "Your fifth message: yarn sent to the knitter, fabric received back, roll by roll, and the
> difference — and if there are many fabrics, each with its own receiving and balance. Some of this was
> already in the module. I'll show you where, and what's new."

### 5a · Sent vs received — this was already there
1. Plan **GP/2026/0133** → **Yarn & Grey Fabric** tab → click **GFP/2026/0083** → **Challans** tab

| | |
|---|---|
| Yarn Sent to Knitter | **137.86 kg** |
| Fabric Expected | **249.47 kg** |
| Fabric Received | **120.00 kg** |
| **Balance** | **129.47 kg** |

> "Yarn sent 137.86. Fabric expected 249.47, received 120.00, balance
> **129.47 still at the knitter**. These four figures were already in the module, worked out
> from the real transfers. What's new is this tab — underneath them, every delivery in and out with its
> challan, 8 of them. So you see the totals and the paper behind them on one screen."

### 5b · Roll-wise — **LIVE: one button**
2. Plan **GP/2026/0133** → **Transfers** button → click **WH/IN/00157** → **Fabric Rolls** button at the top:
   **4 rolls**, lot **KLM-1315**

> "Fabric delivery one, challan 9985, 70.00 kilos — 4 rolls registered."

3. Back to the **Transfers** list → click **WH/IN/00158** — challan **9986**, 50.00 kg, **no rolls yet**
4. Press **Register Fabric Rolls**

> "Delivery two, 50.00 kilos. One press — **3 rolls**, for this delivery only. You said:
> register only the rolls we actually received. That's what this does — before, rolls were laid out
> from the plan."

5. Press the **Fabric Rolls** button that has now appeared. **Net KG is already filled** (20 + 20 + 10 =
   50.00) — leave it. Type these measurements, exactly as below:

| Roll | Net KG (already there) | **GSM** | **Width (inch)** | **Shrinkage (%)** | Shade | Then press |
|---|---|---|---|---|---|---|
| 005 | 20.000 | **181** | **60.0** | **3.0** | leave blank | ✔ (pass) |
| 006 | 20.000 | **179** | **60.5** | **3.5** | leave blank | ✔ (pass) |
| 007 | 10.000 | **188** | **58.5** | **6.0** | leave blank | ⏸ (hold) — Defects: *High GSM, narrow width* |

   The fabric's quality standard in this demo is **GSM 180 ± 5** and **width 60 ± 1 inch**. So rolls 005 and
   006 switch **Within Tolerance** on by themselves; roll 007 stays off — that is the point of the third row.
   Shade is blank because grey fabric has no shade yet; it gets one after dyeing.

> "The inspector records each roll's real weight, GSM, width and shade. That's your roll-wise record.
> Two rolls are inside the standard. The third is too heavy and too narrow — the system marks it
> itself, and the inspector puts it on hold instead of passing it."

### 5c · Many fabrics, each its own balance — this was already there
6. **Garments → Planning → Garment Plans** → open **GP/2026/0134** (Berlin Fashion GmbH, Fleece Hoodie) → **Yarn &
   Grey Fabric** tab

| Fabric | Yarn & Fabric Plan | Expected | Received | **Balance** |
|---|---|---|---|---|
| Grey Fleece 280 GSM | GFP/2026/0084 | 208.71 kg | 125.22 kg | **83.49 kg** |
| Grey Rib 1x1 | GFP/2026/0085 | 19.57 kg | 6.85 kg | **12.72 kg** |

> "A hoodie needs two fabrics — fleece for the body, rib for the cuffs. Each has its own Yarn & Fabric
> Plan, so each has its own received and its own balance. Your Ellesse order has four — fleece, rib,
> single jersey and dori — and each would have its own line here. This was already how the module was
> built."

---

## REQUIREMENT 6 — Partial deliveries both ways, rolls lot-wise (2½ min)

| Already there | Added now |
|---|---|
| Odoo already splits a partial delivery: receive part, and the rest stays open as a **backorder**. And there was already a setting, **Track Yarn and Fabric by Lot**, so yarn and fabric arrive with a lot number. | **Each partial delivery gets its own challan** — the backorder starts blank instead of copying the first challan. Every part-delivery now **stays on the Garment Plan** (before, the second and later parts dropped off its Transfers list). And a transfer is **always kept open for the yarn still to be sent** to the knitter, even after fabric has started coming back. Bags and rolls are registered **per delivery**, and each roll carries **that delivery's lot**. The **Challans** tab shows every part, in and out. |

> "Your sixth message, and you said it's very important: yarn comes in partially, goes to the knitter
> partially, and fabric comes back lot-wise with a lot number. So everything has to keep the total sent
> and the balance."

### 6a · Yarn in, three parts
1. Plan **GP/2026/0133** → **Transfers** button. The list shows the three yarn receipts: **WH/IN/00154** (challan
   59002), **WH/IN/00155** (challan 59003), **WH/IN/00156** (challan **blank**)

> "This order's yarn is coming in three parts. Two have arrived, each on its own challan. The third —
> 48.40 kilos — is still on its way."

2. Click **WH/IN/00156** in that list → point at the **blank Challan No.**

> "And it starts with no challan number, on purpose. Odoo made it from the first receipt, but it's a
> different delivery with a different paper — so it must not inherit the first challan. When it
> arrives, the storekeeper writes its own number."

### 6b · Yarn to the knitter, in parts
3. Back to the **Transfers** list. Two yarn transfers to Knit Line Mills: **WH/RES/00044** — done, 137.86 kg,
   challan 59002 — and **WH/RES/00047** — still open, 123.47 kg.

> "Yarn goes to the knitter in parts too. 137.86 kilos have gone, on challan 59002.
> 123.47 kilos are still to go, and there is a transfer waiting for them. That sounds obvious —
> but standard Odoo deletes that waiting transfer the moment the first fabric comes back, and leaves
> you with yarn to send and nothing to send it on. I found that while preparing this video, and fixed
> it: the system now always keeps a transfer open for whatever the knitter is still owed."

### 6c · Fabric back, lot-wise
4. **Garments → Knitting → Fabric Roll Register** → search **GP/2026/0133** → the **Lot** and **Challan**
   columns: lot **KLM-1315** on challan 9985, lot **KLM-1316** on challan 9986

> "Fabric came back in two lots so far — KLM-1315 and KLM-1316. Every roll carries the lot of the
> delivery it came on. So a roll found faulty in cutting goes straight back to its lot, its challan and
> its date."

5. **Where the lot setting is — it was already there:**
   **Garments → Configuration → Settings** → **Track Yarn and Fabric by Lot**

> "Lot numbers were already in the module — this setting. Switch it on and every yarn and fabric
> receipt asks for the lot. It's on here for the fabric."

### 6d · The balance, both directions
6. Plan **GP/2026/0133** → **Yarn & Grey Fabric** tab → **GFP/2026/0083** → **Challans** tab

> "And the balance in both directions on one screen: yarn sent 137.86, fabric received
> 120.00, 129.47 still at the knitter — and every partial delivery underneath, with its
> own challan."

---

## CLOSING (45 sec)

> "Six requirements. One, two, three and four are new work. Five and six were partly there already —
> the totals, one plan per fabric, the backorders and the lot setting — and I added the parts that were
> missing: rolls per delivery, a challan per partial delivery, and one screen showing both directions."

> "There are 183 automated tests behind this, passing on an upgrade of an existing database and on a
> fresh install, so nothing breaks when you update."

> "Two things I want to flag myself. Your 10/S summary line reads 600 received, but the delivery rows
> under it add up to 700 — the system adds up the deliveries, so it won't match that line; worth
> checking which is right. And your cutting sheet has Issue Print and Receive Print as a separate
> send-out; the system already has a printing stage and I didn't want to build it twice, so let's walk
> through yours."

> "Anything still wrong, send it the way you sent these six. That's what made this version."

---

## If something goes wrong

| Problem | Fix |
|---|---|
| Icons show as grey boxes | **Ctrl+Shift+R** (hard refresh) |
| A bag's status doesn't change after **Issue to this Allocation** | no box was ticked — the screen now says *No bag is ticked*. Tick the small box at the far left of the bag, then press the button |
| The bag list has no buttons above it | you are on the plain Bag Register, not Select Bags. Open the allotment and press **Select Bags** |
| Clicking a bag row did nothing | correct — that screen is for ticking. Tick the small box at the far left |
| No **Create New Revision** button on the sales order | correct — it only shows when the order differs from its plan. Change a quantity and it appears |
| You pressed Create New Revision on the plan without changing the order | harmless — the chatter says *No quantity changed*. Carry on, or rebuild for a clean take |
| You're on an order not on the sticky note | it's from an earlier build and is cancelled — open the one on the sticky note |
| **Register Yarn Bags** not on **WH/IN/00155** | bags already registered — rebuild (below) |
| **Register Fabric Rolls** not on **WH/IN/00158** | rolls already registered — rebuild (below) |
| A field or tab missing | `bash tools/run.sh garment_demo -u dotbd_garment_planning`, restart the server |
| Second take | `bash tools/shell.sh garment_demo < tools/seed_video_story.py` then `python3 tools/render_demo_script.py` |
