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
| Customer / their PO | **{{cust_b}}** / **{{ref_b}}** |
| Sales order | **{{so_b}}** · Garment Plan **{{gp_b}}** · Yarn & Fabric Plan **{{gfp_b}}** |
| Product | Polo Shirt PS-101 Navy — **M 240, L 120 = {{b0.pcs}} pcs** |
| Start | fabric **{{b0.fabric}} kg** · {{cotton}} **{{b0.cotton}} kg / {{b0.bags}} bags** |

**ORDER A · Requirements 2, 3, 4, 5, 6**

| | |
|---|---|
| Customer / their PO | **{{cust_a}}** / **{{ref_a}}** |
| Sales order | **{{so_a}}** · Garment Plan **{{gp_a}}** · Yarn & Fabric Plan **{{gfp_a}}** |
| Product | Polo Shirt PS-101 Navy — **{{pcs_a}} pcs** · fabric **{{grey}}** |
| Spinner / yarn PO | **{{spinner}}** / **{{po_yarn}}** |
| Knitter | **{{knitter}}** |
| Yarn delivery 1 | **{{y1}}** · challan **{{y1_ch}}** · {{y1_cot}} kg cotton + spandex · **{{y1_bags}} bags registered** |
| Yarn delivery 2 | **{{y2}}** · challan **{{y2_ch}}** · {{y2_cot}} kg · **bags not registered — you press it live** |
| Yarn delivery 3 | **{{y3}}** · **challan blank** · {{y3_cot}} kg still to come |
| Allotment | **{{gya}}** · allotted **{{al_allotted}} kg** · **{{al_bags}} bags / {{al_bags_kg}} kg** issued |
| Yarn sent to knitter | **{{out}}** · challan **{{out_ch}}** — **the same number as yarn delivery 1** · {{out_kg}} kg |
| Yarn still to send | **{{out_rest}}** · challan blank until you pick its receipt · {{out_rest_kg}} kg |
| Fabric delivery 1 | **{{f1}}** · challan **{{f1_ch}}** · lot **{{f1_lot}}** · {{f1_kg}} kg · **{{f1_rolls}} rolls registered** |
| Fabric delivery 2 | **{{f2}}** · challan **{{f2_ch}}** · lot **{{f2_lot}}** · {{f2_kg}} kg · **rolls not registered — you press it live** |
| Still at knitter | **{{f3}}** · {{f3_kg}} kg |

**ORDER C · Requirement 5, many fabrics**

| | |
|---|---|
| Customer | **{{cust_c}}** |
| Sales order | **{{so_c}}** · Garment Plan **{{gp_c}}** |
| Product | Fleece Hoodie HD-303 Black — two fabrics |

---

## How to get to every record — start from the Garment Plan

You never need to search. **Garments → Planning → Garment Plans** → click the plan. Everything else in
the video is one or two clicks from there.

**For Order A, open {{gp_a}}. Then:**

| To reach | Click | It is |
|---|---|---|
| The sales order **{{so_a}}** | **Sales Order** button at the top of the plan | the buyer's order |
| The fabric plan **{{gfp_a}}** | **Yarn & Grey Fabric** tab → click the row | yarn, bags, rolls, challans for this fabric |
| The allotment **{{gya}}** | **Yarn Allotted to Knitter** tab → click the row | yarn issued to the knitter |
| Any receipt or delivery (**{{y1}}**, **{{y2}}**, **{{y3}}**, **{{out}}**, **{{out_rest}}**, **{{f1}}**, **{{f2}}**) | **Transfers** button at the top of the plan → click the one you want | all {{pcs_a}}-piece order's transfers in one list |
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

**There are only two live button presses in the whole video:** Register Yarn Bags on **{{y2}}**, and
Register Fabric Rolls on **{{f2}}**. Plus one selection you then **discard** (picking a receipt on
**{{out_rest}}**, to show the challan number filling in). Everything else is opening records. Nothing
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

**Order B · {{so_b}} · {{gp_b}}**

> "You wrote that you pressed Create New Revision, the order went from 48 to 84 pieces, and the yarn
> requirement stayed at the 48-piece figure. You were right, and the fault was mine. And a buyer
> doesn't only increase — they cut a size, add a colour, drop a colour. So I'll do all four."

