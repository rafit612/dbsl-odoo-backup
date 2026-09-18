# Live Build — create everything in front of the client

> This sheet is **Part 4 of `Demonstration_Guide.md`**, printed on its own so you can hold it while you click.
> It is generated from that guide (`python3 tools/build_live_build_sheet.py`), so the two always say the same
> thing. The business story, the setup, the reports, the coverage tables and the Q&A are in the full guide.

## The demonstration, step by step

**Start from an empty database.** Only the module installed. No products, no customers, nothing. You create
everything while they watch — that is what makes them believe the numbers.

**The order we will build:** customer **ABC Company** (Germany) orders **600 polo shirts** — 2 colours (Navy, White)
× 3 sizes (S, M, L) × 100 pieces — at 6.50 each = **USD 3,900**.

Every step below is: **where to click → what to type → why → what you will see.** Every number was produced on an
empty database on 17 September 2026 with module 19.0.3.7.0, and the same run is scripted in
`tools/demo_from_scratch.py` if you ever need to rebuild it in two minutes. Steps marked ★ are the ones to keep if
you only have 25 minutes.

---

## Step 1 — Create the customer ★

1. Go to **Contacts** → click **New**.
2. Tick **Company**.
3. Name: **ABC Company**. Country: **Germany**.
4. Click **Save**.

> **Why:** this is the buyer who sent the order. Every cost, every document and the profit at the end will hang on
> his name. Without him in the system, nothing else can be created.

**You will see:** a contact card for ABC Company.

## Step 2 — Create the five suppliers ★

Same screen, five more times. On each one open the **Garments** tab and set the **Vendor Role**:

| Name | Vendor Role | Why we need him |
|---|---|---|
| Star Yarn Traders | Yarn Supplier | sells the yarn |
| Knit Point Ltd | Knitter | turns yarn into grey fabric |
| Colour Dyeing Mills | Dye Mill | dyes the fabric |
| Fine Embroidery | — | does the embroidery on the cut panels |
| Trims House | Accessory Supplier | labels, thread, polybags, cartons |

> **Why the role:** the role is what makes a vendor appear in the right place — only knitters in the knitter field,
> only dye mills in the dyeing plan. It stops people picking the wrong supplier.

## Step 3 — Create the colours and sizes ★

1. Go to **Inventory → Configuration → Attributes**.
2. Open **Colour** → add values **Navy** and **White** → Save.
3. Open **Size** → add values **S**, **M**, **L** (in that order) → Save.

> **Why:** a garment order is always colour × size. Everything after this — the order grid, the dyeing plan, the
> cutting plan, the packing list — is built on these two lists.

**You will see:** Colour with 2 values, Size with 3 values.

## Step 4 — Create the fabric quality ★

1. Go to **Garments → Configuration → Fabric Qualities** → **New**.
2. Name: **Polo Fabric 170 GSM**. Construction: **24s single jersey**. Count: **24/1**.
3. GSM: **170**. Width: **62**. GSM tolerance: **5**. Width tolerance: **1**.
4. Save.

> **Why:** this is what "good fabric" means for this order. When the fabric arrives, the system compares each roll
> with these numbers and tells the inspector whether it is inside tolerance. Without it, everybody argues.

## Step 5 — Create the yarn packaging

1. **Garments → Configuration → Yarn Packaging** → **New**.
2. Name: **Cotton bag 100 lbs**. Standard weight: **100**. Unit: **lb** — **pick it from the list**, do not type a
   new one. Cones: **20**. Save.

**You will see:** the line shows **45.36 kg**.

> **Why:** the spinner quotes in pounds, the store weighs in kilos. The system converts once, here, and then counts
> bags correctly everywhere else.
>
> **Careful — the one trap in this screen:** Odoo ships the pound *archived*, so in a plain database the dropdown
> looks empty and Odoo offers *Create "lb"*. A unit created that way is not a weight and converts to nothing.
> Installing this module activates **lb** and **oz**, so the real unit is in the list. If you ever pick a unit that
> is not a weight, the system now refuses and tells you to choose kg, g, lb, oz or ton.

## Step 6 — Create the carton type

1. **Garments → Configuration → Carton Types** → **New**.
2. Name: **Export carton 60×40×30**. Length **60**, width **40**, height **30** cm. Empty weight: **0.8**.
   Pieces per carton: **50**. Save.

**You will see:** **0.072 CBM** calculated.

> **Why:** the forwarder charges on volume and the bank reads the carton count. Both come from this one line.

## Step 7 — Create three defects

1. **Garments → Configuration → Defects** → **New**, three times:
   **Hole** (Fabric), **Shade variation** (Dyeing), **Miss stitch** (Garment).

> **Why:** when something is rejected, the inspector picks a reason from this list instead of writing free text.
> Later you can count how many holes came from which mill.

## Step 8 — Set the losses ★

1. **Garments → Configuration → Loss Formulas** → open the one created at install.
2. Knitting **3 %**, Dyeing **8 %**, Cutting **2 %**, Method **Gross up**. Save.
3. **Garments → Configuration → Wastage Rules** → **New**: Process **Knitting**, Vendor **Knit Point Ltd**,
   Percentage **5**. Save.

> **Why:** every factory loses material at every stage. These numbers are the agreement. The rule on the second line
> says *this* knitter is allowed 5 % instead of the normal 3 % — and you will see the system use 5 % for him in
> Step 16, without anybody remembering it.
>
> **Why "gross up" and not "+3 %":** to get 100 kg out of a knitter who loses 3 %, you send 100 ÷ 0.97 = 103.09 kg,
> not 103 kg. Small difference, wrong every time, on every order.

## Step 9 — Set the work centre rates

