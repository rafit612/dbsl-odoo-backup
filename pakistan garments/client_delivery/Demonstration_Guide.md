# Garments Planning & Production — Demonstration Guide (A to Z)

| | |
|---|---|
| What this is | The full script for demonstrating the module: from an empty Odoo, through configuration and master data, to a finished export order with its money and its documents |
| Who presents it | The partner's team (and, with the same script, the end client's own demonstration to the factory) |
| Module | `dotbd_garment_planning` **19.0.3.7.0** · Odoo 19 Enterprise · 135 automated tests green |
| Client documents covered | *Garments Manufactring Planning Module.docx* (42 sections) and *Detail Garmnets Development Project.docx* (84 points) — **all implemented**, point-by-point sheet: `Garments_83_Points_Status.pdf` |
| Demo database | 9 orders, one at every stage, loaded by a wizard in two minutes (Part 2.7) |
| Every number in this guide | Read from a live database on 16 September 2026; if your screen shows different numbers, your data differs — the method is the same |

**How to use this guide**

| You have | Present | Sections |
|---|---|---|
| 20 minutes (owner / CEO) | The story and the money | Part 1, then the ready-made database (end of Part 4), Part 5 dashboard, Part 7 |
| 60 minutes (management) | The whole order built live | Part 1 (short), Part 4 ★ steps, Part 5, Part 7 |
| Half a day (workshop) | Setup and master data too, then the whole order built live, with their own styles | Parts 2, 3, 4 (all), 5, 6 |
| The client asks "is everything in our document there?" | The coverage tables | Part 6 + the status PDF |

---

# Part 1 — The business first (never open the screen before this)

## 1.1 What this factory actually does

A knit-garment exporter takes an order from a foreign buyer — say **1,000 hoodies, 2 colours, 4 sizes, delivery in 60 days**
— and then buys **yarn**, has it **knitted** into grey fabric, **dyed** to the buyer's colour, **cut**, sometimes
**embroidered or printed**, **sewn**, **finished**, **packed into numbered cartons** and **shipped** against a letter of
credit. Most of those steps happen at **other companies** (spinner, knitter, dye mill, embroidery house), and the
factory's material is sitting in their buildings for weeks.

## 1.2 Where the money is lost — say these six sentences

| # | Leak | Typical size | What the module does about it |
|---|---|---|---|
| 1 | Yarn bags weigh less than the invoice says | 0.5–2 % of yarn value | **Bag register**: standard weight against actual weight, per bag number |
| 2 | The knitter returns less fabric than the yarn should give | 2–6 % of yarn | **Yarn allocation**: expected output from the rule, actual output, variance per knitter |
| 3 | The dye mill returns less, or off-shade | 6–10 % weight, plus rejects | **Dyeing plan** per colour + **dyed roll inspection** (shade, GSM, width) |
| 4 | Fabric is cut badly, or leftovers disappear | 2–5 % of fabric | **Cutting reconciliation**: issued, consumed, wastage, rejection, returned, remaining |
| 5 | Panels sent for embroidery never all come back | 1–3 % of pieces | **Embroidery plan**: sent, received, rejected, balance, cost |
| 6 | Wrong carton count or weight on the shipping documents | payment delayed or refused | **Packing list** built from the same numbers as production |

Then the closing line: *"Nobody in this business loses money in one big event. It goes out in half-percents, at six
places, in other people's factories. This software puts a number and a name on each of those six places."*

## 1.3 Why the controls exist (for the CEO, and for buyer audits)

| Question the CEO asks | The answer the software gives |
|---|---|
| "Am I being cheated by my suppliers?" | Bag weights, roll GSM and width, knitter yield, dye-mill loss — each per supplier, per order, compared with the agreed rule |
| "Where is my material right now?" | Every stage has its own location and its own document: yarn at the knitter, panels at the embroidery house, cartons in packing |
| "What did this order really earn?" | Order profitability: invoice value against yarn, knitting, dyeing, embroidery, trims, labour and other costs booked on the same order |
| "Will the bank pay me?" | The packing list, carton numbers and weights come from production, not from a separate spreadsheet |
| "Can I prove it if the buyer complains?" | Roll numbers, lots, inspections, rejection decisions, and who approved what — all kept with the document |

Buyers and their auditors (and export-market product rules in Europe and the US) ask for exactly these:
**traceability of material, records of inspection, declared subcontractors, and documents that agree with each other**.
Everything in this module is one of those four things.

## 1.4 The one-sentence architecture

> *"This is a planning and control tower built on top of standard Odoo. Yarn buying is a normal purchase order,
> knitting and dyeing are normal subcontracting, garments are normal manufacturing orders, the calendar is a normal
> project, shipping is a normal delivery. We never store a quantity twice — we plan it, and the standard document
> proves it."*

Say this early. It answers three objections at once: *is it standard?*, *will the accounts match?*, *can we upgrade?*

---

# Part 2 — Setup from zero (Odoo and the module)

## 2.1 What you need before installing