**Garments → Planning → Garment Plans** → open **{{gp_b}}** → **Yarn & Grey Fabric** tab.

- **Top list** (the fabric plan): **Fabric Requirement {{b0.fabric}}** · **Yarn Required** = cotton +
  spandex added together.
- **Scroll down a little** to the heading **YARN NEEDED FOR THESE FABRICS**. It sits just below the edge
  of the screen — scroll **before** you start talking. You will see:

| Yarn | Share (%) | Required KG | Bags | Bags Balance |
|---|---|---|---|---|
| {{cotton}} | 95 | **{{b0.cotton}}** | **{{b0.bags}}** | −{{b0.bags}} (red) |
| {{b0.spx_name}} | 5 | **{{b0.spx}}** | **{{b0.spx_bags}}** | −{{b0.spx_bags}} (red) |

> **The red numbers are not an error — don't point at them.** This order's yarn is on order but none
> has arrived yet, so every bag is still owed. Received yarn and balances are shown later, on Order A.

> "{{b0.pcs}} pieces. Fabric {{b0.fabric}} kilos. And the yarn, right here on the order: cotton
> {{b0.cotton}} kilos, {{b0.bags}} bags — spandex {{b0.spx}} kilos, {{b0.spx_bags}} bags."

### 1 of 4 — INCREASE

1. On **{{gp_b}}** press the **Sales Order** button at the top → it opens **{{so_b}}** → change size
   **M: 240 → 480**. **Stop and look** — before you even
   save, a yellow banner appears at the top of the order:

   > **This order no longer matches its garment plan.** Press Create New Revision so the yarn, fabric,
   > dyeing and cutting follow the new quantities.
   > Polo Shirt PS-101 (Navy, M): 240 → 480 pcs
   > Total: {{b0.pcs}} → {{b1.pcs}} pcs

   …and a **Create New Revision** button appears in the order's header.

> "I've only changed the quantity — and the order already knows its plan is out of date. It tells me
> which line changed, and it gives me the button right here, where I made the change. It only does
> this when a plan already exists and the order really is different."

2. Press **Create New Revision** on the **sales order**. It opens the new revision. Go to **Yarn & Grey
   Fabric** → **scroll down** to **Yarn needed for these fabrics**

| | Before | After |
|---|---|---|
| Pieces | {{b0.pcs}} | **{{b1.pcs}}** |
| Fabric | {{b0.fabric}} kg | **{{b1.fabric}} kg** |
| Cotton | {{b0.cotton}} kg / {{b0.bags}} bags | **{{b1.cotton}} kg / {{b1.bags}} bags** |
| Spandex | {{b0.spx}} kg / {{b0.spx_bags}} bags | **{{b1.spx}} kg / {{b1.spx_bags}} bags** |

Scroll down to **YARN NEEDED FOR THESE FABRICS** on the new revision:

| Yarn | Required KG | Bags |
|---|---|---|
| {{cotton}} | **{{b1.cotton}}** | **{{b1.bags}}** |
| {{b1.spx_name}} | **{{b1.spx}}** | **{{b1.spx_bags}}** |

> "{{b1.pcs}} pieces. Fabric {{b1.fabric}}. Cotton {{b1.cotton}} — {{b1.bags}} bags, up from
> {{b0.bags}}. Spandex {{b1.spx}} — {{b1.spx_bags}} bags, up from {{b0.spx_bags}}. I didn't press a
> recalculate button. The revision did it."

3. **Point at the chatter on the right.** It now reads:

   > **Revision 1 replaces {{gp_b}} — order {{b0.pcs}} → {{b1.pcs}} pcs.**
   > **Order changed** · Polo Shirt PS-101 (Navy, M): 240 → 480 pcs
   > **Requirement recalculated** · {{grey}}: {{b0.fabric}} kg → {{b1.fabric}} kg ·
   > {{cotton}}: {{b0.cotton}} kg → {{b1.cotton}} kg ({{b0.bags}} → {{b1.bags}} bags) ·
   > {{b1.spx_name}}: {{b0.spx}} kg → {{b1.spx}} kg ({{b0.spx_bags}} → {{b1.spx_bags}} bags)
   > *Purchase orders already placed were not changed.*