1. **Manufacturing → Configuration → Work Centers**.
2. Cutting **4.00**/hour, Sewing **3.50**, Quality **3.00**, Packing **2.50**. Save.

> **Why:** without an hourly cost the labour in the garment cost is zero, and the client will ask about it.

---

## Step 10 — Create the two yarns ★

**Inventory → Products → New**, twice. Unit of measure **kg**, and on the **Garments** tab set **Garment Item
Type = Yarn**:

| Name | Count | Content | Cost | Purchase tab: vendor / price |
|---|---|---|---|---|
| Cotton Yarn 24/1 | 24/1 | 100% Cotton | 3.50 | Star Yarn Traders / 3.50 |
| Polyester Yarn 150D | 150D | 100% Polyester | 2.10 | Star Yarn Traders / 2.10 |

> **Why the item type:** it is the switch that tells the module "this is yarn". It decides where the product can be
> used and which plan it belongs to.

## Step 11 — Create the grey fabric ★

1. **Inventory → Products → New**. Name **Grey Polo Fabric**, unit **kg**.
2. Garments tab: Item Type **Grey Fabric**, Fabric Quality **Polo Fabric 170 GSM**.
3. In **Yarn Composition** add two lines: **Cotton Yarn 24/1 – 90 %**, **Polyester Yarn 150D – 10 %**.
4. Purchase tab: **Knit Point Ltd**, price **0.60** per kg. Save.

> **Why the composition:** this is what turns "I need 130 kg of fabric" into "buy 123.57 kg cotton and 13.73 kg
> polyester". It must add up to 100 % — the system refuses to save otherwise.

## Step 12 — Create the dyed fabric ★

1. **New** product **Dyed Polo Fabric**, unit **kg**.
2. Garments tab: Item Type **Dyed Fabric**, **Grey Fabric = Grey Polo Fabric**, Fabric Quality as above.
3. Attributes tab: **Colour → Navy, White**.
4. Purchase tab: **Colour Dyeing Mills**, price **1.30** per kg. Save.

**You will see:** Odoo creates **2 variants** — Navy and White.

> **Why link the grey fabric:** the dyeing plan needs to know what to send to the mill. This link is how it knows.

## Step 13 — Create the trims and packing

**New** product, unit **Units**, vendor **Trims House**, item type **Accessory** (last two: **Packing Material**):

| Name | Cost |
|---|---|
| Main Label | 0.03 |
| Care Label | 0.01 |
| Size Label S / M / L | 0.01 each |
| Sewing Thread 5000 m | 1.10 |
| Polybag | 0.02 |
| Export Carton 5-ply | 0.85 |

> **Why:** a garment is not only fabric. These are what the buyer's price includes and what the store must have
> ready before sewing starts.

## Step 14 — Create the garment ★

1. **Inventory → Products → New**. Name **Polo Shirt PS-100**, unit **Units**, sales price **6.50**.
2. Garments tab: Item Type **Garment**.
3. Attributes tab: **Colour → Navy, White** and **Size → S, M, L**.
4. Save.

**You will see:** **6 variants**, and the product switches itself to the **order grid** with the
**Replenish on Order (MTO) + Manufacture** routes.

> **Why:** one product, six variants. The salesman types a grid instead of six product codes, and each variant gets
> its own production order later.

5. Still on the **Garments** tab, fill **Fabric Consumption**:

| Fabric | Size | kg per piece |
|---|---|---|
| Dyed Polo Fabric | S | 0.18 |
| Dyed Polo Fabric | M | 0.20 |
| Dyed Polo Fabric | L | 0.22 |

> **Why:** this is the single most important table in the system. Everything — fabric, grey fabric, yarn, bags,
> money — is calculated backwards from these three numbers.

6. Fill **Accessory Rules**:

| Component | Method | Factor | Pack size | Rounding | Only size |
|---|---|---|---|---|---|
| Main Label | Per piece | 1 | | | |
| Care Label | Per piece | 1 | | | |
| Sewing Thread 5000 m | Consumption | 150 | 5000 | Round up | |
| Polybag (packing) | Per piece | 1 | | | |
| Export Carton 5-ply (packing) | Per piece | 1 | 50 | Round up | |
| Size Label S / M / L | Per piece | 1 | | | S / M / L |

> **Why the rounding:** thread comes in 5,000 m cones and cartons hold 50 pieces. You cannot buy 0.7 of a cone, so
> the system always rounds those up. **Why "only size":** the S label goes only on the S shirts.

---

## Step 15 — Enter the buyer's order ★

1. Go to **Sales** → **Orders → New**.
2. **Customer**: **ABC Company**.
   > **Why:** the whole order, its costs and its profit will sit under this customer.
3. **Customer Reference**: **ABC-PO-5501**.
   > **Why:** this is *his* PO number. He will quote it in every email; your invoice and packing list must show it.
4. **Delivery Date**: today + 45 days.
   > **Why:** the whole factory calendar is counted backwards from this date.
5. **Order Lines → Add a product → Polo Shirt PS-100**. The **colour × size grid** opens → type **100** in all six
   boxes → Confirm the grid.
   > **Why:** one line per colour and size. This grid is the order, and it becomes the cutting plan and the packing
   > list later.
6. Open the **Other Information** tab → tick **Export Order** → **Export Country: Germany**,
   **Export Reference: EXP-2026-014**, **Cost Centre: EXPORT-DE**, **Shipment / Container: MSKU7712345**,
   **LC Contract: LC-2026-0142**.
   > **Why the LC number here, on the order:** the letter of credit is the payment promise for *this* order. Keeping
   > it on the order means every later document — packing list, delivery, invoice — can carry the same reference, and
   > the bank pays without questions. It is not a company setting, because every order has its own LC.
7. Click **Confirm**.

**You will see:**