| | |
|---|---|
| Odoo | **19 Enterprise** (the module uses Enterprise project, quality and cost analysis) |
| Hosting | Own server or Odoo.sh (Odoo Online cannot host custom modules) |
| Apps | None by hand — the module's dependencies install Sales, Purchase, Inventory, Manufacturing, Subcontracting, Project, Quality, Accounting |
| Localisation | Install the country's accounting localisation **first**, then the module (no country, currency or tax is hard-coded here) |
| Users | One administrator to run the setup |

## 2.2 Install the module — and what it does by itself

Apps → *Update Apps List* → search **Garments Planning & Production** → **Activate**. Installation alone
(no consultant work) leaves the database with:

| Created / switched on | Verified in the demo database |
|---|---|
| Odoo settings needed by the flow | Product **variants**, **units of measure**, **lots & serial numbers**, **storage locations**, **multi-step routes**, **work orders**, **subcontracting**, **analytic accounting**, **quality** |
| Route **Replenish on Order (MTO)** activated, **resupply subcontractor** on every warehouse | `WH`: resupply subcontractor = yes |
| Stock locations per stage | `WH/Cutting`, `WH/Embroidery / Printing`, `WH/Sewing`, `WH/Finishing`, `WH/Packing`, `WH/Leftover Fabric`, `WH/Waste`, `WH/Rejected` |
| **Nine quality checkpoints** | yarn receipt, grey fabric receipt, dyed fabric receipt, cutting, embroidery, printing, sewing, final garment, packing |
| Attributes **Colour** and **Size**, four work centres (Cutting, Sewing, Quality, Packing) | ready to use |
| **Time & Action template** with 13 activities | Yarn Procurement → Knitting → Grey Fabric Inspection → Dyeing → Dyed Fabric Inspection → Cutting → Sewing → Embroidery → Printing → Finishing → Packing → Final Inspection → Dispatch |
| Document numbers | GP (plan), GFP (yarn & fabric), GDP (dyeing), GCP (cutting), GFB (final BOM), GYA (yarn allocation), GYR (yarn return), GEP (embroidery), PL (packing list), REJ (rejected goods) |
| **14 access roles** | listed in 2.6 |

> **Demo line:** *"I have installed nothing else and configured nothing yet — and the factory's locations, inspections,
> calendar and document numbers already exist. That is one day of consultant work that the client does not pay for."*

Re-running is safe: **Settings → Settings → Garments → the **Re-apply Garment Setup** button** creates nothing twice.

## 2.3 Settings → Garments, field by field