> "And the chatter records exactly what changed — which line, the new total, the fabric, and every yarn
> with its bags. Months from now, when someone asks why the cotton went from {{b0.bags}} bags to
> {{b1.bags}}, the answer is right here. The sales order's chatter has the same note, and so does the
> old plan, with a link to this revision."

4. **Show the arithmetic once, so they trust it:**

| Step | Working | Result |
|---|---|---|
| Grey fabric for {{b1.pcs}} pcs | dyed fabric ÷ (1 − 8% dyeing loss) | **{{b1.fabric}} kg** |
| Yarn | grey ÷ (1 − 3% knitting loss), split 95% cotton / 5% spandex | |
| Cotton | | **{{b1.cotton}} kg** |
| Cotton bags | {{b1.cotton}} ÷ 25 kg bag, **rounded up** | **{{b1.bags}} bags** |

> "Dyeing loss, knitting loss, the yarn split and the bag size all come from your configuration — none
> of it is typed on the order. Change a loss percentage and every new revision follows it."

### 2 of 4 — DECREASE

5. Sales order **{{so_b}}** → size **L: 120 → 60** → the banner shows *(Navy, L): 120 → 60 pcs* →
   **Create New Revision**

| | Before | After |
|---|---|---|
| Pieces | {{b1.pcs}} | **{{b2.pcs}}** |
| Fabric | {{b1.fabric}} kg | **{{b2.fabric}} kg** |
| Cotton | {{b1.cotton}} kg / {{b1.bags}} bags | **{{b2.cotton}} kg / {{b2.bags}} bags** |
| Spandex | {{b1.spx}} kg / {{b1.spx_bags}} bags | **{{b2.spx}} kg / {{b2.spx_bags}} bags** |

> "{{b2.pcs}} pieces, and it comes **down** — {{b2.fabric}}, {{b2.bags}} bags. It works both ways. If
> an order is cut and the old requirement stays, you over-buy."

**Now point at the chatter of this revision — it shows BOTH changes:**

   > **Revision 2 replaces … — order {{b1.pcs}} → {{b2.pcs}} pcs.** · (Navy, L): 120 → 60 pcs · cotton
   > {{b1.cotton}} → {{b2.cotton}} kg ({{b1.bags}} → {{b2.bags}} bags)
   > **Revision 1 replaces {{gp_b}} — order {{b0.pcs}} → {{b1.pcs}} pcs.** · (Navy, M): 240 → 480 pcs ·
   > cotton {{b0.cotton}} → {{b1.cotton}} kg ({{b0.bags}} → {{b1.bags}} bags)

> "This is revision two, and it still shows revision one underneath. Each revision is a new plan, but
> the history travels with it — the increase is not overwritten by the decrease. Open the sales order
> and its chatter has the same history, in one place, for the life of the order."

### 3 of 4 — ADD a colour

6. Sales order → **add a line**: Polo PS-101 **Black / M**, qty **120** → the banner shows
   *(Black, M): new, 120 pcs* → **Create New Revision**

| | Before | After |
|---|---|---|
| Pieces | {{b2.pcs}} | **{{b3.pcs}}** |
| Fabric | {{b2.fabric}} kg | **{{b3.fabric}} kg** |
| Cotton | {{b2.cotton}} kg / {{b2.bags}} bags | **{{b3.cotton}} kg / {{b3.bags}} bags** |
| Spandex | {{b2.spx}} kg / {{b2.spx_bags}} bags | **{{b3.spx}} kg / {{b3.spx_bags}} bags** |
| Dyeing lines | {{b2.dyeing}} ({{b2.colours}}) | **{{b3.dyeing}} ({{b3.colours}})** |
| Cutting lines | {{b2.cutting}} | **{{b3.cutting}}** |

> "A colour the order never had. The revision creates the Black dyeing line and the Black cutting line
> by itself — {{b3.dyeing}} dyeing lines now, {{b3.cutting}} cutting lines."

7. Open the **Dyeing** tab → show the new Black line — and the chatter says *Dyeing: … (Black) added*.

### 4 of 4 — REMOVE a colour

