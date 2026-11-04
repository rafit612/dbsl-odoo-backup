# Demonstration video — the four updating requirements

Version **19.0.3.35.0**. Roughly **10–12 minutes**.

This script answers your four WhatsApp messages of 8 October, **in your numbering**, so you can tick
each one off as you watch. One section per requirement. Nothing else.

| Your message | What it asked for | Where it is in the video |
|---|---|---|
| Updating Requirement 1 | The revision must recalculate | Section 1 |
| Updating Requirement 2 | Subcontract knitting: allotment, and the fabric that came back | Section 2 |
| Updating Requirement 3 | Challan # on yarn receipts, knitter deliveries, allotment — **and in reports** — partial both ways | Section 3 |
| Updating Requirement 4 | Register bags for the quantity **actually received**, tied to the challan; and **bags when issuing to the knitter** | Section 4 |

---

## Before recording

1. `bash /home/odoo-dbsl/Downloads/odoo/pg-start.sh`
2. Start the server (leave it running, Ctrl-C when finished):
   ```
   cd /home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-19.0+e.20260626
   ../venv/bin/python -m odoo -c ../odoo.conf -d garment_demo \
     --db_port=5433 --db-filter=garment_demo \
     --addons-path="/home/odoo-dbsl/Downloads/odoo/pakistan garments/addons,./odoo/addons" \
     --data-dir=../data-dir --http-port=8170
   ```
3. `http://localhost:8170` → **Garments**. Browser zoom **110%**. Bookmarks bar hidden.
4. Records prepared for you:

   | Section | Open |
   |---|---|
   | 1 — revision | any Garment Plan with stage plans |
   | 2 — knitting | **GYA/2026/0001** and its plan **GFP/2026/0005** |
   | 3 — challan | receipt **WH/IN/00014** (challan **1356485**); Challan Register |
   | 4 — bags live | receipt **WH/IN/00014** — bags cleared on purpose so you can register on camera |

5. Dry-run section 4 silently once. It is the only part where you create data live.
6. To reset for a second take:
   `cd "/home/odoo-dbsl/Downloads/odoo/pakistan garments" && bash tools/shell.sh garment_demo < tools/seed_video_demo.py`

---

## Opening (20 seconds)

> "You sent me four updating requirements on the eighth. All four are in the system now. I am going to
> go through them in your order — requirement one, two, three, four — so you can tick them off as you
> watch."

---

## Requirement 1 — the revision must recalculate (2½ min)

> "Your words: when you pressed Create New Revision, the order went from 48 pieces and the yarn
> requirement did not follow. You were right, and the fault was mine."

**Show the old problem first.**

1. Open a Garment Plan → **Yarn & Grey Fabric** tab.
2. Read the numbers out loud: **Fabric Requirement**, and **Required KG** on each yarn line.
3. Go to the sales order. Change the quantity — double it. Save.
4. Back on the plan → **Create New Revision**.
5. The new revision opens. **Yarn & Grey Fabric** again.

> "Same screen, new revision. The fabric requirement has doubled. Every yarn line has doubled. I did
> not press a recalculate button — the revision does it by itself now."

6. Press the **Purchases** button. Show the purchase order is unchanged.

> "And the purchase order already with the spinner is untouched. What you bought stays bought. Press
> Check Stock and it asks you to buy only the difference."

**Then own the two mistakes, plainly:**

> "Two things I had wrong. First, the instruction I sent you said press Generate Stage Plans to
> recalculate — that did nothing, and pressing it twice created a second fabric plan. Second, the
> Recalculate button skipped any yarn line that was already on a purchase order, which is why it looked
> dead. Both fixed. The answer document I sent you is corrected."

---

## Requirement 2 — subcontract knitting, and the fabric that came back (2½ min)

> "Your second message walked through GP/2026/0080 — 36 pieces, three dozens, Knit Line Mills, the
> module created the allotment by itself, 6.54 kg cotton plus 0.73 polyester, and then 7.05 kg of grey
> fabric came back on WH/IN/00153. Every step of that was right. What was missing was the last step:
> the fabric that came back did not find its way onto the allotment."

1. Open **GYA/2026/0001**.
2. Point at **Actual Fabric** on each yarn line, and the total: **339.93 kg**.