| | |
|---|---|
| Order | **S00001** — 6 lines × 100 = **600 pieces = 50 dozen** = **USD 3,900.00** |
| Created by itself | Garment Plan **GP/2026/0001**, project **S00001 - ABC Company** with **13 activities**, cost centre **EXPORT/ABC-COMPANY/S00001**, 6 draft manufacturing orders |

> **Say this:** *"I pressed Confirm once. The plan, the factory calendar, the cost centre and six production orders
> already exist. Nobody typed them."*

## Step 16 — Open the plan and generate the stage plans ★

1. On the order click the **Garment Plan** smart button.
2. Click **Generate Stage Plans**.

**You will see:** four documents — **GFP/2026/0001** (yarn & fabric), **GDP/2026/0001** (dyeing),
**GCP/2026/0001** (cutting), **GFB/2026/0001** (final BOM) — and the first calculation:

> dyed fabric needed **120.00 kg** → grey fabric needed **130.43 kg** (120 ÷ 0.92, the 8 % dyeing loss)

> **Why:** 600 shirts × their size consumption = 120 kg of dyed fabric. The dye mill loses 8 %, so the knitter must
> deliver 130.43 kg. The client sees his own arithmetic appear.

## Step 17 — Yarn requirement and purchase ★

1. Open **GFP/2026/0001**.
2. Tick **Subcontract Knitting** → **Knitter: Knit Point Ltd**.
3. Fill the dates: procurement today, deadline +10 days, production +15, completion +20.
4. Click **Recalculate from Yarn Composition**.

**You will see:**

| | |
|---|---|
| Knitting loss | **5 %** — the rule for this knitter, not the standard 3 % |
| Yarn required | **137.30 kg** (130.43 ÷ 0.95) |
| Cotton Yarn 24/1 (90 %) | **123.57 kg**, with wastage **129.75 kg**, bag 45.36 kg → **3 bags** |
| Polyester Yarn 150D (10 %) | **13.73 kg**, with wastage **14.42 kg** → **1 bag** |

5. On both yarn lines set **Vendor: Star Yarn Traders** and the deadline; on the cotton line set
   **Packaging: Cotton bag 100 lbs**.
6. Click **Check Stock** → free stock is 0, so the system says buy everything.
7. Click **Submit**, then **Approve** (as a manager).

**You will see:** purchase **P00001** to Star Yarn Traders, **461.38** before tax, for **123.58 kg** cotton and
**13.74 kg** polyester — a hundredth above the plan figures, because the module buys what the knitting BOM will
actually consume; buying the plan figure to the last decimal leaves the transfer to the knitter unreservable.

8. Open the purchase → **Confirm Order** → **Receive** → **Validate**.

**You will see:** 123.58 kg cotton and 13.74 kg polyester in stock.

> **Why the approval step:** a planner prepares, a manager approves. Try pressing Approve as the planner user —
> the system refuses. That is the control the client's document asks for.

## Step 18 — Weigh the bags, allocate the yarn ★

1. On the same plan click **Bag Register**.

**You will see:** **4 bags** with their standard weights (3 × 45.36 + 1 × 25).

2. Type the actual weights, and make one bag **0.7 kg short**.

**You will see:** standard 137.30, weighed **136.60**, difference **−0.70 kg**.

> **Why:** that 0.70 kg is money. Now it is on a document with the spinner's name, not in somebody's memory.

3. Click **Allocate Yarn** → a document **GYA/2026/0001** opens with every yarn → click **Issue to Knitter**.
4. When the knitter reports back, type the actual fabric he returned.

**You will see:** allocated **137.30**, expected **130.43** (at 5 %), actual **131.81** → variance **+1.38 kg**.

> **Why:** this is how you know whether a knitter is good, in kilos, per order.

## Step 19 — Knitting and the roll register ★

1. Click **Generate Fabric BOM** → then **Start Knitting**.

**You will see:** purchase **P00002** to Knit Point Ltd, **78.26** before tax.

2. **Confirm** it. Odoo creates the transfer that sends the yarn to the knitter — validate it.
3. Receive **130.44 kg** of grey fabric (what the order says — it covers both dyeing lots) and validate.
4. In the Tracking box type **Wastage 1.20 kg**.
5. Click **Roll Register** → **7 rolls** of 20 kg appear. Type GSM **171** and width **62** on six of them, and
   **GSM 196** on the last one.
6. **Now inspect them:** on the six good rolls press the **✓ (Approve)** button at the end of the row; on roll 007
   press **✗ (Reject)** and pick the defect **Hole**.

**You will see:** roll 007 shows **not within tolerance** (170 ± 5); the *Result* column goes from *To Inspect* to
**Approved** / **Rejected**, and the plan totals become approved **120.00 kg**, rejected **10.44 kg**.

> **Do not skip step 6.** A roll that stays *To Inspect* counts as neither approved nor rejected, and the dye mill
> order in Step 20 will refuse to start — that gate is the point of the roll register. The message tells you exactly
> which tab to go back to.

> **Why:** fabric is bought and claimed roll by roll. A light roll caught here is a claim; the same roll found at
> cutting is your loss.

## Step 20 — Dyeing ★

1. **Garments → Configuration → Lab Dips** → New, one per colour (LD-2026-NAVY, LD-2026-WHITE), dye mill
   **Colour Dyeing Mills** → **Approve** both.
   > **Why:** the buyer approves a small swatch before bulk dyeing. Dyeing 120 kg against an unapproved shade is how
   > factories lose an order.
2. Open **GDP/2026/0001** → Dye Mill **Colour Dyeing Mills**, deadline +28 days.
3. On each colour line pick its **Lab Dip** → **Approve** → **Create Dye-Mill Order**.

**You will see:** purchase **P00003**, **156.00** before tax.