8. Sales order → **Black / M** quantity **0** → the banner shows *(Black, M): 120 → 0 pcs (dropped)* →
   **Create New Revision** — and the chatter now lists all four revisions.

| | Before | After |
|---|---|---|
| Pieces | {{b3.pcs}} | **{{b4.pcs}}** |
| Fabric | {{b3.fabric}} kg | **{{b4.fabric}} kg** |
| Cotton | {{b3.cotton}} kg / {{b3.bags}} bags | **{{b4.cotton}} kg / {{b4.bags}} bags** |
| Spandex | {{b3.spx}} kg / {{b3.spx_bags}} bags | **{{b4.spx}} kg / {{b4.spx_bags}} bags** |

> "Back exactly where we were before Black was added — {{b4.fabric}}, {{b4.bags}} bags. To the kilo."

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
| **Yarn & Grey Fabric** tab — one row per fabric | Fabric Requirement **{{fp_need}} kg** | Fabric Received **{{fp_received}} kg** | Balance **{{fp_balance}} kg** still to come |
| **Yarn Allotted to Knitter** tab — one row per allotment | Expected Fabric **{{al_expected}} kg** | Actual Fabric **{{al_actual}} kg** | Variance **{{al_variance}} kg** |

- **Balance** answers *"how much fabric is the knitter still holding?"*
- **Variance** answers *"did the yarn I gave him produce the fabric it should have?"*
- With several fabrics, each has its own row, so each has its own received and balance.

> "Your question was: where do we record the actual fabric received? The answer is — on the knitter's
> receipt, once, when the fabric arrives. You don't record it anywhere on the plan. The plan reads the
> receipt. And the comparison you asked for is right here on the Garment Plan: required {{fp_need}},
> received {{fp_received}}, balance {{fp_balance}}. And on the allotment: expected {{al_expected}},
> actual {{al_actual}}."

**Order A · {{gya}}**

> "Your test: GP/2026/0080, Knit Line Mills, the allotment made itself, 7.05 kilos of fabric received —
> and Actual Fabric still said zero. Because Actual Fabric was a field somebody had to type. Every step
> you did was right; the module never read the receipt."

1. **Garments → Planning → Garment Plans** → open **{{gp_a}}** → **Yarn Allotted to Knitter** tab →
   click the row **{{gya}}**. (Or: **Garments → Yarn → Yarn Allocation** → **{{gya}}**.)

| Field | Value |
|---|---|
| Allotted | **{{al_allotted}} kg** |
| Expected Fabric | **{{al_expected}} kg** |
| **Actual Fabric** | **{{al_actual}} kg** |
| Variance | **{{al_variance}} kg** |

> "Nobody typed {{al_actual}}. Two fabric deliveries came back from Knit Line Mills — {{f1_kg}} and
> {{f2_kg}} — and this added them up by itself."

2. Back to **{{gp_a}}** → **Yarn & Grey Fabric** tab → click the row **{{gfp_a}}** → **Fabric Received:
   {{fp_received}} kg**

> "Same number, two screens, nothing typed in between."

3. **Say this, or they'll misread the minus:**

> "That {{al_variance}} is not a loss. The rest of the fabric is still at the knitter. When it arrives,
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
1. On **{{gp_a}}** press the **Transfers** button at the top → the list shows every receipt and delivery
   of this order → click **{{y1}}** → **Challan No. {{y1_ch}}**, **Challan Date**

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
4. Back to the **Transfers** list → click **{{out}}** (yarn sent to {{knitter}})

| Field | Value |
|---|---|
| From Receipt | **{{y1}}** |
| **Challan No.** | **{{out_ch}}** — the same as the receipt |

> "This is the yarn going to the knitter. Look at the challan number: {{out_ch}}. That is not a new
> number. It is the **same** challan the yarn arrived on from the spinner. One number follows the yarn
> — from the spinner, to us, to the knitter. That's what makes it a trace number."

5. **Show how it gets there — live, one selection.** Back to **Transfers** → click **{{out_rest}}**
   (the yarn still to send, {{out_rest_kg}} kg; its Challan No. is blank). In **From Receipt** choose
   **{{y2}}**. **Challan No. fills in by itself: {{y2_ch}}.** Then press **Discard** — don't save,
   it's only to show.