Settings → **Garments** (the module's own section). Show every field and say what it decides:

| Setting | Demo value | What it decides |
|---|---|---|
| Colour attribute / Size attribute | Colour / Size | Which product attribute means colour and which means size — everything colour × size depends on this |
| Loss Formula | *Standard Loss*: knitting 3 %, dyeing 8 %, cutting 0 %, method **gross up** | The default losses when no wastage rule matches |
| Default Yarn Bag Size | 25 kg | Bag count when a yarn has no packaging of its own |
| Standard Fabric Roll | 20 kg | How many rows the roll register opens for a receipt |
| Track Yarn and Fabric by Lot | off (one click to switch on) | Lot / batch numbers on yarn, grey and dyed fabric → full traceability to the garment |
| Create RFQs on Yarn Plan Approval | on | Approving the yarn plan creates the purchase requests automatically |
| Confirm Yarn Purchase Orders | off | Leave them as requests for the buyer to confirm |
| Delivery above Produced Quantity | **Block** | Nobody can ship more than was produced (an authorised role can override) |
| Rejected Goods Location | `WH/Rejected` | Where failed inspections put the goods |
| Receipt Quality Control | **Check on the receipt (1 step)** | Or *Receive → Quality Control → Store* (3 steps) for factories with an inspection area |
| Export Analytic Prefix | `EXPORT` | Order cost centres are named e.g. `EXPORT/NORDIC-APPAREL-AB/S00002` |
| T&A Template | Garment Order Time & Action | The 13 activities copied into every order |

> **Demo line:** *"Everything the client's document called 'the rules of the factory' is a setting here, not code.
> Changing a loss percentage or the delivery control is a click, not a change request."*

## 2.4 Warehouse, stock and locations

Inventory → Configuration → Warehouses → `WH`:

- **Reception**: one step (or three steps if the factory inspects in a separate area — switch it in Garments settings,
  and the inspections move to the Quality Control transfer by themselves).
- **Resupply subcontractor: yes** — this is what sends yarn to the knitter and grey fabric to the dye mill automatically
  when their purchase order is confirmed.
- **Locations** (Inventory → Configuration → Locations): the eight garment locations above, plus the standard
  `WH/Stock`. Show the client that *Leftover Fabric* and *Waste* are real places, not notes.

## 2.5 Odoo configuration that matters (and why)

| Odoo feature | Why the garment flow needs it |
|---|---|
| **Product variants** | one product, colour × size variants — the whole plan is colour × size |
| **Order grid (matrix)** on garments | the salesperson types quantities in a colour × size grid on the sales order |
| **Units of measure** | yarn in kg, sold in dozens, bags in LBS — the module converts |
| **Lots & serial numbers** | one switch turns on yarn → fabric → garment traceability |
| **Storage locations & multi-step routes** | stage locations, subcontractor resupply, rejected goods |
| **Work orders** | Cutting → Sewing → Quality → Packing on the production order, started and finished on the floor |
| **Subcontracting** | knitting, dyeing and embroidery as standard subcontract purchases |
| **Analytic accounting** | one cost centre per order → real profit per order |
| **Quality** | the nine checkpoints, with pass / fail and a rejected location |

## 2.6 Users and access — 14 roles

Settings → Users → a user → **Garments Planning** section. One role gives working access in every app that the
garment process touches (Sales, Purchase, Inventory, Manufacturing, Project, Quality) — the client's document asked
for 13 roles; the module has those plus the delivery override right.

| Role | Typical person | Can do |
|---|---|---|
| **User** | store keeper, line supervisor | read plans and reports; type actuals: bag weights, roll inspection, cutting quantities, T&A dates |
| **Planner** | planning officer | create and submit stage plans, generate RFQs and subcontract orders, post cutting |
| **Yarn Procurement User** | yarn buyer | yarn requirement, RFQs, bag register, yarn receipts |
| **Fabric Manager** | knitting in-charge | yarn & fabric plans, knitter orders, grey roll register, yarn returns |
| **Dyeing Manager** | dyeing in-charge | dyeing plans, dye-mill orders, dyed roll register |
| **Cutting Manager** | cutting in-charge | cutting plans, markers, cut piece register |
| **Embroidery Manager** | embroidery in-charge | embroidery / printing plans and vendor orders |
| **Production Manager** | production in-charge | final BOMs, production orders, work orders |
| **Quality Manager** | QC head | quality checks, roll inspection, defects, decisions on rejected goods |
| **Packing Manager** | packing in-charge | packing plans, cartons, packing list |
| **Planning Manager** | factory manager | approves everything, releases production, re-plans, edits locked data |
| **Garments Administrator** | key user / IT | all configuration and masters |
| **Garment Costing** (the client's *Garments Accountant*) | accounts | BOM cost, production cost, order profitability |
| **Delivery Override** | commercial manager | validate a delivery above the produced quantity |

Demo logins in the demo database (password `demo`): `garment.user`, `garment.planner`, `garment.manager`,
`garment.costing`, `garment.override`.

> **Demo line (do this live):** log in as `garment.planner`, open an approved plan, press **Approve** → *"Only a
> Garment Planning Manager can approve."* Then log in as `garment.manager` and approve it. Two screens, and the
> client has seen that approval is not a decoration.

## 2.7 Demo data in two minutes

Garments → Configuration → **Load Demo Data** → tick *This is a test database* → **Load**. It creates 9 orders,
one at each stage (sales order confirmed → … → delivered), with bags weighed, rolls inspected, an embroidery job,
a packing list, a rejection, delays and rejections included.

> Use it for the tour. For the hands-on part (Part 4 of `HOW_TO_USE.md`) the client types one order themselves.

---

# Part 3 — Master data and the calculations behind it

This is the part that decides whether the numbers on screen are believable. Show it slowly: **every number the module
produces comes from one of these tables**, and the client can change all of them without a developer.

## 3.1 Attributes: colour and size

Inventory → Configuration → Attributes → **Colour** and **Size**. For the demonstration order you create two
colours (**Navy, White**) and three sizes (**S, M, L**). Sizes carry a sequence, so S → M → L stays in that order
everywhere — on the order grid, the cutting plan and the packing list.

## 3.2 Products — six kinds, each with its own job

| Item type | Example in the demo | What it must carry |
|---|---|---|
| **Yarn** | Cotton Yarn 24/1, Polyester Yarn 150D | count, content, bag or cone size, vendor price |
| **Grey fabric** | Grey Polo Fabric | **yarn composition** (%), fabric type, fabric quality, knitter price |
| **Dyed fabric** | Dyed Polo Fabric (one variant per colour) | the grey fabric it comes from, colour attribute, dye-mill price |
| **Accessory** | Main Label, Care Label, Size Label S/M/L, Sewing Thread | price, supplier, lead time |
| **Packing** | Polybag, Export Carton 5-ply | price, pieces per pack |
| **Garment** | Polo Shirt PS-100 | colour × size attributes, style, size-wise consumption, accessory rules |

Open the garment product and show:
- **16 variants** (4 colours × 4 sizes) created by Odoo, not typed by hand;
- **Sales Order Grid (matrix)** switched on — the salesperson types the size breakdown in a grid;
- route **Replenish on Order (MTO)** — every order line makes its own production order;
- tab **Garments**: style, size-wise consumption and accessory rules.

## 3.3 Yarn composition — grey fabric made of which yarns

Garments → Configuration → **Yarn Composition** (or the tab on the grey fabric):

> Grey Polo Fabric = **Cotton Yarn 24/1 – 90 %** + **Polyester Yarn 150D – 10 %**

The shares must add to 100 % — the module refuses to save otherwise. This is what turns *"I need 742 kg of fleece"*
into *"buy 612 kg cotton and 153 kg polyester"*.

## 3.4 Size-wise fabric consumption — kg per piece, per size

Garments → Configuration → **Fabric Consumption**:

| Garment | Size | Fabric | kg per piece | Role |
|---|---|---|---|---|
| Polo Shirt PS-100 | S | Dyed Polo Fabric | 0.18 | Main |
| | M | | 0.20 | Main |
| | L | | 0.22 | Main |

A garment can have **two fabrics** (a hoodie body in fleece, its collar in rib): add a second line with role
*Secondary*. That is the client document's *Fabric 1 / Fabric 2*, and such an order gets one fabric plan per fabric.

## 3.5 Accessory and packing rules — eight calculation methods

Garments → Configuration → **Accessory Rules** (or the tab on the garment). Demo values:

| Component | Method | Factor | Wastage % | Lead time | Pack size | Rounding |
|---|---|---|---|---|---|---|
| Main Label | per piece | 1 | 0 | 1 day | — | none |
| Care Label | per piece | 1 | 0 | 1 day | — | none |
| Size Label S / M / L | per piece, **only that size** | 1 | 0 | 1 day | — | none |
| Sewing Thread 5000 m cone | consumption (metres per piece) | 150 | 0 | 1 day | 5,000 | **round up** |
| Polybag | per piece | 1 | 0 | 1 day | — | none |
| Export Carton 5-ply | per piece → per pack | 1 | 0 | 1 day | **50** | **round up** |

The eight methods are: per piece, per dozen, per colour, per size, per order, percentage of another item,
consumption (per pack) and fixed quantity. **Wastage %** and **lead time** are per rule (client blueprint point 42):
2 % on buttons means the BOM asks for 1.02 buttons per garment, and the buyer knows to order them 10 days early.

> **Demo line:** *"Thread is bought in 5,000 m cones and cartons hold 30 pieces — the system always rounds those up,
> because you cannot buy 0.7 of a cone. That rounding is where planning software usually lies to you."*

## 3.6 The masters the second client document asked for

| Master | Menu | Demo content | Used by |
|---|---|---|---|
| **Fabric Quality** | Configuration → Fabric Qualities | *Polo Fabric 170 GSM*: construction 24s single jersey, **GSM 170 ± 5**, **width 62 ± 1 inch** | roll inspection (in / out of tolerance), fabric purchase orders |
| **Yarn Packaging** | Configuration → Yarn Packaging | *Yarn bag 100 lbs* = **45.36 kg**, 20 cones | bag size and bag count on the yarn plan |
| **Carton Type** | Configuration → Carton Types | *Export carton 60×40×30 cm* = **0.072 CBM**, 50 pcs, empty weight 0.8 kg | packing plan, packing list, CBM |
| **Defects** | Configuration → Defects | Hole, Oil stain, Shade variation, Miss stitch, Wrong size label | roll inspection, embroidery lines, rejections |
| **Process Types** | Configuration → Process Types | Reactive dyeing, Pigment printing, Flat embroidery, Enzyme wash | dyeing and embroidery plans |
| **Styles / Seasons / Brands** | Configuration → Styles, Seasons, Brands | the style, its season and the buyer's brand | plan header, reports grouped by style or season |
| **Fabric Types** | Configuration → Fabric Types | Single Jersey, Pique, Rib, Fleece | loss formulas per fabric type |
| **Lab Dips** | Configuration → Lab Dips | one approved lab dip per colour | dyeing lines (a colour cannot be dyed against another colour's lab dip) |

## 3.7 Losses: the formula and the rules (this is the heart of the costing)

Two levels, and the module always tells you which one it used:

1. **Loss Formula** (Configuration → Loss Formulas) — the company default: knitting 3 %, dyeing 8 %, cutting 0 %,
   method *gross up*.
2. **Wastage Rules** (Configuration → Wastage Rules) — the exception, per **process**, and optionally per
   **fabric type**, **product**, **vendor** and **date range**. Demo rules:

| Process | % | Vendor | Meaning |
|---|---|---|---|
| knitting | 3.0 | — | every knitter, unless a rule below matches |
| knitting | **5.0** | **Knit Point Ltd** | this knitter wastes more, and the plan says so from the start |
| dyeing | 8.0 | — | every dye mill |
| cutting | 2.0 | — | cutting allowance |

**The most specific rule wins** (vendor beats product beats fabric type), and rules can have effective dates — last
year's agreement stays on last year's orders.

**Gross up vs markup** — say this out loud, it is the most common costing mistake in this industry:

> To get 100 kg of fabric out of a knitter who loses 3 %, you do **not** send 103 kg. You send **100 ÷ 0.97 = 103.09 kg**.
> The module's *gross up* method does the division; *markup* (× 1.03) is available for factories that agreed that way.

**The rule is stored on the document when the plan is made.** If the factory changes a rule tomorrow, yesterday's
plan keeps the percentage it was planned with — so the Wastage Analysis compares actuals against what was *agreed at
the time*, not against a number somebody changed afterwards. New rules apply to plans saved after the change.

## 3.8 Time & Action template — the factory calendar

Garments → Configuration → **T&A Template**: 13 activities, each with *start after N working days* and *duration*,
and each waiting for the one before it. Copied into every order's project on confirmation, dated in **working days**
(holidays in the company calendar are skipped), and shown in a Gantt.

## 3.9 The calculation chain — the order you will build in Part 4

Order: **ABC Company — Polo Shirt PS-100, 600 pieces, 2 colours × 3 sizes, USD 3,900**. Small numbers on purpose:
the client can check every one of them in his head while you click.

**1 — Fabric needed** (from the consumption table: S 0.18, M 0.20, L 0.22 kg)

```
per colour:  100 × (0.18 + 0.20 + 0.22) = 60 kg      two colours = 120.00 kg of dyed fabric
```

**2 — Grey fabric needed** (dyeing loses 8 %, gross up)

```
grey = 120.00 ÷ 0.92 = 130.43 kg
```

**3 — Yarn needed** (this knitter is allowed 5 %, not the standard 3 %)

```
yarn = 130.43 ÷ 0.95 = 137.30 kg
by composition:  Cotton 90 % = 123.57 kg      Polyester 10 % = 13.73 kg
+ allowed wastage 5 %:        129.75 kg                      14.42 kg
bags: cotton 123.57 ÷ 45.36 (100 lbs) = 2.7 → 3 bags    polyester → 1 bag       (always rounded up)
```

**4 — Bags weighed at the gate**

```
4 bags, standard 137.30 kg, weighed 136.60 kg → difference −0.70 kg = the claim on the spinner
```

**5 — Knitter yield**

```
allocated 137.30 kg → expected at 5 % = 130.43 kg → actual 131.81 kg → variance +1.38 kg (better than the rule)
```

**6 — Dyeing**

```
grey sent 130.44 kg → dyed received 120.00 kg → wastage 10.44 kg
allowed 8 % of 130.44 = 10.44 kg → variance 0.00 (exactly the agreement)
```

**7 — Cutting**

```
cut 612 pieces for 600 ordered → good 610, excess 10, rejected 2
stock:  opening 6.40 + received 120.00 = 126.40 available
        − consumed 122.00 − wastage 2.40 − rejection 0.40 = 1.60 kg left in the store
issue:  126.40 issued − 122.00 − 2.40 − 0.40 − 1.60 returned = 0.00  (every kilo accounted for)
rule:   allowed 2 % of 126.40 = 2.53 kg, actual 2.40 → 0.13 kg better
```

**8 — Embroidery**

```
600 sent → 596 received, 4 rejected, rate 0.30 → cost 178.80
```

**9 — Packing**

```
600 ÷ 50 per carton = 12 cartons; net 120.0 kg, gross 129.6 kg (+0.8 kg per carton), 0.864 CBM
```

**10 — Money**

```
sold                3,900.00
yarn 461.38    knitting 78.26    dyeing 156.00    embroidery 180.00   (+ trims, labour, other)
cost per piece 2.13 against 6.50 sold
```

> **Demo line:** *"Ten steps, and not one of them is a spreadsheet. Every number sits on a document somebody
> approved, and every one of them prints."*

---

# Part 4 — The demonstration: create everything, step by step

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


# Part 5 — Reports and dashboards (the last 15 minutes of the demo)

Every report opens as a **list** (export to Excel), most also as **pivot** or **graph**, and **all of them print as
PDF**: tick the rows → *Print*. Every document also has its own **PDF button** in the header.

| Menu | The question it answers | What to point at | Client reference |
|---|---|---|---|
| **Dashboard** | How is the whole factory doing right now? | the six cards, then the charts and the Summary PDF | point 59 |
| Planning → **Order Board** | What is running and what is each order waiting for? | cards by current stage; switch to graph | point 59 |
| Order Status | Where is every order pending? | kanban by stage | spec §35 |
| Production Planning | Which colour/size of which order is at which stage, and is it late? | delay column | spec §36 RPT-1 |
| Yarn Requirement | How much yarn, how many bags, what to buy? | bags and procurement qty | spec §11, point 9 |
| Yarn Procurement | Which yarn orders are open, received, overdue? | balance and dates | spec §11 |
| Fabric Planning | Required vs sent vs received vs **approved / rejected** | the two new columns | spec §11, point 25 |
| **Yarn Bag Register** | Which bags were short, and by how much? | difference column, group by spinner | point 13 |
| **Fabric Roll Register** | Which rolls failed, and why? | GSM / width / tolerance / defects | points 23, 24, 30 |
| Time & Action | Which activities are late? | delay, Gantt | spec §15 |
| Dyeing · Dye-Mill Vendors | Which colours are short; which mill wastes most? | wastage per mill | spec §21 |
| Cutting | Excess, rejection, fabric left | reconciliation | spec §25–§26 |
| **Embroidery / Printing** | Pieces at the vendor, rejected, cost | balance column | points 38, 39 |
| **Cartons** | Every carton of every shipment | weights and CBM | point 49 |
| BOM Cost | What does one garment cost, by material / subcontract / labour? | cost per piece and dozen | spec §31 |
| **Production Tracking** | One row per order **and stage** — the tracking sheet | group by stage, filter *Pending* | point 61 |
| **Wastage Analysis** | Allowed wastage against actual, per process and vendor | the **Variance** column | points 17, 28, 62 |
| **Vendor Performance** | Who delivers on time, how long they take, what is pending | on time / received lines | point 63 |

**Wastage Analysis — the screen to finish the demo with.** For the tour order:

| Document | Process | Base | Allowed | Allowed kg | Actual kg | Variance |
|---|---|---|---|---|---|---|
| GFP/2026/0010 | knitting | 741.85 | 4.50 % | 33.38 | 3.71 | **−29.67** |
| GFP/2026/0011 | knitting | 65.22 | 3.00 % | 1.96 | 0.33 | −1.63 |
| GDP/2026/0008 | dyeing | 807.12 | 8.00 % | 64.57 | 64.62 | +0.05 |
| GCP/2026/0008 | cutting | 795.54 | 2.00 % | 15.91 | 7.58 | −8.33 |

> *"A negative variance is money you kept. A positive one is money that left the building, with the name of the
> process and the supplier beside it. This one screen is the reason the client's second document was written."*

**Vendor Performance — read it honestly.** *Lines* counts every purchase line; *Received Lines* counts the ones whose
goods actually arrived; on-time % = On Time ÷ Received Lines. Service orders (embroidery, printing) have no goods
receipt, so they show under *Lines* but not under *Received Lines* — their timing is measured on the
embroidery plan's own sent / received dates instead.

---

# Part 6 — "Is everything from our documents there?"

Two documents, two tables. Keep the status PDF (`Garments_83_Points_Status.pdf`) open beside you.

## 6.1 First document — *Garments Manufactring Planning Module.docx* (42 sections)

| Client sections | Subject | Where you showed it |
|---|---|---|
| §1–§2 | Purpose, overall flow | Part 1 + the Garment Plan status strip |
| §3–§4 | Sales order integration, automatic BOM and MO | Stage 1, Stage 7 |
| §5 | Planning module, five stages | Stage 2 |
| §6–§11 | Stage 1: yarn and grey fabric, calculation, purchase, fabric BOM, subcontracting, reports | Stage 3, 3b, 4 |
| §12–§15 | Stage 2: Time & Action, tasks, dates, Gantt | Stage 5 |
| §16–§21 | Stage 3: dyeing by variant and colour, lab dips, subcontracting, reports | Stage 6 |
| §22–§26 | Stage 4: cutting by colour and size, consumption, excess and rejection, reconciliation | Stage 9 |
| §27–§31 | Stage 5: final BOM, accessory rules, hierarchy, cost report | Stage 7 |
| §32–§33 | Manufacturing order, production completion | Stage 10 |
| §34 | Delivery logic and control | Stage 11 |
| §35 | End-to-end status tracking | Stage 2 + Order Status |
| §36 | The eight key reports | Part 5 |
| §37 | Approval workflow | Stage 3 (approve as manager) |
| §38 | Master data | Part 3 |
| §39 | Business controls and traceability | Stage 3b, 4, 13 |
| §40–§41 | Architecture, standard documents | Part 1.4 |
| §42 | Analytic account, export fields, profitability | Stage 1, Stage 12 |

## 6.2 Second document — *Detail Garmnets Development Project.docx* (84 points)

**All 84 points are built.** Grouped by where you demonstrate them:

| Points | Subject | Demonstrated in |
|---|---|---|
| 1–7 | Architecture, menus, data model, plan header, variant matrix, stage statuses | Part 2.2, Stage 1–2 |
| 8–10 | Yarn requirement and purchase | Stage 3 |
| 11, 13, 14, 18 | LBS packaging, bag register, allocation, yarn return | Stage 3b |
| 12, 79 | Lot tracking yarn → fabric → garment | Part 2.3 (setting) + Stage 4 |
| 15–17, 19–22, 25 | Knitting, fabric BOM, production report, partial receipts | Stage 4 + Wastage Analysis |
| 20, 21, 23, 24, 30 | Fabric development PO, quality master, roll inspection | Stage 4, Stage 6 |
| 26–29 | Dyeing from approved grey, allocation per colour, wastage, dye order | Stage 6 |
| 31–35 | Cutting plan, marker, wastage, cut piece inventory | Stage 9 |
| 36–39 | Embroidery / printing stage | Stage 9b |
| 40–47 | Manufacturing, BOM, variants, MO status, finished goods, SO status | Stage 7, 10 |
| 48–50 | Packing plan, packing list, export delivery | Stage 10b |
| 51, 78 | Leftover and stage locations | Part 2.4, Stage 9 |
| 52–54 | Rejected stock workflow, nine checkpoints, defect master | Stage 13, Part 3.6 |
| 55–57 | Project per order, automatic tasks, task status | Stage 5 |
| 58–63 | Dashboards, reports A–G, tracking, wastage, vendor performance | Part 5 |
| 64–65, 80 | Profitability, analytic structure, costing | Stage 12 |
| 66–67 | Configuration masters, wastage rule master | Part 3.6, 3.7 |
| 68–71 | Approval workflow, 13 roles, access, audit trail | Part 2.6 + Stage 3 |
| 72–77, 81–83 | Technical architecture, models, relationships, automation, subcontracting | Part 1.4 (say it, do not show code) |
| 84 | Final menu structure | Part 2.2 |

---

# Part 7 — Benefits, and what is honestly not there

## 7.1 The benefit in money, not adjectives

Use the client's own order size. A factory doing **USD 10 million** of export a year, with material at about 60 % of
sales (USD 6 million), gains this much from each control:

| Control | Realistic saving | On USD 6 m of material | Where it comes from |
|---|---|---|---|
| Bag weights checked and claimed | 0.3 % of yarn | ~ USD 7,000 | Bag register: the demo order alone showed −4.50 kg on 22 bags |
| Knitter yield measured against the rule | 0.5 % of yarn | ~ USD 12,000 | Yarn allocation variance per knitter |
| Dye-mill loss compared with the agreed % | 0.5 % of fabric | ~ USD 15,000 | Wastage Analysis, per mill |
| Cutting reconciliation and leftover kept | 0.5 % of fabric | ~ USD 15,000 | Issued / consumed / returned / remaining |
| Embroidery pieces counted out and in | 0.2 % of pieces | ~ USD 5,000 | Embroidery plan balance |
| Shipment documents right the first time | 1 delayed LC avoided | days of cash | Packing list from production data |
| **Orders costed individually** | pricing decisions | the largest of all | Order profitability |

> *"I am not promising a miracle. I am promising that six leaks get a number and an owner. If the factory closes half
> of them, the software has paid for itself in the first season."*

Plus the benefits that are not money but are the reason buyers stay:

- **Answering a buyer in five minutes** — "which roll, which lot, which inspection" — instead of two days of phone calls.
- **Passing a buyer's audit** with inspection records, declared subcontractors and rejection decisions.
- **One version of the truth**: the planning numbers and the accounting numbers are the same documents.

## 7.2 What the module does not do (say this before the client finds it)

| Not there | Why | What to do if the client wants it |
|---|---|---|
| Per-operation sewing waste field | Sewing losses are standard Odoo scrap on the production order plus the final inspection | Change request: a small model per operation |
| A separate "loss account" per stage in accounting | Losses stay on the order's cost, which is where they belong for profit | Change request: analytic distribution per stage |
| What happens **inside** the knitter's factory | We only see what went out and what came back | Nothing can fix this except the vendor's own system |
| Machine-level planning (which knitting machine, which needle) | Out of scope of both documents | Change request, or Odoo's own work-centre capacity |
| Payroll, HR, attendance | Different product | Odoo has its own apps |
| Barcode scanning on the floor | Not requested in either document | Odoo Barcode app + a small integration; quotable |
| Mobile app | Not requested; Odoo's web screens work on a tablet | — |
| Automatic buyer EDI / portal integration | Not requested | Quotable per buyer |

Two items are **settings, not gaps**, and it is worth saying so:
**lot tracking** is off until the factory switches it on (it makes every receipt ask for a lot), and the
**three-step receipt inspection** is off until the factory has an inspection area.

## 7.3 What the factory must bring for a real go-live

| # | What | Why it matters |
|---|---|---|
| 1 | Product list: yarns, fabrics, trims, packing, garments | nothing calculates without them |
| 2 | Yarn composition per fabric (%) | yarn requirement |
| 3 | Size-wise consumption (kg per piece per size) | fabric requirement and cutting |
| 4 | Accessory rules per style | BOM and trim buying |
| 5 | Agreed loss percentages, and any per-vendor exceptions | every plan and the wastage analysis |
| 6 | Fabric qualities with GSM and width tolerances | roll inspection |
| 7 | Carton types with sizes and pieces per carton | packing and CBM |
| 8 | Vendor list with roles (spinner, knitter, dye mill, embroidery, trims) | orders and vendor performance |
| 9 | Opening stock of yarn and fabric | first orders buy only the difference |
| 10 | Who approves what (the 14 roles) | approvals and audit trail |

Items 1–4 are the ones that take real time; the rest is an afternoon. The Excel **import templates** in the module
cover items 1–4.

---

# Part 8 — Questions you will be asked, and the answers

| Question | Answer |
|---|---|
| "Is this standard Odoo or your own software?" | Standard Odoo 19 Enterprise, plus one module that plans and controls. Purchases, transfers, manufacturing, accounting and quality are all standard — that is why the accounts always agree with the plan. |
| "Will it survive an Odoo upgrade?" | It follows Odoo's own patterns and stores nothing twice. An upgrade is a normal module upgrade, not a rebuild. |
| "Can we use it for woven, not knit?" | Yes for the planning, cutting, embroidery, packing and reporting. The yarn → knitting chain is knit-specific; a woven factory buys fabric instead and starts at dyeing or cutting. |
| "Can two fabrics be in one garment?" | Yes — Fabric 1 and Fabric 2 (body and rib in the demo hoodie), each with its own plan and consumption. |
| "Our losses are different for each vendor and they change every season." | That is exactly the wastage rule: per process, fabric type, product, vendor and **date range**. Old orders keep the rule they were planned with. |
| "We buy yarn in pounds." | The yarn packaging master takes LBS (100 lbs = 45.36 kg) and the module counts bags in kilos. |
| "Who can approve? Can a planner approve his own plan?" | No. Approval is a manager role, and the document records who approved and when. |
| "What if the buyer changes the order after we started?" | The plan can be **re-planned**: the old plan is superseded, a new revision takes over the documents, and the history stays. |
| "Can we see how much fabric is left after cutting?" | Yes — the reconciliation line, to the kilo, and the leftover has its own stock location. |
| "Can we print everything?" | Every document has a PDF button; every report screen prints the same layout for the rows you select; any list exports to Excel. |
| "How long to install at our factory?" | Installation and configuration: one day. Master data: the factory's own work, usually one to two weeks. Then a pilot on two or three live orders. |
| "How many users?" | Odoo Enterprise is licensed per user; the module itself has no per-user limit. |
| "Can it run on Odoo Online?" | No — custom modules need Odoo.sh or your own server. |
| "What about the data we already have?" | Excel import templates for products, compositions, consumption and accessory rules. |
| "What happens if the internet goes down in the factory?" | Odoo is a server application: the floor needs the network. Work orders can be recorded afterwards; the documents do not lose their sequence. |
| "Can we add a stage later, say washing?" | Washing is already a **process type** on the embroidery / printing plan. A genuinely new stage is a change request, and the structure is built to take one. |
| "What if we don't want to use the roll register / bag register?" | Then don't — they are optional documents. The flow works without them, you just lose those two claims. |
| "Do you give the source code?" | That is a commercial question for the licence, not a technical limit — the module is a normal Odoo addon folder. |
| "Who supports it after go-live?" | The agreed support terms — response and fix times are in the service agreement, separate from this demonstration. |

---

# Part 9 — Demo day: checklist, reset and troubleshooting

## 9.1 Thirty minutes before

- [ ] Server running, database `garment_demo` open, logged in as administrator in one tab and `garment.manager` in another
- [ ] Demo data loaded (9 orders — check Garments → Planning → Order Status shows all nine columns)
- [ ] PDFs on the desktop: **Garments_83_Points_Status.pdf**, **Garments_Planning_How_To_Use.pdf**, this guide
- [ ] The client's own two documents open, so you can point at the section you are showing
- [ ] Browser zoom at 80–90 % so wide tables fit; hide bookmarks bar
- [ ] One order ready at each stage you plan to show (list in Part 4 header)
- [ ] Printer / PDF viewer ready — you will print at least the packing list and the wastage analysis

## 9.2 Order of the room

1. Business first (Part 1) — no screen. 5 minutes.
2. The plan and the status strip (Stage 2) — the picture of the whole thing. 5 minutes.
3. The chain, stage by stage (Stages 3 → 13), at the speed the room wants.
4. Reports and the dashboard (Part 5) — finish on **Wastage Analysis**.
5. Coverage tables (Part 6) if the client asks "is everything there".
6. Benefits and honest gaps (Part 7). Never end on a feature; end on the money.

## 9.3 Resetting between demonstrations

The demo database can be rebuilt in about four minutes: drop it, copy the empty template, install the module,
run *Load Demo Data*. Never demonstrate on a database where somebody has been experimenting — half-finished orders
make the status strip look wrong.

## 9.4 If something goes wrong

| Symptom | Cause | What to do in front of the client |
|---|---|---|
| A button seems to do nothing | The result is in a tab, not on screen | Every action shows a green message naming what it created — read it out and open that tab |
| You closed a plan by mistake | *Close Plan* is one click away | As a Planning Manager press **Reopen Plan** on the closed plan; the order continues where it stopped |
| "Only a Garment Planning Manager can approve" | You are logged in as planner | Say *"that is the control working"*, switch user, continue |
| *Create Dye-Mill Order* refuses | No grey roll approved yet | Say *"the gate is doing its job"*, approve a roll, continue |
| Delivery blocked | Quantity above produced | Show the message, then the override user |
| A report menu opens a pivot and you wanted the PDF | Switch to list view first, tick rows, then Print | |
| Quality window has no *Pass* button | Odoo's instruction checks use **Validate / Next / Discard** | Press Validate |
| Numbers differ from this guide | Different data | Say so — the method is what you are demonstrating, not the digits |

---

## Where to go next

| You want | Open |
|---|---|
| The click-by-click exercise the client can repeat themselves | `Garments_Planning_How_To_Use.pdf` (Parts 1–4, Steps 0–12 with the new stages) |
| The recording script for a video | `Garments_Demo_Recording_Script.pdf` |
| The point-by-point answer to the second client document | `Garments_83_Points_Status.pdf` |
| Everything in one file | `Garments_Planning_Complete_Documentation.pdf` |
| What installing does, in detail | `11_INSTALL_AND_SETUP.md` |

*Prepared by Rafiur Rahman Rafit · +8801558255612 · module `dotbd_garment_planning` 19.0.3.7.0 · 17 September 2026.*