> "Nobody typed these. The knitter's receipt was validated, and this filled itself in — the fabric that
> knitter sent back, shared over the yarns in proportion to the kilos issued."

3. Open the plan **GFP/2026/0005** → show **Fabric Received**: the same **339.93**.

> "Same number, two screens, nothing typed in between."

4. Back on the allotment, point at **Variance**.

> "And that is the knitter's real performance — allotted against what came back — without a
> spreadsheet."

5. The honest caveat:

> "If a figure needs correcting, type over it and your correction holds. When more fabric arrives, the
> receipt wins again. I would rather tell you that now than have you find it."

6. And what happens on their database:

> "When you upgrade, your existing allotments are refreshed from their receipts too — they were typed
> by hand before only because there was nothing else to do."

7. Two knitters:

> "If one fabric goes to two knitters, each allotment gets only its own knitter's fabric. One knitter's
> delivery can never land on another's allotment. I tested that specifically."

---

## Requirement 3 — challan number everywhere (3 min)

> "Your third message: a challan or reference number on the yarn receipts, on the deliveries to the
> knitter, on the yarn allotted to the knitter, and in the reports — because the yarn comes in partial
> deliveries, and goes out to the knitter partially too."

Take the three places **in the order you listed them**.

### 3a · Inventory → Receipts from the yarn vendor
1. Open receipt **WH/IN/00014**. Point at **Challan No.** = `1356485` and **Challan Date**.

> "Typed in by hand, the way the storekeeper reads it off the paper. On a receipt it is the spinner's
> number. The date is the date on the challan, not the day it was keyed in — those differ, and that is
> what causes arguments later."

2. **Say this — it came from your own file:**

> "I had first made the challan number unique across the whole company. Then I read your Ellesse
> JOB-24 register and found AA Grade numbering their challans two, fifty-one, sixteen — while TATA was
> on one-three-five-six-four-eight-five. My rule would have refused your real paperwork on day one. It
> is now unique **per supplier**. Two spinners can both use number 51. What it still catches is the
> same spinner's challan entered twice, which is the mistake that double-counts a delivery."

### 3b · Inventory → Deliveries to the knitter
3. Open an outgoing transfer to the knitter. Point at its own **Challan No.**, then **From Challans**.

> "Going out, the challan is yours. And From Challans points back at the receipt the yarn came in on,
> so the spinner's challan stays traceable all the way through."

> "It is a list, not one field — because your dyeing register writes the source like this:
> nine-nine-three-eight dash thirty-nine dash forty, slash one-three-nine-four-three. Three knitter
> challans going to the dyer as one lot. I had built it as a single field. Your paperwork corrected me."

### 3c · Garment Plan → Yarn Allotted to Knitter
4. Open the **Garment Plan** → the **Yarn Allotted to Knitter** tab.

> "You asked for it here, on the order itself — not buried inside each fabric plan. Every allotment,
> its challan, the bags, the kilos allotted, what came back, and the variance. One screen per order."

### 3d · Partial, both directions
5. Open the fabric plan → **Challans** tab.

> "This is the partial-delivery screen. Yarn sent and returned on one side. Fabric expected, received
> and still outstanding on the other. Underneath, every delivery in and out with the challan it
> travelled on. Yarn arrives in four parts, fabric comes back in three — you see all seven."

6. **Garments → Planning → Challan Register**. Search a number.

> "And every transfer that has a challan, in one list. One search box — it finds the number whether it
> is that transfer's own challan or the one it came from. So you can walk the thread in either
> direction."

### 3e · In the reports
7. On the allotment press **PDF**. Show the challan number on it.
8. On the fabric plan print the **Bag Register** and the **Roll Register**. Show the Challan column.

> "You asked for it in the reports as well. It prints on the yarn allotment, the bag register and the
> roll register."

---

## Requirement 4 — bags, received and issued (3 min)

> "Your fourth message, and this is the one I want to show working rather than describe. Register the
> bags of the quantity you actually received — not all of them — against the challan. And when you
> issue yarn to the knitter, record the bags there too: if ten bags go out, the system says ten bags."

### 4a · Register the bags that actually arrived
1. On receipt **WH/IN/00014**, press **Register Yarn Bags**.
2. Show the bags: **Challan No.**, **Lot / Batch**, **Spinner**, **Standard KG**.