> **If you get "No grey fabric roll … is approved yet":** you have not finished step 19.6 — go back to the
> Yarn & Fabric Plan → *Grey Fabric Rolls* and press **✓** on the rolls you accept. This is the module protecting
> you: fabric that failed inspection never reaches the dye mill. Show it to the client as a feature, then approve
> the rolls and press the button again.

4. **Confirm** it, validate the grey fabric going out, then receive the dyed fabric.

**You will see:** grey sent **130.44**, dyed received **120.00**, wastage **10.44 kg** against **10.44 allowed** —
exactly the 8 % agreed.

5. Click **Roll Register** again for the dyed rolls: **6 rolls**, type the shade per colour, all **Approved**.

## Step 21 — Final BOM and the cost ★

1. Open **GFB/2026/0001** → **Other Cost per Dozen: 3.60** → click **Generate BOM**.
2. On the BOM operations type the minutes per 100 pieces: Cutting **120**, Sewing **900**, Quality **120**,
   Packing **60**.
3. Click **Compute Cost**.

**You will see:**

| Cost per piece | |
|---|---|
| Material | 0.77 |
| Subcontracting | 0.36 |
| Labour | 0.70 |
| Other | 0.30 |
| **Total** | **2.13 per piece · 25.56 per dozen** — sold at 6.50 |

4. **Submit → Approve → Release**.

**You will see:** the **6 manufacturing orders** are confirmed and material reserved.

> **Why release:** until a manager releases, nothing starts on the floor. This is the gate between planning and
> production.

## Step 21b — Buy the trims and packing materials ★

The Final BOM now says exactly what each garment needs. Nothing of it is in your store yet — you created the
products in Step 13 but never bought them. **Without this step the production orders in Step 24 will say
*Not Available*.**

1. **Purchase → Orders → New** → Vendor **Trims House**.
2. Add the lines (these are the quantities the BOM asks for, for 600 shirts):

| Product | Quantity | Where the number comes from |
|---|---|---|
| Main Label | 600 | 1 per piece |
| Care Label | 600 | 1 per piece |
| Polybag | 600 | 1 per piece |
| Size Label S | 200 | 1 per S piece (100 Navy + 100 White) |
| Size Label M | 200 | |
| Size Label L | 200 | |
| Sewing Thread 5000 m | 18 | 150 m per piece → 90,000 m → 18 cones, rounded up |
| Export Carton 5-ply | 12 | 50 pieces per carton |

3. Open the tab **Other Information** → set **Project** = the order project *S00001 - ABC Company*.
   > **Why:** this is what makes a purchase typed by hand belong to this order. The plan picks it up, and the cost
   > appears in the order's profit in Step 26. Without it the trims are just "general purchases".
4. **Confirm Order** → **Receive** → **Validate**.

**You will see:** the purchase on the Garment Plan's *Purchases* button, and the trims in stock.

> **Faster, if you are short of time:** Inventory → Products → each trim → **Update Quantity**. It puts stock in
> without a purchase — fine for a demo, but then the client does not see the trim cost on the order.

## Step 22 — Cutting, marker and bundles ★

This screen has three boxes. Do them in this order and read the result out loud — this is the step the client's
document cares about most.

### 22a. Open and approve

1. Open **GCP/2026/0001** → click **Approve**.

### 22b. How many pieces were cut — tab *Colour x Size*

2. On **every** line type **Actual Cut = 102**.
   > **Why 102 and not 100:** a cutter always cuts a few extra, because some pieces will be spoiled later. The
   > system keeps *excess* separate from *good*, so nobody delivers 102 and bills 100.
3. On the two **M** lines type **Rejected = 1**.
   > **Why:** two pieces were cut wrong. Rejected is not the same as excess: rejected fabric is *lost*, excess is
   > still good fabric in the form of extra garments.

**You will see:** required **600**, cut **612**, good **610**, excess **10**, rejected **2**.

### 22c. The fabric — the reconciliation box

Now four numbers to type. This is the part that catches missing fabric:

| Type this | Value | Why |
|---|---|---|
| **Opening Fabric** | **6.40** | fabric left over from the previous order, already in the store. Without it there are only 120 kg here, and 612 pieces need more than that |
| **Cutting Wastage** | **2.40** | end bits and marker loss — fabric that is gone, but not as garments |
| **Fabric Issued** | **126.40** | what the store actually handed to the cutting floor |
| **Fabric Returned** | **1.60** | what the cutting floor gave back when the job was finished |

**You will see** the system fill the rest:

| Line on screen | Value | What it means |
|---|---|---|
| Received from Dyeing | 120.00 | came from the dyeing plan by itself |
| Available | **126.40** | opening 6.40 + received 120.00 |
| Consumed (good pieces) | **122.00** | 610 good pieces × their size consumption |
| Rejection | **0.40** | the 2 rejected pieces × 0.20 kg |
| **Remaining** | **1.60** | available − consumed − wastage − rejection = what is still in the store |
| **Issue Variance** | **0.00** | issued − consumed − wastage − rejection − returned. **Zero means every kilo is accounted for** |
| Allowed Wastage / Expected | 2 % / **2.53** | the cutting rule applied to what was issued |
| **Wastage Variance** | **−0.13** | we wasted 0.13 kg *less* than the rule allows |

> **Say this:** *"Available minus consumed minus wastage minus rejection equals what is left — 1.60 kg. And what I
> issued equals what came back as garments, waste, rejects and returns: variance zero. If somebody walked out with
> 5 kg of fabric, this line would say −5."*

> **If Remaining goes red (negative):** the floor cut more pieces than the fabric on hand can make. That is the
> system telling the truth, not an error — either the opening fabric is missing, or somebody cut more than planned.