> "Here is the rest of the yarn, not sent yet. I don't type a challan number. I pick the receipt this
> yarn came in on — and the number comes with it: {{y2_ch}}. Nobody can mistype it, and nobody invents
> a second number for the same yarn."

6. **Garments → Planning → Challan Register** → search **{{out_ch}}**

> "And the trace: I search {{out_ch}} once, and I get two lines — the receipt from {{spinner}}, and the
> delivery to {{knitter}}. Same number, both steps."

### 3c · Garment Plan → Yarn Allotted to Knitter
7. Back to the plan **{{gp_a}}** → **Yarn Allotted to Knitter** tab

> "You asked for it on the Garment Plan itself. Every allotment, its challan — {{out_ch}} again, the
> same number — the bags, the kilos allotted, what came back, the variance. And the totals:
> **{{gp_allot_bags}} bags, {{gp_allot_kg}} kilos** allotted."

### 3d · The register
8. **Garments → Planning → Challan Register** (clear the search)

> "And this is every transfer that has a challan, across all orders, in one list — the register you
> keep on paper today."

### 3e · In the reports
9. Plan **{{gp_a}}** → **Yarn Allotted to Knitter** tab → click **{{gya}}** → **PDF** button → challan
   **{{out_ch}}** on it
10. Plan **{{gp_a}}** → **Yarn & Grey Fabric** tab → **{{gfp_a}}** → the **gear icon ⚙** next to the record name → **Print** → **Yarn Bag Register** →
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
1. Plan **{{gp_a}}** → **Yarn & Grey Fabric** tab → click **{{gfp_a}}** → **Bag Register** tab:
   **{{y1_bags}} bags**, all challan **{{y1_ch}}**

> "{{y1_bags}} bags from delivery one, challan {{y1_ch}}. The store types the actual weight of each, and
> the difference is your claim against the spinner."

### 4b · Delivery 2 — **LIVE: one button**
2. Plan **{{gp_a}}** → **Transfers** button → click **{{y2}}** — challan **{{y2_ch}}**, already received,
   **no bags yet**
3. Press **Register Yarn Bags**

> "Delivery two, challan {{y2_ch}}, {{y2_cot}} kilos. One press — and **{{live_bags}} bags** appear,
> for this delivery only. Not the whole order, just what came on this paper."

4. Press the **Yarn Bags** button that has now appeared on the receipt (or go back to **{{gfp_a}}** →
   **Bag Register** tab): numbers continue **{{y2_first_bag}} … {{live_last_bag}}**

> "And the numbering carries on from where delivery one stopped. Bag {{y2_first_bag}} is a different
> physical bag from bag 001, whichever delivery it came on — so you never have two bags called 001."

### 4c · Bags issued to the knitter
5. Plan **{{gp_a}}** → **Yarn Allotted to Knitter** tab → click **{{gya}}** → **Bags Issued** tab:
   **{{al_bags}} bags, {{al_bags_kg}} kg**
6. Press **Select Bags** (button at the top of the allotment). A list opens, titled
   **Bags in store for {{gya}}**. This is what you do there — step by step:

**Check you are on the right screen.** Above the list there are two buttons — **Issue to this
Allocation** and **Take Back** — and the list has an **Issued On** column. Reloading the browser on this
screen is safe: it comes back as the same screen for the same allotment. (If you ever see this list with
no buttons, you are on the plain Bag Register — go back to **{{gya}}** and press **Select Bags**.)

**What you see: {{sel_rows}} rows** — every bag of this order's yarn.

| Yarn | Bag No. | Challan No. | Standard KG | Status |
|---|---|---|---|---|
| {{cotton}} | 001 … 005 | {{y1_ch}} | 25.00 each | **Issued to Knitting** |
| Spandex 40D | 001 … 003 | {{y1_ch}} | 5.00, 5.00, 2.86 | **Issued to Knitting** |
| {{cotton}} | **{{y2_first_bag}} … {{live_last_bag}}** | **{{y2_ch}}** | 25.00 each | **In Store** |

> "This is the store, bag by bag. {{al_bags}} bags say Issued to Knitting — they came on challan
> {{y1_ch}} and they've gone to {{knitter}}. {{live_bags}} bags say In Store — those are the ones I
> registered a minute ago from challan {{y2_ch}}. They're in our store, not yet sent."