> "These are the bags of this delivery, at the quantity that arrived — not the bags the plan expected.
> Every one carries the challan, the date, the spinner and the lot. The store types the actual weight
> in this column, and the difference is your claim against the spinner."

### 4b · The partial delivery — the heart of it
3. Open the **backorder** of that receipt. Point at the **empty** Challan No.

> "Your spinner never sends it all at once. The rest is a separate delivery, so it starts with no
> challan number — deliberately. You write the number from the second paper."

4. Enter a challan, validate, press **Register Yarn Bags**.
5. Show the bag numbers: **001–004**, then **005, 006**.

> "And the numbering carries on. Bag 005 is a different physical bag from bag 001, whichever delivery
> it came on. It does not restart per challan — otherwise you would have two bags called 001 and no way
> to tell them apart."

### 4c · Issuing bags to the knitter
6. Open the allotment → press **Select Bags**.
7. Tick the bags going out. Press **Issue to this Allocation**.
8. Open the **Bags Issued** tab: the count and the weight.

> "Ten bags out means ten bags here, with their weight. The allotment says how many kilos go; the bags
> say *which* yarn physically went — so when fabric comes back short, you trace it to a spinner and a
> challan, not to a guess."

9. A bag cannot go out twice:

> "A bag cannot be issued on two allotments. And if the storekeeper ticks the wrong one, Take Back
> undoes it."

### 4d · The paper the knitter signs
10. Press **PDF** on the allotment. Show **Bags Issued**, the weight, and the **bag-by-bag table** with
    each bag's receiving challan and lot.

> "And this is the gate pass. It says how many bags, what they weigh, and for every bag the challan it
> came in on. The knitter signs for named bags, not for a total."

### 4e · Totals per fabric development
11. On the Garment Plan → **Yarn Allotted to Knitter**, point at **Bags Allotted** and **Yarn
    Allotted**.

> "And your last line — the total yarn issued to the knitter for the relevant fabric development. Bags
> and kilos, per order."

---

## Closing (45 seconds)

> "All four requirements, in your numbering. One hundred and eighty-three automated tests behind it,
> and they pass both on an upgrade of an existing database and on a clean install — so nothing breaks
> when you update."

Then two things to say before they find them:

> "Two things I want to flag myself. One — your 10/S summary line reads 600 received, but the delivery
> rows under it add up to 700. The system adds up the deliveries, so it will not match that summary
> line; worth checking which is right before anyone calls it a bug. Two — your cutting sheet has Issue
> Print and Receive Print as a separate send-out. The system already has a printing stage, and I did
> not want to build it twice, so let us walk through yours and see if it fits."

> "Anything that is still wrong, send it the way you sent these four. That is what made this version."

---

## If something goes wrong while recording

| Problem | Why | Do this |
|---|---|---|
| **Register Yarn Bags** not on the receipt | bags already registered — the button hides | use **WH/IN/00014**, kept clear for this; or re-seed |
| Button does nothing | receipt is not **Done** | validate it first — the point is registering what arrived |
| No bags created | that yarn has no bag size | set the packaging on the yarn line, or **Bag or Cone Size** on the product |
| Challan number refused | already used against that same supplier | that is the check working — use another number, or another partner |
| A field or tab is missing | database on an older version | stop the server, `bash tools/run.sh garment_demo -u dotbd_garment_planning`, start again |
| Want a clean second take | — | `bash tools/shell.sh garment_demo < tools/seed_video_demo.py` |

---

## One-paragraph summary, if they want it in writing

> Requirement 1: Create New Revision now recalculates the yarn, fabric, dyeing and cutting figures by
> itself, never duplicates a plan, and leaves existing purchase orders alone. Requirement 2: the fabric
> a knitter sends back fills Actual Fabric on the allotment automatically, shared over the yarns by
> kilos issued, with the variance against expected. Requirement 3: a challan number and date on yarn
> receipts, knitter deliveries and the allotment, unique per supplier, with a From Challans list, a
> Yarn Allotted to Knitter tab on the order, a Challans tab showing both directions of a partial
> delivery, a Challan Register that searches either end of the thread, and the number printed on the
> allotment, bag register and roll register. Requirement 4: bags registered from the quantity actually
> received on each challan with numbering that continues across deliveries, bags ticked and issued to
> the knitter with the count and weight on the allotment and on its PDF, and bag and kilo totals per
> order.