### 22d. The marker — tab *Markers*   *(optional: skip it if you are short of time)*

**First explain what a marker is — in one breath:**

> *"Fabric is not cut piece by piece. The cutter spreads 40 layers of fabric on a long table, puts one paper
> pattern on top — that pattern is the marker — and cuts through all 40 layers at once. If the pattern holds
> 1 small + 2 medium + 1 large, then one cut gives 4 garments per layer, 160 garments in total."*

**Then create it. The marker screen has two parts: the fields at the top, and the size ratio table below them.**

This is what the form looks like — the names in **bold** are exactly the labels on your screen:

```
┌─ Marker ───────────────────────────────────────────────────────────────────────┐
│  Marker No.        MK-01          │  Layers (plies)          40                │
│  Colour            Navy           │  Marker Efficiency (%)   86.00             │
│  Fabric            Dyed Polo…     │  Pieces per Layer        4    (calculated) │
│  Lay Length (m)    6.00           │  Pieces Cut              160  (calculated) │
│  Marker Width (in) 62.00          │  Fabric Used (kg)        24.00             │
│                                   │  KG per Piece            0.1500 (calculated)│
├────────────────────────────────────────────────────────────────────────────────┤
│  Size Ratio of One Layer                                                       │
│    Size   Pieces of this Size                                                  │
│    S      1                                                                    │
│    M      2                                                                    │
│    L      1                                                                    │
└────────────────────────────────────────────────────────────────────────────────┘
```

1. Tab **Markers** → click **Add a line** → **the form above opens** (it does not fit in one row, which is why the
   ratio cannot be typed in the list).
2. Fill the fields at the top:

| Field label on screen | Type this | What it means |
|---|---|---|
| **Marker No.** | MK-01 | your own number for this lay |
| **Colour** | Navy | one lay is one colour |
| **Fabric** | Dyed Polo Fabric (Navy) | which fabric is on the table (optional) |
| **Lay Length (m)** | 6.00 | how long the fabric lay on the table is |
| **Marker Width (inch)** | 62.00 | the fabric width the pattern was made for |
| **Layers (plies)** | 40 | how many layers of fabric are spread on the table |
| **Marker Efficiency (%)** | 86.00 | how much of the fabric the pattern covers; the rest is the gaps between the pieces |
| **Fabric Used (kg)** | 24.00 | what this whole lay weighed |

3. Below them, in the table **Size Ratio of One Layer**, click *Add a line* three times:

| Size | Pieces of this Size |
|---|---|
| S | 1 |
| M | 2 |
| L | 1 |

4. Click **Save**.

**You will see three fields fill themselves:**

| Field label on screen | Value | How it is calculated |
|---|---|---|
| **Pieces per Layer** | **4** | 1 + 2 + 1 from the ratio table |
| **Pieces Cut** | **160** | 4 × 40 layers |
| **KG per Piece** | **0.1500** | 24.00 kg ÷ 160 pieces |

> **Why it matters:** 0.1500 kg is what this lay *really* used per piece. Your plan assumed 0.18–0.22 kg per piece.
> That comparison is how a cutting manager finds out whether his consumption figures are honest.

> **If the marker shows Pieces Cut 0:** the **Size Ratio of One Layer** table is empty. The list column *Size Ratio*
> will say **"no size ratio yet"** and the form shows an orange warning. Open the marker and add the three rows.