**(a) Issue a bag — tick, then one button**

   1. **Tick the small square box at the far left** of bag **{{y2_first_bag}}** (the first In Store
      row — the In Store rows are the bright ones; the already-issued rows are greyed). Tick the box,
      don't click the row text. This screen is for ticking only: clicking a row does nothing here.
   2. Two buttons are above the list: **Issue to this Allocation** and **Take Back**.
   3. Press **Issue to this Allocation**. (If you press it with no box ticked, a message says *No bag
      is ticked* and nothing happens — tick the box and press again.)
   4. A green message appears: **Bags issued — 1 bag attached to {{gya}}, {{bag_kg}} kg by weight.**
   5. Bag {{y2_first_bag}}'s Status changes from *In Store* to **Issued to Knitting**.

> "The storekeeper doesn't type kilos. He ticks the bags that are physically going on the truck and
> presses one button. The system says: one bag, {{bag_kg}} kilos, attached to this allotment."

**(b) Check the allotment** — click **{{gya}}** in the breadcrumb at the top left → **Bags Issued** tab:
it now shows **{{al_bags_plus1}} bags, {{al_kg_plus}} kg** (it was {{al_bags}} bags, {{al_bags_kg}} kg).

> "And the allotment counted it straight away: {{al_bags_plus1}} bags, {{al_kg_plus}} kilos. Ten bags
> out, the system says ten bags — that's your requirement four."

**(c) Take it back — the wrong-tick example**

   1. Press **Select Bags** again.
   2. **Tick** bag **{{y2_first_bag}}** again → press **Take Back**.
   3. Its Status goes back to **In Store**, and the allotment is back to **{{al_bags}} bags,
      {{al_bags_kg}} kg**.

> "Say the storekeeper ticked the wrong bag — it was meant for tomorrow's trip. Take Back, and it's in
> the store again. Nothing is lost and nothing has to be re-typed."

   **Do step (c) — don't skip it.** Bag {{y2_first_bag}} belongs to challan {{y2_ch}}, the second trip.
   Taking it back leaves this allotment clean, on one challan ({{y1_ch}}), which is what 4d prints.

**(d) Two things to say, without clicking**

> "A bag can only go out once. If I try to issue a bag that's already on another allotment, the system
> refuses and tells me which one. And when the second trip goes to the knitter — the yarn of challan
> {{y2_ch}} — it gets its own allotment with its own bags, so each allotment stays on one challan
> number."

> "Why does this matter? When fabric comes back short, I don't guess. I open the allotment, I see the
> exact bags, and each bag tells me its spinner, its challan and its lot."

### 4d · The paper the knitter signs
7. **{{gya}}** → **PDF**

> "Bags Issued: {{al_bags}}. And every bag by number with the challan it came in on. The knitter signs
> for named bags, not a total."

### 4e · Yarn balance, in bags and kilos
8. Plan **{{gp_a}}** → **Yarn & Grey Fabric** tab → scroll down to **Yarn needed for these fabrics** →
   **Bags Received / Bags Balance**

> "Cotton: needed {{cot_req}} kilos, {{cot_bags}} bags. After delivery two's bags were registered:
> **{{live_cot_rec_bags}} bags** received, balance **{{live_cot_bal_bags}}** — still owed. Your
> register counts cotton in bags and polyester in kilos, so both are here. And bags can be fractional —
> your receipts say 30.7 and 71.16 — because rounding up would hide a part-bag shortfall."

9. Same plan → **Yarn Allotted to Knitter** tab → **{{gp_allot_bags}} Bags Allotted, {{gp_allot_kg}} kg**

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
1. Plan **{{gp_a}}** → **Yarn & Grey Fabric** tab → click **{{gfp_a}}** → **Challans** tab

| | |
|---|---|
| Yarn Sent to Knitter | **{{fp_sent}} kg** |
| Fabric Expected | **{{fp_expected}} kg** |
| Fabric Received | **{{fp_received}} kg** |
| **Balance** | **{{fp_balance}} kg** |

> "Yarn sent {{fp_sent}}. Fabric expected {{fp_expected}}, received {{fp_received}}, balance
> **{{fp_balance}} still at the knitter**. These four figures were already in the module, worked out
> from the real transfers. What's new is this tab — underneath them, every delivery in and out with its
> challan, {{fp_challans}} of them. So you see the totals and the paper behind them on one screen."

### 5b · Roll-wise — **LIVE: one button**
2. Plan **{{gp_a}}** → **Transfers** button → click **{{f1}}** → **Fabric Rolls** button at the top:
   **{{f1_rolls}} rolls**, lot **{{f1_lot}}**

> "Fabric delivery one, challan {{f1_ch}}, {{f1_kg}} kilos — {{f1_rolls}} rolls registered."

3. Back to the **Transfers** list → click **{{f2}}** — challan **{{f2_ch}}**, {{f2_kg}} kg, **no rolls yet**
4. Press **Register Fabric Rolls**

> "Delivery two, {{f2_kg}} kilos. One press — **{{live_rolls}} rolls**, for this delivery only. You said:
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
6. **Garments → Planning → Garment Plans** → open **{{gp_c}}** ({{cust_c}}, Fleece Hoodie) → **Yarn &
   Grey Fabric** tab

{{multi_table}}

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
1. Plan **{{gp_a}}** → **Transfers** button. The list shows the three yarn receipts: **{{y1}}** (challan
   {{y1_ch}}), **{{y2}}** (challan {{y2_ch}}), **{{y3}}** (challan **blank**)

> "This order's yarn is coming in three parts. Two have arrived, each on its own challan. The third —
> {{y3_cot}} kilos — is still on its way."

2. Click **{{y3}}** in that list → point at the **blank Challan No.**

> "And it starts with no challan number, on purpose. Odoo made it from the first receipt, but it's a
> different delivery with a different paper — so it must not inherit the first challan. When it
> arrives, the storekeeper writes its own number."

### 6b · Yarn to the knitter, in parts
3. Back to the **Transfers** list. Two yarn transfers to {{knitter}}: **{{out}}** — done, {{out_kg}} kg,
   challan {{out_ch}} — and **{{out_rest}}** — still open, {{out_rest_kg}} kg.

> "Yarn goes to the knitter in parts too. {{out_kg}} kilos have gone, on challan {{out_ch}}.
> {{out_rest_kg}} kilos are still to go, and there is a transfer waiting for them. That sounds obvious —
> but standard Odoo deletes that waiting transfer the moment the first fabric comes back, and leaves
> you with yarn to send and nothing to send it on. I found that while preparing this video, and fixed
> it: the system now always keeps a transfer open for whatever the knitter is still owed."

### 6c · Fabric back, lot-wise
4. **Garments → Knitting → Fabric Roll Register** → search **{{gp_a}}** → the **Lot** and **Challan**
   columns: lot **{{f1_lot}}** on challan {{f1_ch}}, lot **{{f2_lot}}** on challan {{f2_ch}}

> "Fabric came back in two lots so far — {{f1_lot}} and {{f2_lot}}. Every roll carries the lot of the
> delivery it came on. So a roll found faulty in cutting goes straight back to its lot, its challan and
> its date."

5. **Where the lot setting is — it was already there:**
   **Garments → Configuration → Settings** → **Track Yarn and Fabric by Lot**

> "Lot numbers were already in the module — this setting. Switch it on and every yarn and fabric
> receipt asks for the lot. It's on here for the fabric."

### 6d · The balance, both directions
6. Plan **{{gp_a}}** → **Yarn & Grey Fabric** tab → **{{gfp_a}}** → **Challans** tab

> "And the balance in both directions on one screen: yarn sent {{fp_sent}}, fabric received
> {{fp_received}}, {{fp_balance}} still at the knitter — and every partial delivery underneath, with its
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
| **Register Yarn Bags** not on **{{y2}}** | bags already registered — rebuild (below) |
| **Register Fabric Rolls** not on **{{f2}}** | rolls already registered — rebuild (below) |
| A field or tab missing | `bash tools/run.sh garment_demo -u dotbd_garment_planning`, restart the server |
| Second take | `bash tools/shell.sh garment_demo < tools/seed_video_story.py` then `python3 tools/render_demo_script.py` |