> **The list columns are narrow** — Odoo cuts the names (*Lay Length (…*, *Marker Widt…*, *Marker Effici…*). Hover
> over a column title to read the full name, or open the marker to see them all.

### 22e. Close the stage

7. **Complete Cutting** → **Post to Production Orders** → **Reconcile** → **Register Cut Pieces**.

**You will see:** **36 bundles** holding **612 pieces**, each sitting in the **WH/Cutting** location; the rejected
pieces' fabric is scrapped against the production order.

> **Why bundles:** between cutting and sewing the panels are the most expensive thing in the factory and the easiest
> to lose. Now every bundle has a number and an address.

## Step 23 — Embroidery ★   *(optional stage — skip it if the garment has no embroidery)*

**What this stage is:** the cut panels leave your factory, go to an embroidery house, and come back embroidered.
They leave as **pieces**, not kilos. Everything here is about counting them out and counting them back in.

### 23a. Create the plan

1. **Garments → Embroidery / Printing → Embroidery / Printing Plans → New**.
2. Fill the header:

| Field label on screen | Type this | Why |
|---|---|---|
| **Garment Plan** | GP/2026/0001 | which order these panels belong to. Sales Order and Customer fill themselves |
| **Process** | Embroidery | the same screen also handles Printing and Washing |
| **Process Type** | *(leave empty, or pick one)* | your own list from Configuration → Process Types, e.g. *Flat embroidery* |
| **Vendor** | Fine Embroidery | who does the work |
| **Service** | *(leave empty)* | the service product used on the purchase order; empty means the module uses one called *Embroidery* |
| **Deadline** | today + 32 days | when the panels must be back |

3. **Save** (the cloud icon, or Ctrl+S).

> **Why save first:** the next button reads the order lines of the plan, so the document must exist.

### 23b. Fill the table with the order's colours and sizes

4. Press **Add Colours & Sizes** in the header.

**You will see:** the *Colour x Size* table fills with **6 lines** — Navy S/M/L and White S/M/L — each with
**Planned = 100**, taken from the order.

> **Do not add lines by hand.** Each line must point at a line of the order (the *Order Line* column). The button
> does that for you. If the table is empty, the blue box on the tab tells you which button to press.

5. In the **Rate per Piece** column type **0.30** on every line.
   > **Why:** this is what the vendor charges per piece. The *Cost* column and the purchase order come from it.

### 23c. Send the vendor order

6. Press **Approve** (manager), then **Create Vendor Order**.

**You will see:** purchase **P00004** to Fine Embroidery, **180.00** before tax (600 pieces × 0.30), carrying the
Garment Plan, the Sales Order and the order Project — so this cost lands on this order's profit.

### 23d. Count the panels out, and back in

7. When the bundles leave, type in each line:

| Column | Value | Meaning |
|---|---|---|
| **Sent** | 100 | pieces that physically left the factory |
| **Sent On** | today | the date they left |

**You will see:** the status bar moves from *Approved* to **Sent to Vendor**.

8. When they come back, the quickest way is the header button **Receive All**: it fills **Received = Sent −
   Rejected** on every open line and stamps today's date. Or type it by hand on each line:

| Column | Navy S / M / L, White S / M | White L (and the second L line) | Meaning |
|---|---|---|---|
| **Received** | 100 | **98** | good pieces that came back |
| **Rejected** | 0 | **2** | spoiled by the vendor |
| **Defects** | — | Miss stitch | what was wrong |
| **Quality** | Approved | Approved | your inspection result |
| **Received On** | today | today | when they came back |

**You will see:**

| | |
|---|---|
| Sent Pcs | **600** |
| Received Pcs | **596** |
| Rejected Pcs | **4** |
| Balance | **0** — nothing is still sitting at the vendor |
| Process Cost | **178.80** (596 good pieces × 0.30 — you pay for what came back) |
| Status | moves by itself to **Received** |

> **Received is the column between *Sent* and *Rejected*.** **Received + Rejected must equal Sent** — otherwise the
> difference stays in **Balance**, which means the system still believes those pieces are at the vendor. The blue
> box on the tab says the same thing while any line is still open.

> **Why Balance matters:** if you sent 600 and only 560 came back, Balance says **40**. That is 40 garments you
> cannot sew, found today instead of at packing time.

### 23e. Print it

9. Press **PDF** — the sheet that travels with the bundles and that the vendor signs.

## Step 24 — Production ★

### 24a. Find *your* six orders

The menu shows the manufacturing orders of **every** garment order in the database, so first find yours:

| Way | Where to click |
|---|---|
| **From the order (simplest)** | on the **Garment Plan**, the smart button **Production** at the top right. It opens only this order's orders |
| From the menu | **Garments → Production → Manufacturing Orders** — the list is **grouped by Garment Plan**, so open the group **GP/2026/0001**. There is a *Garment Plan* column and a *Garment Plan* filter in the search box too |
| Work orders only | **Garments → Production → Work Orders** |

> **Why your plan shows a bigger count than 6:** knitting and dyeing are subcontracting, and Odoo creates a
> manufacturing order at the subcontractor for each of them. Six of the orders are your garments; the others belong
> to the knitter and the dye mill. Say that before the client asks.

### 24b. Why some orders say *Draft*

An order is **Draft** until its **Final BOM is released** (Step 21). Draft means "planned, not started": no work
orders yet, no material reserved.

- Orders from **your** plan are **Confirmed** — you released the BOM in Step 21.
- Orders you may see in Draft belong to other, unfinished plans in the database.

> **This is the gate the client asked for:** nothing starts on the floor until a manager releases it.

### 24c. The list you are looking at is **orders**, not steps

This is the part everybody trips on, so say it out loud:

```
Garment Plan  GP/2026/0001
   ├── Manufacturing Order  Polo Shirt PS-100 (Navy, S)   ← one order per colour and size
   │        ├── Work order 1   Cutting
   │        ├── Work order 2   Sewing
   │        ├── Work order 3   Quality Check
   │        └── Work order 4   Packing
   ├── Manufacturing Order  Polo Shirt PS-100 (Navy, M)   → the same four steps
   ├── … four more …
   └── plus the knitting and dyeing orders at the subcontractors
```

**Cutting, Sewing, Quality Check and Packing are not six separate orders.** They are the four **work orders inside
each** manufacturing order. The list of orders shows colours and sizes; the four steps are one level down.

Two ways to see them:

| Way | What you get |
|---|---|
| Open one manufacturing order → tab **Work Orders** | the four steps of that one garment |
| **Garments → Production → Work Orders** | every step of every order, **grouped by manufacturing order**, so you read *Navy S: Cutting, Sewing, Quality Check, Packing*, then *Navy M: …* |

### 24d. Look inside one order

1. Open one of your orders, for example **Polo Shirt PS-100 (Navy, M)**.
2. Tab **Work Orders**: **Cutting → Sewing → Quality Check → Packing**, each on its work centre.
   > **Why:** these are the four stations on the floor. An operator starts and finishes them on a tablet
   > (Manufacturing → Shop Floor), and the minutes they take become the labour cost you saw in Step 21.
3. Tab **Components**: the fabric, labels, thread and polybag from the Final BOM, reserved for this order.

### 24e. The inspections — do them as a list, not one dialog at a time

When you press *Produce All*, Odoo opens the quality check of that order in a dialog (*Validate / Next*). With six
orders and several checkpoints that is a dozen dialogs, which looks terrible in a demonstration.

**Use a list instead.** Two ways:

| From | Where |
|---|---|
| One order | on the manufacturing order, the smart button **Inspections** — only that order's checks |
| All orders | **Garments → Quality → Quality Checks** |

1. The list opens on **To Do**, **grouped by manufacturing order**, so you see every inspection of the order in one
   place: what it is, which product, which order, who checked it and when. Filters: *To Do · Passed · Failed*, and
   group by status, order, transfer or checkpoint. (The Quality app's own list has the same filters now, plus a
   *Garment Orders* one to hide everything else.)
2. Tick the rows you have inspected (or the group's checkbox to take all of them).
3. **Actions → Pass selected checks** — or press **✓** on a single row, **✗** to fail one.

**You will see:** the rows turn green with your name and the date; failed ones turn red and the goods go to the
**Rejected** location.

> **Say it:** *"Every inspection is a record with a name and a date on it — not a tick in somebody's notebook.
> And the foreman can clear a whole order's checks in one action instead of twelve pop-ups."*

### 24f. Produce them

4. In the order set **Quantity Produced = 100** and press **Produce All** (or start and finish each work order).
   The **final garment inspection** appears as a quality check before the order closes.
5. Repeat for the other five orders.

**You will see:** 6 orders **Done**; on the Garment Plan the *Order Lines* tab shows **Produced 100** for every
colour and size, and **Finished Goods** turns green in the status strip.

### What *Not Available* means (you will see it, and it is not a bug)

**Component Status: Not Available** means Odoo cannot reserve everything the BOM asks for. Look at the
**Components** tab: each line says *Not Available* until that product is in stock.

| Line | Why it can be red | What to do |
|---|---|---|
| Main Label, Care Label, Size Label, Polybag, Thread, Carton | never bought | do **Step 21b** — buy them from Trims House and receive them |
| Dyed Polo Fabric | cutting already posted what it really consumed; the rest of the BOM quantity is still asked for | normal when you cut fewer pieces than the order quantity — produce the quantity you actually cut, or adjust the line |

After receiving the trims press **Check availability** on the order: the red turns to *Available* and **Produce All**
works.

> **Say it to the client:** *"The system refuses to pretend. It will not close a garment order while the labels are
> still at the supplier."*

## Step 25 — Packing and the export packing list ★

1. **Garments → Packing & Export → Packing Plans → New** → plan GP/2026/0001, carton **Export carton 60×40×30**,
   shipment date +44 days.
2. Click **Number the Cartons**. The 600 pieces are split colour by colour and size by size, 50 to a carton.
3. Now the weights. **Net KG is the weight of the garments inside one carton** — not the shipment. A polo shirt
   weighs 0.20 kg, so a carton of 50 holds 10 kg, and the 12 cartons together make 120 kg.
   You have two ways:
   - **the quick way (use this in the demonstration):** in the **Cartons** tab type **Weight per Garment (kg) =
     0.20**, then press **Estimate Weights** in the header. Every carton is filled at once (50 × 0.20 = 10.000).
   - **the store's way:** type the **Net KG** of each carton from the scale. The button never touches a carton
     that already has a weight, so a corrected carton stays corrected.

   **Gross KG** fills itself: net + the empty carton (0.8 kg) = 10.800.
4. **Mark Packed** → **Packing List PDF**.

**You will see:** **12 cartons** (600 ÷ 50), each net **10.0 kg** / gross **10.8 kg**, shipment net **120.0 kg**,
gross **129.6 kg** (12 × 0.8 kg of carton), **0.864 CBM**, and the PDF that goes to the bank and the forwarder.

> **Why the weight is not already on the product:** Odoo keeps `weight` on each **variant** — Black S, Black M,
> White L… For a polo in 2 colours × 3 sizes that is 6 products to edit before you can pack. The one number on
> the packing plan replaces them; if you do fill the variants (real garments differ by size), the button uses
> the variant weight and the plan number is only the fallback.

> **Why here and not in Excel:** these weights come from the same production data as everything else. An Excel
> packing list that disagrees with the invoice is how payment gets delayed.

## Step 26 — Delivery and invoice ★

Everything so far was in **Garments**. These last two documents are standard Odoo — the delivery lives in
**Inventory**, the invoice in **Sales / Accounting** — and you reach both **from the order**, without hunting in
those apps.

### 26a. Open the delivery

Three ways in, all the same document:

| From | Where to click |
|---|---|
| **The Garment Plan** | smart button **Transfers** at the top right → open the one whose type is *Delivery Orders* (`WH/OUT/…`) |
| The sales order | **Sales → Orders → S00001** → smart button **Delivery** |
| Inventory | **Inventory → Overview → Delivery Orders → To Do** → `WH/OUT/…` for ABC Company |

### 26b. Show the control (the part the client remembers)

1. On a line, set **Quantity** to **700** (more than the 600 you produced).
2. Press **Validate**.

**You will see:** the module refuses, and the message names the order, the colour and size, and how many were
really produced.

> **Why:** shipping more than you made makes the packing list, the invoice and the bill of lading disagree, and a
> letter of credit is paid against documents that agree. This block is the cheapest insurance in the whole system.

3. Put the quantity back to **100** per line (600 in total) and press **Validate**.

> **If a manager must ship anyway** (a genuine case: goods came back from another order), a user with the
> **Delivery Override** role can validate it. Log in as that user to show it — the block is a control, not a wall.

**You will see:** the delivery is **Done**, and on the Garment Plan *Delivery* turns green and the current stage
becomes **Delivered**.

### 26c. Invoice the order

1. Go back to the **sales order** (Garment Plan → smart button **Sales Order**, or Sales → Orders → S00001).
2. Press **Create Invoice** → keep *Regular invoice* → **Create Draft Invoice**.
3. On the draft invoice press **Confirm**.

**You will see:** invoice **INV/2026/00001** for **3,900.00**, and the sales order marked *Fully Invoiced*.

### 26d. The money, on one screen

On the Garment Plan press **Profitability** (or open the **Order Project**).

**You will see** the revenue of this order against everything you bought for it: yarn **461.38**, knitting
**78.26**, dyeing **156.00**, embroidery **180.00**, plus the trims from Step 21b, the labour of the work orders and
the *other cost per dozen* from the Final BOM.

> **Say it:** *"This is the number the factory usually finds out three months later from the accountant. Here it is
> the same day the order ships, per order, without anybody preparing a report."*

## Step 27 — The reports, with the numbers they just watched ★

**Garments → Reporting**:

| Open | They will see |
|---|---|
| **Wastage Analysis** | knitting allowed 6.52 kg, actual 1.20 → **−5.32**; dyeing allowed 10.44, actual 10.44 → **0.00**; cutting allowed 2.52, actual 2.40 → **−0.12** |
| **Production Tracking** | nine stage rows for this order, all **Completed** |
| **Vendor Performance** | Star Yarn 2 of 2 lines on time, Colour Dyeing 2 of 2, Knit Point 1 of 1 |
| **Yarn Bag Register** | the **−0.70 kg** claim on the spinner |
| **Fabric Roll Register** | roll 007 rejected at 196 GSM |
| Any of them | tick the rows → **Print** → PDF |

> **Say this:** *"Every number on these screens was typed by me in front of you, or calculated by the system from
> what I typed. Nothing came from a spreadsheet."*

---

## If you are short of time

- Do only the ★ steps: customer, vendors, colours/sizes, fabric quality, losses, the garment product, the order,
  the plan, yarn, bags, knitting + rolls, dyeing, cost, cutting, embroidery, packing, invoice, reports — about
  25 minutes.
- Or build the same order in two minutes with the script, then demonstrate on it:
  `tools/shell.sh <database> < tools/demo_from_scratch.py` — it types exactly the values in these steps.
- To start again: new database, install the module, back to Step 1.

## The five sentences to close with

1. *"Everything you saw came from an empty database — I typed it in front of you."*
2. *"Your yarn requirement was 137.30 kg because this knitter is allowed 5 %. Change the rule, the number changes."*
3. *"The short bag, the 196 GSM roll and the two rejected pieces all sit on documents with a supplier's name."*
4. *"The packing list your bank reads was built from production, not typed again."*
5. *"This order costs 2.13 a piece against 6.50 sold — and now you can see that for every order."*

---

## Alternative — if you must present on ready-made data

Twenty minutes only, or an audience that wants the wide view instead of the data entry? Load the demo database
(**Garments → Configuration → Load Demo Data**): nine orders, one at each stage, with bags, rolls, embroidery,
packing and a rejection already in place. Then walk the same stages on order **GP/2026/0009**:

| Open | Point at |
|---|---|
| Sales → S00009 | colour × size grid, export and LC fields, Garment Plan button |
| Garment Plan GP/2026/0009 | the nine-stage status strip, quantities per colour and size, smart buttons |
| Yarn & Fabric plan | yarn required, allowed wastage, bags, bag register, allocation variance |
| Roll register | GSM, width, tolerance, approved and rejected kilos |
| Dyeing plan | colour lines, lab dips, sent / received / wastage against the allowed % |
| Final BOM | cost per piece by material, subcontracting, labour, other |
| Cutting plan | cut, good, excess, rejected; issued / consumed / returned; markers; bundles |
| Embroidery plan | sent, received, rejected, cost |
| Packing plan | cartons, weights, CBM, packing list PDF |
| Dashboard | KPI cards, six charts, orders & shipments, quality, inventory, commercial, Summary PDF |
| Reporting | Production Tracking, Wastage Analysis, Vendor Performance |


## Step 28 — The management dashboard, to close the demonstration ★

Everything so far was one order, document by document. This is the screen the factory owner lives in.

1. **Garments → Dashboard**.
2. At the top: **date basis** (order plan created, or promised delivery) and a **quick range** (this month,
   last 30 days, or your own From/To). Then **Customer**, **Style**, **Season**, **Manager**, **Stage**,
   **Status** and **Compare by**. Press **Apply filters**.

   > **Why a date basis and not just a date:** "orders taken in September" and "orders promised in September"
   > are two different questions, and a factory owner asks both. The screen says which one it is showing.

3. **The six cards**: orders in view, produced, awaiting production, ready to ship, delivered, overdue
   deliveries. For the order you just built: **1 order · 600 produced · 0 awaiting · 0 ready · 600 delivered ·
   0 overdue**. Click any card to open those orders.
4. **The charts**, each with a *View values* table underneath (so nothing is trapped inside a picture):

   | Chart | Question | What this order shows |
   |---|---|---|
   | Bar — production & WIP | Ordered vs produced vs delivered, by your grouping | Delivered: 600 / 600 / 600 |
   | Doughnut — where orders are waiting | Which stage holds the orders | 1 order, stage *Delivered* |
   | Line — order intake by month | How much work came in each month | 2026-09: 600 pcs |
   | Bar — delivery lateness | How late are the open orders (not due, 1–7, 8–14, 15–30, 31+ days) | all zero, nothing open |
   | Doughnut — fabric inspection | Roll results | 12 approved, 1 rejected (roll 007) |
   | Scatter — order size vs completion | Do big orders finish slower? | one point; Pearson r needs 3+ orders |

5. **Orders & shipments** table: overdue first, with WIP and Ready per order, and a search box. Click the order
   number to open its plan. Shipment statuses sit above it (**Done: 1**).
6. **Quality & defects**: open decisions and defect counts, with a button into the rejection records.
7. **Inventory levels**: current internal stock per item and unit — deliberately **not** filtered by the order
   cohort, because stock is shared; the screen says so.
8. **Financial & commercial** (Garments Costing role only): order value **3,900.00 USD** and posted invoices
   **3,900.00**, each currency on its own line. Where the products carry no cost, the screen says the margin is
   the order value rather than pretending it is profit.
9. **Summary PDF** in the header prints exactly what is on screen, with the filters written at the top.

> **Say it to the client:** *"Every number here is the same record you watched us create. Nothing is typed twice,
> nothing is a separate spreadsheet — the dashboard is the factory, read from the other end."*
