# How to Use — Metal Trade (`dotbd_metal_trade`)

A step-by-step guide to test the module from an empty database to the last report.
It follows **one story** from start to finish, so do the parts in order: each part uses what the
previous part created. Every number below was checked by `tools/walkthrough.py` on a fresh
Odoo 19 database — if your screen shows a different number, something is wrong.

> Amounts are shown without a currency symbol; your company currency is used. Taxes are left empty in
> the example so totals are easy to check.

---

## Part 0 — The story and who does what

**The business.** A trader imports aluminium and stainless-steel sheet in big **mother coils** under a
**Letter of Credit (LC)**. The store cuts a mother coil into smaller **coils** and **pieces** of the same
material; what is not cut stays as mother coil (or loose kg). Customers order "4 coils" or "20 pieces" —
often both of the same product — but everything is priced, stocked and invoiced **by kg**. Every coil and
piece weighs a little differently.

**What the module adds on top of standard Odoo.**

| Need | Where you see it |
|---|---|
| One product in several forms (Mother Coil, Coil, Piece) with a typical weight each | Product → *General Information* → **Coil / Piece Forms** |
| Form and number next to kg on every document | Columns **Coil/Piece** and **Coil/Piece Qty** on quotations, purchase orders, deliveries, receipts, invoices, PDFs |
| Coils and pieces on hand, free, incoming, outgoing — like kg | *Inventory → Reporting → Stock* (extra columns), *Coil & Piece Stock* report, product smart button **Coils & Pieces** |
| Cutting a mother coil | **Factory** app → *Cutting* (also *Metal Trade → Processing Orders*) |
| LC tracking and LC profit | Home screen app **Letters of Credit** |
| Customer previous due | Yellow banner on quotations and invoices; *Customer Due* column; quotation / invoice PDF |
| Stock is in another warehouse | *Get Stock from Other Warehouse* button on deliveries |
| Customer returns | *Adjust Returns* button on the sales order |
| Short delivery, no backorder | *Match Order to Delivered* button on the sales order |
| Screens for the team | *Metal Trade → Sales Kiosk* and *Inventory Kiosk* |
| Who may use which feature | *Settings → Users* → user → **Metal Trade** section; *Metal Trade → Configuration → Settings* |

**Who uses which screen.**

| Person | Main screens |
|---|---|
| Purchase / import officer | Purchase orders, Letters of Credit app, LC costs |
| Store keeper | Receipts, deliveries, Inventory Kiosk |
| Factory manager / worker | **Factory** app: *Cutting* and *Coil & Piece Stock* |
| Salesperson | Quotations, Adjust Returns, Sales Kiosk |
| Accountant | Invoices, credit notes, payments, LC profit |
| Administrator | Users and access (Part 15) |

After installation **every internal user can use every feature**. Part 15 shows how to switch features off per user.

**The numbers of the story** (used in every part):

| Item | Value |
|---|---|
| LC | `LC-0425-001` from *Shanghai Metals Co.* |
| Products | **Aluminium Sheet 1.2 mm** — forms Mother Coil 1000 kg, Coil 82.5 kg, Piece 5 kg · **Mirror 1.20-4F-304-SS Sheet** — forms Piece 5 kg, Coil 100 kg |
| Bought | 2 mother coils aluminium = 2,000 kg at 300/kg · 60 pieces mirror sheet = 300 kg at 350/kg |
| Warehouses | Main warehouse (code **WH**) and **MH Store** (code **MH**) |
| Cutting | 1 mother coil → 8 coils (660 kg) + 50 pieces (250 kg) + 10 kg wastage — same product, same lot |
| Customer | *Rahman Steel House*, already owes 25,000 |
| Order | Aluminium 4 coils = 330 kg at 330 · Aluminium 20 pieces = 100 kg at 340 · Mirror 20 pieces = 100 kg at 370 — sold from MH Store |

**Shortcut — just look around.** *Metal Trade → Configuration → Load Demo Data* (administrator) fills an empty
test company with a complete example. [Appendix D](#appendix-d--what-the-demo-data-contains) says where to look.
To test step by step, follow the parts below on a database **without** demo data.

---

## Part 1 — Install and first settings

### Step 1.1 Install
1. *Apps* → remove the *Apps* filter → search **Metal Trade** → **Activate**.
2. Odoo also installs Sales, Inventory, Purchase and Landed Costs if they are missing.

**What the install switches on for you:** *Lots & Serial Numbers*, *Storage Locations*, *Units of Measure* and
*Multi-Warehouses*; the forms **Mother Coil**, **Coil** and **Piece** (*Inventory → Configuration → UoM*); and every
Metal Trade feature for all internal users.

**Result:** two new apps on the home screen: **Metal Trade** and **Letters of Credit**.

### Step 1.2 Create the second warehouse
1. *Inventory → Configuration → Warehouses → New*.
2. Warehouse: `MH Store`, Short Name: `MH` → Save.

**Result:** two warehouses: your main one (short name **WH**) and **MH**.

### Step 1.3 (Optional) Decide the backorder rule for deliveries
*Inventory → Configuration → Operation Types → Delivery Orders* → **Create Backorder**: **Ask** (default) or
**Never** (the missing quantity is dropped; adjust the order as in Part 12). Keep **Ask** for this guide.

---

## Part 2 — Products with coil and piece forms

For each product: *Inventory → Products → New*.

| Field | Aluminium Sheet 1.2 mm | Mirror 1.20-4F-304-SS Sheet |
|---|---|---|
| Product Type | Goods | Goods |
| Track Inventory | ✔, **By Lots** | ✔, By Lots |
| Unit | kg | kg |
| Sales Price (per kg) | 330 | 370 |
| Invoicing Policy (Sales tab) | Delivered quantities | Delivered quantities |
| Product Category | *Metal Sheets* with Costing Method **Average Cost (AVCO)** | same |
| **Coil / Piece Forms** (section under General Information) | Mother Coil 1000 · Coil 82.5 · Piece 5 | Piece 5 · Coil 100 |

Add the forms with **Add a line**: choose the **Form** and type the **Nominal Weight**. Drag the handle to put the
form you use most on top — it becomes the default on new lines.

**Why forms.** One product can physically exist as a mother coil, cut coils, cut pieces and loose kg at the same time.
Odoo keeps the kg as usual; the module keeps, next to it, how many of each form you have. The nominal weight only
pre-fills documents: typing "4 coils" fills 4 × 82.5 = 330 kg; the real weight is always typed on the document.
You never record the weight of each individual coil in advance.

**Why lots.** The lot is how Odoo remembers which LC a kilo came from. Products bought under an LC must be tracked by lots.

**Result:** after Save a smart button **Coils & Pieces** appears (0 for now).

---

## Part 3 — Letter of Credit, purchase and receipt

### Step 3.1 Create the vendor and the LC
1. *Contacts → New*: `Shanghai Metals Co.` (Company) → Save.
2. Home screen → **Letters of Credit** → **New**.
3. LC Number: `LC-0425-001` · Beneficiary (Vendor): Shanghai Metals Co. · LC Amount: `705000`
   · optionally Issuing Bank, Opening / Last Shipment / Expiry dates → Save.

**Result:** the LC is in **Draft**. (Banks: *Letters of Credit → Configuration → Banks*.)

### Step 3.2 Purchase order under the LC
1. *Purchase → Orders → New* (or on the LC: **Purchases** smart button → New, which fills vendor and LC).
2. Vendor: Shanghai Metals Co. · **Letter of Credit**: `LC-0425-001` (under *Vendor Reference*).
3. Lines:

| Product | Coil/Piece | Coil/Piece Qty | Quantity (kg) | Unit Price |
|---|---|---|---|---|
| Aluminium Sheet 1.2 mm | Mother Coil | 2 | 2000 | 300 |
| Mirror 1.20-4F-304-SS Sheet | Piece | 60 | 300 | 350 |

   The **Coil/Piece** column is filled with the first form of the product. Type the **Coil/Piece Qty** first — the kg
   is pre-filled from the nominal weight; change it if the vendor's weight is different.
4. **Confirm Order**. Open the LC → **Mark as Opened**.
5. Optional: **Print** the RFQ / purchase order — the PDF shows **Letter of Credit LC-0425-001** and *(2 Mother Coil)*
   under the quantity.

**Result:** purchase order untaxed total **705,000**. In *Inventory → Reporting → Stock*, Aluminium shows
**Coils/Pieces Incoming: 2 Mother Coil**.

### Step 3.3 Receive the goods
1. On the purchase order click **Receipt**.
2. Lines show the form and quantity (2 Mother Coil, 60 Piece). Open the detailed operations (list icon at the end of a
   line): **Lot/Serial Number** is already `LC-0425-001`.
3. If the real weight or number differs, change *Quantity* / *Coil/Piece Qty* on the detailed line. **Validate**.
4. Back on the LC → **Mark Goods Received**.

**Why the lot is named after the LC.** Every kilo received under this purchase order now carries the LC. When coils
are cut, delivered or returned, the lot — and therefore the LC — travels with them.

### Step 3.4 Check the LC
LC → tab **Profit & Stock**: Purchase Value **705,000** · Received Weight **2,300** · Received Coils / Pieces
**2 Mother Coil · 60 Piece** · Weight in Stock **2,300** · Stock Value **705,000** (Inventory managers).
Smart buttons: **Lots** = 2, **Receipts** = 1.

---

## Part 4 — Put some stock in the MH Store

1. *Inventory → Operations → Transfers → New* (operation type: main warehouse *Internal Transfers*).
2. Source Location `WH/Stock` · Destination Location `MH/Stock`.
3. Line: Mirror 1.20-4F-304-SS Sheet · Coil/Piece **Piece** · Coil/Piece Qty `10` · Quantity `50`.
4. **Mark as To Do** → **Validate**.

**Result:** quotation lines will show `WH: 250 kg (50 Piece) · MH: 50 kg (10 Piece)` for the mirror sheet.

---

## Part 5 — Cut a mother coil into coils and pieces of the same product

**Business.** One mother coil (1,000 kg) goes to the cutting machine. It becomes 8 coils (660 kg) and 50 pieces
(250 kg); 10 kg are lost as edges. The other mother coil and the uncut rest stay in stock as mother coil.

### Step 5.1 Create the processing order
1. **Factory → Cutting → New**. The Factory app is the cutting floor screen: a card per cutting in two
   columns, *Draft* (to cut) and *Done*. The same list is also in *Metal Trade → Processing Orders* and
   *Inventory → Operations → Processing Orders*.
2. Warehouse: main warehouse · Input Product: `Aluminium Sheet 1.2 mm` · Lot: `LC-0425-001`.
   **Input Form** is filled with *Mother Coil*.
3. The form shows **Available Weight 2,000 kg** and *Coils / Pieces of this Lot* **2 Mother Coil**, plus the LC.
4. Tab **Outputs**, two lines — same product, different forms:

| Output Product | Form | Coil/Piece Qty | Weight |
|---|---|---|---|
| Aluminium Sheet 1.2 mm | Coil | 8 | 660 |
| Aluminium Sheet 1.2 mm | Piece | 50 | 250 |

5. **Wastage** `10`, and **Wastage Goes To** — this guide uses *Cost of the output (no record)*. Leave
   **Input Fully Used** unticked and **Input Items Finished** at 0 (no mother coil is finished).

### Step 5.2 Check before processing
Output Weight **910** · Output Items **8 Coil · 50 Piece** · Weight Consumed **920** · Left on Input **1,080**.

### Step 5.3 Process
Click **Process** → confirm. Message *Cutting recorded*; the chatter lists what was consumed and the cost.

| Result | Value |
|---|---|
| Input Cost (managers) | 276,000 (920 kg × 300) |
| Output Cost per Unit | 303.30 per kg (276,000 ÷ 910 good kg) |
| Aluminium on hand | 1,990 kg (2,000 − 10 wastage) |
| Lot of the new coils and pieces | `LC-0425-001` — same lot, the LC stays |

### Step 5.4 See the forms
- Product **Aluminium Sheet 1.2 mm** → smart button **Coils & Pieces** → per warehouse and form:

| Form | On Hand | Weight |
|---|---|---|
| Mother Coil | 2 | 1,080 |
| Coil | 8 | 660 |
| Piece | 50 | 250 |

- *Inventory → Reporting → Stock*: Aluminium **On Hand 1,990 kg**, **Coils/Pieces On Hand 8 Coil · 2 Mother Coil · 50 Piece**,
  **Loose Weight 0**.
- A quotation line shows `WH: 1990 kg (8 Coil · 2 Mother Coil · 50 Piece)`.

### Step 5.5 Where the wastage goes

Every cutting chooses it in **Wastage Goes To**; the default for new cuttings is in
*Metal Trade → Configuration → Settings → Cutting*.

| Choice | What happens | Use it when |
|---|---|---|
| **Cost of the output (no record)** | Nothing leaves separately; the 10 lost kg raise the cost of the good output (303.30 per kg here) | The waste is dust, burn or trimming you throw away and do not want to track |
| **Scrap (written off)** | A standard Odoo **Scrap** for 10 kg from the same lot: the weight leaves stock and its value (3,000) is written off as a loss. The coils and pieces keep the plain 300 per kg. See it in *Inventory → Operations → Scrap* and on the **Scrap** smart button of the cutting | You want the loss visible in the accounts and in the scrap report |
| **Scrap product kept in stock** | The 10 kg become a scrap product (for example `Steel Scrap`) that **stays in stock in kg and can be sold**. It is valued at that product's own cost, the rest of the value goes to the coils and pieces | You sell your cutting edges |

For the last one, create the scrap product first (a storable product in kg with its cost per kg), then pick it in
**Scrap Product** on the cutting or as the default in Settings.

**Normal or abnormal wastage.** When the wastage is scrapped, the cutting also asks **Kind of Wastage**:
*Normal* (the usual edges and trimmings, a direct cost of sales) or *Abnormal* (unexpected waste: damage, a wrong
cut, an operating loss). In *Settings → Metal Trade → Cutting → Where scrapped wastage is booked*, choose a scrap
location for each. On each location (*Inventory → Configuration → Locations*) your accountant sets the account:
for example a direct cost / COGS account on the normal one and an operating expense account on the abnormal one.

(The mother coil still counts 2 because both are physically there, one partly cut. If you finish a coil, tick
**Input Fully Used**: the rest becomes wastage and *Input Items Finished* is filled. Correct a count without changing
weight in *Metal Trade → Count Adjustments*.)

---

## Part 6 — A customer with a previous due

1. *Contacts → New*: `Rahman Steel House` (Company), Phone `+000 1700 000 001` → Save.
2. *Invoicing → Customers → Invoices → New*: one line *Earlier sale*, Quantity 1, Price `25000`, no tax → **Confirm**.

**Result:** the customer owes 25,000.

---

## Part 7 — Quotation with coils and pieces of the same product

### Step 7.1 Create the quotation
1. *Sales → Orders → Quotations → New*. Customer: `Rahman Steel House`.
2. A **yellow banner** appears: *Previous due of this customer: 25,000* with **See invoices**.
3. Tab *Other Info* → **Warehouse**: `MH Store`.
4. Lines (the same product twice, once per form):

| Product | Coil/Piece | Coil/Piece Qty | Quantity | Unit Price |
|---|---|---|---|---|
| Aluminium Sheet 1.2 mm | Coil | 4 | 330 | 330 |
| Aluminium Sheet 1.2 mm | Piece | 20 | 100 | 340 |
| Mirror 1.20-4F-304-SS Sheet | Piece | 20 | 100 | 370 |

   Choose the form, type the number — the kg is pre-filled (4 × 82.5, 20 × 5). Correct the kg to the real weight.
5. Column **Stock** (free weight and free coils / pieces per warehouse, the order's warehouse first):
   - Aluminium: `WH: 1990 kg (8 Coil · 2 Mother Coil · 50 Piece)` — nothing in MH
   - Mirror: `MH: 50 kg (10 Piece) · WH: 250 kg (50 Piece)`; optional column **LC Stock**: `LC-0425-001: 300 kg`

**Result:** total **179,900**; *Coils / Pieces* under Payment Terms: **4 Coil · 40 Piece**.

### Step 7.2 Customer invoices
Smart button **Customer Invoices** (1): invoices of this customer grouped by payment status; filters *Overdue*,
*Due Later* and *To pay*.

### Step 7.3 Print the quotation or a pro-forma invoice
**Print** (quotation) or **⚙ → Print → PRO-FORMA Invoice** (appears when *Sales → Configuration → Settings →
Pro-Forma Invoice* is on). The PDF shows:
- the form under each quantity: *330.00 kg* **(4 Coil)**, *100.00 kg* **(20 Piece)**;
- **Previous unpaid invoices**: each unpaid or partly paid invoice (number, date, due date, *Not Paid* /
  *Partially Paid*, total, unpaid) — here the earlier invoice of 25,000;
- **Previous Due 25,000**, **This Quotation 179,900**, **Total Due 204,900** (plus *Unused Advance* and *Balance after
  Advance* when the customer has one).

Switch the block off in *Metal Trade → Configuration → Settings → Previous due on quotations and invoices*.

### Step 7.4 Confirm
**Confirm**. A delivery order with 3 lines is created in **MH Store**.

---

## Part 8 — Delivery: stock is in another warehouse

### Step 8.1 Open the delivery
Sales order → **Delivery** → `MH/OUT/…`. A **yellow banner** says products are short. Columns: **Coil/Piece**,
**Coil/Piece Qty**, **Quantity** (reserved), **Coil/Piece Done**, **Stock in Warehouses**.

### Step 8.2 Ship the aluminium directly from the main warehouse
1. **Get Stock from Other Warehouse** → **How**: *Ship directly from the other warehouse to the customer*.
2. Proposed lines:

| Product | Missing | From Warehouse | Take | Coil/Piece Qty |
|---|---|---|---|---|
| Aluminium Sheet 1.2 mm (Coil) | 330 | WH | 330 | 4 |
| Aluminium Sheet 1.2 mm (Piece) | 100 | WH | 100 | 20 |
| Mirror 1.20-4F-304-SS Sheet | 50 | WH | 50 | 10 |

3. Set **Take = 0** on the mirror line (it will be brought to MH instead) → **Confirm**. Message *Delivery split*.

**Result:** new delivery `WH/OUT/…`, same sales order, 2 lines **4 Coil · 20 Piece**. On `MH/OUT/…` the aluminium lines
are greyed (cancelled). *Coil & Piece Stock* for WH now shows Aluminium **Outgoing 4 Coil / 20 Piece** and
**Free to Use 2 Mother Coil · 4 Coil · 30 Piece**.

### Step 8.3 Bring the missing mirror sheet to MH
On `MH/OUT/…`: **Get Stock from Other Warehouse** → *Bring it to this warehouse first* → only the mirror line
(Take 50, Coil/Piece Qty 10) → **Confirm**. Smart button **Supply Transfers** (1): WH/Stock → MH/Stock, 50 kg, 10 Piece.

### Step 8.4 Validate the transfer when the goods arrive
**Supply Transfers** → the transfer → **Validate**. Back on `MH/OUT/…`: **Ready**, banner gone, chatter *Stock arrived with transfer*.

### Step 8.5 Validate the two deliveries
1. `MH/OUT/…` → **Validate**. First customer delivery on a database with SMS: Odoo asks about an SMS → **Confirm** or
   **Disable SMS** (standard, once).
2. `WH/OUT/…` → the real number can be typed in the detailed operations (**Coil/Piece Qty**); if left empty the order's
   number is used → **Validate**.

**Result:** *Delivery Status* **Fully Delivered**; optional order-line column *Coil/Piece Delivered*: 4, 20, 20.
Aluminium in WH: **2 Mother Coil · 4 Coil · 30 Piece**. **Print → Delivery Slip** shows *(4 Coil)* and *(20 Piece)* on
separate lines; **Picking Operations** prints the same way.

---

## Part 9 — Customer return and exchange

### Step 9.1 Receive the return
1. Validated `WH/OUT/…` → **Return** → set Quantity **82.5** on the **Coil** line (0 on the piece line) → **Return**.
2. The return shows **Coil/Piece Qty 1**, form Coil → **Validate**.

**Result:** return *Waiting for Decision*; sales order blue banner *1 return(s) received*, button **Adjust Returns**,
smart button **Returns**; order filter *Return to Adjust*.

### Step 9.2 Decide: exchange
**Adjust Returns** → returned value **27,225** → **Send the goods again (exchange)** → **Confirm**.
**Result:** replacement delivery in MH for **82.5 kg / 1 Coil**; the return says *Exchanged*.

### Step 9.3 Send the replacement
MH has no aluminium coils: on the replacement delivery **Get Stock from Other Warehouse** → *Ship directly…* →
**Confirm** → validate the new `WH/OUT/…`. The coil line shows Delivered **330** again.

---

## Part 10 — Invoice, previous due and payment

### Step 10.1 Create the invoice
Sales order → **Create Invoice** → **Create Draft**. Lines: **4 Coil**, **20 Piece**, **20 Piece** (columns *Coil/Piece*
and *Coil/Piece Qty*). Banner: *Previous due 25,000 · total due with this invoice 204,900*. **Confirm**.

### Step 10.2 Print
**Print**: count under each quantity, and above the payment terms **Previous unpaid invoices** (the earlier invoice of
25,000 — this invoice is never listed), **Previous Due 25,000**, **This Invoice 179,900**, **Total Due 204,900**.

### Step 10.3 Partial payment
1. **Pay** → Amount `100000` → **Create Payment**.
2. *Sales → Orders*: optional columns **Customer Due** and **Payment** → **Partially Paid**.
3. Filters: *Not Paid*, *Partially Paid*, *Paid*, *To Invoice*, *Customer Has Due*, *Partially Delivered*, *Has Backorder*,
   *Return to Adjust*. Search a customer by phone: type `1700` → *Search Customer Phone / Email*.

**Advance payments.** Payments or credit notes not used yet show as **Unused advance**. On a posted invoice click **Add**
under *Outstanding credits* to deduct them.

---

## Part 11 — Return after invoicing: credit note

1. The replacement `WH/OUT/…` → **Return** → **Coil** line 82.5 → **Return** → **Validate**.
2. Sales order → **Adjust Returns** → **Reduce the order and give credit** → **Confirm**.
3. A **draft credit note** opens: 82.5 kg, **1 Coil**, **27,225** → **Confirm**.

**Result:** coil line **247.5 kg / 3 Coil**, the agreed price 330 kept; *Invoice Status* **Fully Invoiced**.

---

## Part 12 — Short delivery without backorder

1. New quotation: Rahman Steel House, main warehouse, Aluminium Sheet 1.2 mm · **Piece** · 10 (50 kg) at **340** → **Confirm**.
2. Delivery → Quantity **40**, detailed operations Coil/Piece Qty **8** → **Validate** → **No Backorder**.
3. Sales order → **Match Order to Delivered** → confirm.

**Result:** message *Order adjusted*; line **40 kg / 8 Piece**, price **340 kept**; chatter *50 → 40 kg*.

---

## Part 13 — Kiosks

New quotation: Rahman Steel House, warehouse **MH Store**, Mirror sheet **Piece** 12 (60 kg) at 370. The banner shows
**Previous due 104,900** (25,000 + the unpaid 79,900 of the first invoice) and **unused advance 27,225** (the credit note).
**Confirm**.

### Step 13.1 Sales Kiosk
*Metal Trade → Sales Kiosk*: columns **Late**, **To deliver today**, **Coming deliveries**, **Returns to adjust**. The new
card: **60 kg (12 Piece)**, **Short of stock**, *Not Invoiced*, **Due 104,900**. Click a card to open it; warehouse
selector at the top; refreshes every minute.

### Step 13.2 Inventory Kiosk
*Metal Trade → Inventory Kiosk* → **MH Store**: the delivery line *Missing 60 kg — in other warehouse* with
`WH: 200 kg (40 Piece)`; columns *Transfers between warehouses*, *Receipts expected*, *Customer returns to receive*,
*Cutting to do*.

---

## Part 14 — Reports

### Step 14.1 LC profit
`LC-0425-001` → **Profit & Stock**:

| Field | Value |
|---|---|
| Purchase Value | 705,000 |
| Received Weight / Coils & Pieces | 2,300 / 2 Mother Coil · 60 Piece |
| Weight Cut / Cutting Wastage | 920 / 10 |
| Sold Weight / Coils & Pieces | 487.5 / 3 Coil · 48 Piece |
| Returned Weight | 165 |
| Sales Revenue | 166,275 |
| Cost of Goods Sold | 151,834.17 |
| Gross Profit / Margin | 14,440.83 / 8.68 % |
| Weight in Stock / Coils & Pieces in Stock | 1,802.50 / 5 Coil · 2 Mother Coil · 62 Piece |
| Stock Value (managers) | 553,165.83 |

Why the cost is 301.51/kg for aluminium and not 303.30: the cut coils and pieces were added back into the **same
product**, so average cost spreads the 10 kg wastage over all 1,990 kg (600,000 ÷ 1,990).

### Step 14.2 Coils and pieces like kg
| Screen | What you see |
|---|---|
| *Inventory → Reporting → Stock* | kg columns plus **Coils/Pieces On Hand / Free / Incoming / Outgoing** and **Loose Weight**; use the warehouse panel on the left |
| *Metal Trade → Coil & Piece Stock* | one row per product, warehouse and form: On Hand, Free to Use, Incoming, Outgoing, Forecasted (count and weight); pivot view |
| Product → **Coils & Pieces** | the same report for that product. Aluminium WH now: **2 Mother Coil · 5 Coil · 22 Piece** |
| *Inventory → Reporting → Locations* | column **Coils / Pieces** per location and lot (e.g. `5 Coil · 2 Mother Coil · 22 Piece`) |
| *Inventory → Reporting → Moves History* | columns **Coil/Piece Qty** and **Coil/Piece**; group by *Coil / Piece* |
| *Inventory → Reporting → Moves Analysis* | measure **Coil/Piece Qty**; group by *Coil / Piece* |
| *Metal Trade → Stock by Lot and Form* | kg and count per location, lot, LC and form |

---

## Part 15 — Users, access and settings

### Step 15.1 Who can use what
*Settings → Users & Companies → Users* → open a user → tab **Access Rights** → section **Metal Trade**:

| Access right | Allows |
|---|---|
| Letters of Credit: User / Administrator | Create LCs and LC costs / also delete, banks |
| Coil Processing | Process cutting orders |
| Coil / Piece Count Adjustments | Correct counts without weight |
| Sales Kiosk / Inventory Kiosk | Open the kiosk |
| Customer Due | See due banners, *Customer Due* column, *Customer Invoices* button |
| Stock from Other Warehouse | *Get Stock from Other Warehouse* |
| Return Adjustment | *Adjust Returns* |
| Match Order to Delivered | *Match Order to Delivered* |
| Order Query & Demand Report | Order query, demand requests, market demand, LC planning, KPI dashboard |
| Weighbridge | Weighbridge tickets |
| Low Stock Alerts | Create and check alerts (everyone may read them) |

All are **on for every internal user** after installation. Untick one on a user: the button or menu disappears, and the
server also refuses it (*You are not allowed to use "Sales Kiosk"…*). Standard Sales / Inventory / Purchase rights still
apply as usual.

### Step 15.2 Settings
*Metal Trade → Configuration → Settings*:
- **New users get every feature** — untick to give features user by user; new users then get none.
- **Manage Users** · **Give every feature to all users** (one click, e.g. after you added staff with it unticked).
- **Previous due on quotations and invoices** (per company).
- **Book LC charges in accounting** (per company, off by default) — Step 18.6.
- **Where scrapped wastage is booked** (normal and abnormal scrap locations, per company) — Step 5.5.
- **Load Demo Data**.

### Step 15.3 Several companies or branches

The module follows Odoo's own rules, so nothing extra to set up.

**Stock is per company.** Each company — and each branch — keeps its own warehouses, its own coils and pieces and
its own reports. You only see a warehouse, a processing order or a count adjustment of a company you have selected
in the company switcher. Cutting in a branch warehouse puts the processing order in that branch by itself.

**A Letter of Credit can be shared with branches.** An LC opened by the head office can be used by the purchase
orders and LC costs of its branches, exactly like a journal or an account in Accounting. A *different* company never
sees it. Open the LC in the head office and the branch can select it; the received lots, the cutting and the LC
profit then stay under that LC.

**Customer due counts the whole group.** Previous due on a quotation or invoice sums the customer's open invoices
of the company and its branches, so a customer who buys from two branches shows one due.

**Reading across companies.** Tick several companies in the switcher (top right) to see them together, and use
*Group by → Company* on the LC list, processing orders and both coil/piece reports.

---

## Part 16 — A second product: short code, piece weight range, a second LC

Parts 16–23 follow a second story with a new product and a new LC, so every number of Parts 1–15 stays as shown.

### Step 16.1 Category prefix and short code
1. *Inventory → Configuration → Product Categories → New*: `Stainless Coils` · Costing Method **Average Cost (AVCO)**
   · **Short Code Prefix** `SS` → Save.
2. *Inventory → Products → New*: `SS 304 Coil 2.0 mm` · Goods · Track Inventory **By Lots** · Unit kg · Sales Price
   290 · Invoicing Policy *Delivered quantities* · Category *Stainless Coils*.
3. Forms:

| Form | Nominal Weight | Own Lot per Item | Min per Item | Max per Item |
|---|---|---|---|---|
| Coil | 1000 | ✔ | | |
| Piece | 5 | | 4.6 | 5.4 |

4. Save, then click **Generate Short Code** under *Internal Reference*.

**Result:** the Internal Reference is **SS0001**. The next product of the category gets SS0002. You can still type your
own code; the same code can never be used twice. To give codes to many products at once: product list → select →
**Actions → Generate Short Codes**.

### Step 16.2 The piece weight range
1. *Sales → New*: customer *Rahman Steel House* · product *SS 304 Coil 2.0 mm* · Coil/Piece **Piece** · Coil/Piece
   Qty `20` · Quantity `100` · Unit Price 300.
2. The line shows **Allowed Weight 92 – 108 kg** (20 × 4.6 … 20 × 5.4).
3. Change the Quantity to `130`. A warning appears at once, and saving is refused.
4. Discard the quotation (or **Cancel** it).

**Why.** 20 pieces cannot weigh 130 kg: either the count or the weight is a typing mistake. The same check runs again
when a delivery or internal transfer is validated, where the real weight is typed. Coils have no range, because no two
coils weigh the same.

### Step 16.3 Second LC and its first shipment
1. **Letters of Credit → New**: `LC-0925-002` · Beneficiary Shanghai Metals Co. · LC Amount `750000` → Save.
2. Purchase order under the LC: *SS 304 Coil 2.0 mm*, Coil **3**, Quantity **3000**, Unit Price **250** → **Confirm
   Order**. On the LC → **Mark as Opened**.
3. **Letters of Credit → Shipments → New**: LC `LC-0925-002` · Supplier Invoice `INV-7781` · B/L Number `BL-5521`
   · B/L Date 2026-09-10 · tab *Products & Cost Sharing*: *SS 304 Coil 2.0 mm*, Quantity 3000, Price 250 → Save.

**Result:** the shipment is **S1** of the LC. A large LC often arrives in 3–4 shipments; each keeps its own receipts,
its own coils and its own costs, so one shipment's duty never lands on another shipment's goods.

---

## Part 17 — Receive coil by coil from the packing list

1. **Letters of Credit → Shipping Lists → New** (a list typed by hand, without the purchase order button): Shipping List No. `PL-7781` · LC `LC-0925-002` · Shipment S1 ·
   B/L No. `BL-5521`.
2. One line per coil, as on the supplier's list:

| No. | Product | Size | N.W (kg) | G.W (kg) | Label No. | Container |
|---|---|---|---|---|---|---|
| 1 | SS 304 Coil 2.0 mm | 2.0*1219*COIL | 1010 | 1030 | K-2201 | TGHU8812345 |
| 2 | SS 304 Coil 2.0 mm | 2.0*1219*COIL | 995 | 1015 | K-2202 | TGHU8812345 |
| 3 | SS 304 Coil 2.0 mm | 2.0*1219*COIL | 990 | 1010 | K-2203 | TGHU8812345 |

   Choosing the product fills its purchase order line. Save.
3. When coil 1 is at the gate, click **Receive** on its line. The list becomes **Partly Received**; the receipt stays
   open.
4. **Receive** coils 2 and 3. The last coil validates the receipt by itself.
5. The supplier shipped 2,995 kg instead of 3,000: the 5 kg left over wait on a backorder receipt. Nothing more is
   coming, so open it (*Purchase order → Receipt*, the one still *Ready*) → **Cancel**.

**Result:** 2,995 kg of SS 304 in stock as **3 Coil**, each coil its own lot named after its label (**K-2201**,
**K-2202**, **K-2203**) with its real weight. The receipt belongs to shipment S1. A label is unique for ever, across every
product and every LC: typing K-2201 on any other coil, of any product, is refused. *Receive Coils by Label* (same menu) is the same list, one line per coil, for the
store keeper.

---

## Part 18 — Import costs into the goods

1. On the LC → tab **Costs** → add: *LC Margin (Deposit)* `75000` (no shipment — it belongs to the whole LC) →
   ✔ (Confirm).
2. On shipment S1 → tab **Costs of this Shipment** → add *Customs Duty* `60000` and *Clearing Agent* `15000`
   (Payment: Cash) → confirm both.
3. The shipment shows **Costs Not Yet in the Goods: 75,000** (the margin is bank collateral, not a cost).
4. Click **Put Costs in the Goods**. A landed cost opens with the two charges (**75,000**) on the shipment's receipt
   → **Validate**.

**Result:**

| Where | Figure |
|---|---|
| Shipment: Costs in the Goods / Not Yet | 75,000 / 0 |
| LC → Profit & Stock: Stock Value | **823,750** (748,750 goods + 75,000 costs) |
| Product cost | **275.04** per kg (823,750 ÷ 2,995) |
| LC → Margin & Refund: Security Deposit | 75,000 |

**How the cost is shared.** Cost types (*Letters of Credit → Configuration → Import Cost Types*) are ordinary records:
rename them, add your own. "Adds to the Goods" decides whether a charge raises the cost per kg. The starter types
follow the usual rule: duty, clearing agent, port, freight, carriage, insurance and labour **add to the goods**; the
bank's fees (bank charge, amendment fee, LC premium) are **expenses**; recoverable import VAT is a tax receivable
(if your VAT is not recoverable, tick "Adds to the Goods" on it); the margin is a deposit and never adds to the goods. The split **By LC Invoice Value** shares a charge by each product's share of the shipment's
invoice value, like a costing spreadsheet, even when the receipt was valued at another price.

**Step 18.4 Estimate now, final bill later.** Clearing and port bills usually arrive after the goods. Enter the
expected amount and tick **Estimate** on the cost line; *Put Costs in the Goods* uses it, so the stock value is right
at once. When the real bill arrives, type it in **Final Bill** on the same line and press the bill icon. If the
estimate was still outside the goods, the charge simply takes the real amount. If it is already in the goods, the
difference (up or down) is recorded as its own charge *Final bill difference* and put into the goods at once, on the
same receipt. The part of a late cost that belongs to coils already sold goes to the cost of goods sold.

**Step 18.5 Release the margin shipment by shipment.** The bank keeps the margin as collateral and releases it back
to your main bank account in proportion to each shipment's invoice value. On the shipment, **Invoice Amount** in the
LC currency gives **Margin Share** (margin × this shipment ÷ LC amount). When the bank releases it, press **Release
Margin**: the shipment's *Margin Released* and the LC's *Margin Released* go up, *Margin Still Held* goes down. What
is still held at the end is the refund, checked with *Mark Refund Verified*.

**Step 18.6 Booking the charges in accounting (optional).** *Metal Trade → Configuration → Settings → Letters of Credit
→ Book LC charges in accounting* is **off** after installation, and stays off in this story. Switch it on only after your
accountant has chosen the LC journal and the clearing, bank, cash and loan accounts, and has set an account on the
deposit and expense cost types. A typical mapping:

| Transaction | Debit | Credit |
|---|---|---|
| Margin deposit | LC margin deposit (asset) | Main bank |
| Bank charges, amendment fee, LC premium | Bank charges (expense) | Main bank |
| Duty, clearing agent, port, freight (charge for the goods) | LC charges clearing | Bank, or the agent when *On Credit* |
| Put Costs in the Goods | Stock valuation (in stock) and cost of goods sold (already sold) | LC charges clearing |
| Release Margin / Book Release / Book Refund | Main bank | LC margin deposit |

The supplier is paid by its own vendor bill from the purchase order, as usual in Odoo; the margin never pays the
supplier. Cancelling a confirmed charge reverses its entry. Leave the switch off when your import charges already
arrive as vendor bills, or they would be counted twice.

---

## Part 19 — A customer asks for more than you have: the order query

1. **Metal Trade → Order Query → New**: Warehouse *WH* · line *SS 304 Coil 2.0 mm* (search by name or by **SS0001**)
   · Form Coil · Coils / Pieces `4` · Asked Weight `4000`.
2. The line shows **Available 2,995**, **Short 1,005**, and *Where it is* per location.
3. Click **Quote Available Stock**. The customer window opens: **New Customer** · Name `Northside Builders` · Mobile
   `+1 555 0100` · Type B2B → **Confirm**. (For an existing customer, search by name or mobile; a missing mobile is
   saved on the contact.)

**Result:** a quotation for **2,995 kg / 3 Coil** for Northside Builders, and **1,005 kg** recorded in *Metal Trade →
Demand Not Served* with reason *Quoted Only the Available Stock*.

The other buttons: **Quote Full Demand** (quote all 4,000, record the 1,005 not in stock), **Pre-Order Quotation**
(nothing in stock, whole demand recorded), **Customer Left** (no quotation, whole demand recorded). A delivery that
goes out short without a backorder is recorded too. *Demand Report to Excel* exports the lot.

---

### Step 19.4 Follow it all: Order Workspace
**Metal Trade → Order Workspace** is the monitor of the sales counter. New quotations are made on the
**Quick Quotation** screen (Part 27); its button is at the top of the workspace.

The workspace shows order queries, completed ones, demand requests and kg short, a chart of query stages and of
unserved demand, and tabs with filters and grouping. Open a query from the list: stock by location per product, the
path query → quotation → delivery → invoice, and the recorded shortages. A query still in *Checking* (made on the
Order Queries menu) has the buttons **Quote Available**, **Quote Full Demand**, **Pre-Order** or **Customer Left**.
**Queries PDF** prints the list.

## Part 20 — Market demand, KPI dashboard and LC planning

### Step 20.1 Two requests, one real demand
1. *Contacts*: create `Harbour Tower Project` and `Rival Steel Traders` (companies).
2. **Metal Trade → Demand Requests → New**: Requesting Party *Northside Builders* · Party Type *Direct Customer*
   · End Customer *Harbour Tower Project* · Product SS 304 · Quantity `5000` · Confidence **High — confirmed** → Save.
3. New request: *Rival Steel Traders* · Party Type **Competitor** · End Customer *Harbour Tower Project* · SS 304 ·
   `5000` → Save.

**Result:** both requests share one **Demand ID** (*Metal Trade → Market Demand*): Underlying Quantity **5,000**,
Asked in Total **10,000**. Two traders asking for the same project's metal is one demand, not two. The second
request is marked *Same as Another*.

### Step 20.2 KPI dashboard
**Metal Trade → KPI Dashboard**, Product *SS 304 Coil 2.0 mm*:

| Tile | Value |
|---|---|
| Unique Market Demand | **1** (5,000 underlying) |
| Requests | **2** (10,000 asked in total) |
| Unique End Customers | 1 |
| Direct Demand / Competitor Demand | 5,000 / 5,000 |
| Linked / Duplicate | 2 |
| Demand Not Served | **1,005** |

Click a tile to open its underlying records. Product autocomplete accepts the name or short code;
Customer / Requesting Party also offers autocomplete. Period, category, product, customer and Quick Search
update the figures after selection/input. **Refresh** reloads changed source records.

Choose **Analysis Source** (unique demand, requests or confirmed sales orders) and **Group By**
(product/short code, customer, month or status). The dashboard shows a quantity bar chart and a complete
grouped table; the chart displays up to 12 groups. Demand Details and Request Details show products,
short codes, customers, quantities and statuses. **Interactive Graph / Chart** opens Odoo's bar/line/pie
chart controls; **Pivot Table** and **Search / Filter List** retain the dashboard filters and support
further searching, filtering and grouping. **Download PDF** prints the selected filters, KPI figures,
chart and full grouped table.

Customer filtering matches either the requesting party or end customer on requests and unique demand.
Customer grouping means requesting party for requests and end customer for unique demand. Sales and
deliveries use their own customer; stock alerts remain company/product totals for all customers.
Confirmed order analysis includes kg products only, uses order date, and respects normal sales access.
Its quantity is ordered kg; Sales Against Demand remains delivered kg linked to the underlying demand.

### Step 20.3 LC planning
**Metal Trade → LC Planning**: Category *Stainless Coils* → **Compute**.

| Confirmed Demand | Current Stock | Short Of | Review |
|---|---|---|---|
| 5,000 | 2,995 | **2,005** | **Buy** |

Potential (not yet confirmed) demand is shown apart, and goods already on a purchase order count as coming. The review
is a suggestion; lead time, price and cash decide the final LC quantity. **Print** gives the PDF.

---

## Part 21 — Delivery, weighbridge, low-stock alert, delivery report

### Step 21.1 A low-stock alert for the store
**Metal Trade → Low Stock Alerts → New**: Product SS 304 · Form **Coil** · Warehouse *WH* · Minimum Coils/Pieces `1`
· Tell: you → **Check Now**. Status **Enough** (3 coils free).

The form is laid out in four numbered steps (what, where, minimum, who), shows the rule as one sentence and the
current status in a coloured banner, and has a **Guide** panel on the right explaining every field with an example.

Use a *Store / Factory* location instead of a warehouse to watch one place, e.g. "fewer than 2 mother coils on the
factory floor" even while the godown is full. Free stock is on hand minus what open deliveries have reserved. The
check runs every hour and tells the people once when stock drops below the minimum, not on every run.

### Step 21.2 Deliver
Confirm the Northside Builders quotation → **Delivery** → **Validate** (press **Skip** when asked which coil goes out).
Delivered **2,995 kg**.

### Step 21.3 Weighbridge ticket
The ticket has three stages: **Weighed In → Weighed Out → Done**. The kanban view shows one column per stage, so
the gate sees at a glance which lorries are still on site.

1. The empty lorry arrives: **Inventory → Operations → Weighbridge → New** (also in the *Factory* app): Direction
   **Goods Going Out** · Transfer = the delivery · Vehicle `TRK-4471` · Goods `SS coil` · **Weight In** `11200` → Save.
   Stage **Weighed In**; the time is stamped.
2. Loaded, it comes back on the scale to leave: **Weigh Out** → **Weight Out** `14210` → **Done**.

**Result:** Gross 14,210 (the loaded weighing), Tare 11,200, Net Weight **3,010**, Weight on the Transfer 2,995,
**Scale − Transfer 15**. **Done** posts the comparison on the delivery; **Print** gives one page with the two copies,
*FOR KEEPING* and *FOR SUBMISSION*. For goods coming in it is the other way round: heavy when it arrives, light when
it leaves.

### Step 21.4 The alert fires
Back on the alert → **Check Now**: status **Low**, 0 coils free. The people in *Tell* receive a message (and e-mail).

### Step 21.5 Delivery report
**Inventory → Reporting → Delivery Report** (or *Metal Trade → Delivery Report*): rows **Warehouse**, then add
**Store** to see both. SS 304 in WH: **2,995 kg, 3 Coil**. Customer returns count negative. The KPI dashboard now shows
Delivered **2,995** and Low Stock Alerts **1**.

---

## Part 22 — Metal Dashboard

Home screen → **Metal Dashboard**: one page over Metal Trade, Letters of Credit and the Factory.

| Part | What it shows |
|---|---|
| Filters (stay on top) | Period (This month / Last 30 days / This quarter / This year, or dates), warehouse, **product by name or short code**, category, customer / vendor, Letter of Credit, all with autocomplete. Active filters show as chips; *Clear all* resets |
| KPI cards | Sales revenue, delivered kg and coils/pieces, stock on hand (value for inventory managers), running LCs and those expiring within 30 days, LC gross profit and costs not yet in the goods, kg cut and wastage %, demand not served, market demand, low stock alerts, lorries on site. Click a card to open the records behind it |
| Charts | Sales and deliveries by month, stock by form and by warehouse, top products, gross profit per LC, cutting per week with wastage, demand not served, weighbridge per day |
| Lists | Letters of Credit with sold-of-received progress and days to expiry, shipments on the way, lorries on site, low stock alerts, latest cuttings, top customers with their due |
| Analysis | One table grouped by product, category, customer, warehouse, salesperson or month: orders, sold kg, revenue, delivered kg, not served kg; search in the table, sort by any column, totals |

Each user sees only the sections of their rights (sales, stock, stock value, LCs, factory, demand, weighbridge).
**Print** prints the page. Letters of Credit, LC Lots, Shipments, Packing Lists and Weighbridge also have kanban views
(and pivot / graph where there are figures to add up).

---

## Part 23 — Amendments, the part paid outside the LC, Incoterms, shipment progress and expiry

These steps continue with `LC-0925-002` from Part 16.

### Step 23.1 Planned shipments
LC → **Planned Shipments** `3`. The LC shows **Shipment Progress 1 / 3 received**. A shipment counts as soon as its
receipt is validated. The same progress appears in the LC list, the kanban card, the reconciliation PDF and the
Metal Dashboard.

### Step 23.2 Amend the LC
The bank extends the expiry by 90 days and charges 2,500. LC → **Amend** → New Expiry Date (today + 90) · Bank Charge
`2500` · Reason `Second shipment delayed by the supplier` → **Apply**.

**Result:** amendment **LC-0925-002 / AMD-1** with the old and new values side by side; the LC's expiry date is updated;
a confirmed LC cost *Amendment Charge* of 2,500 is added; the chatter records what changed. Every amendment is listed on
the **Amendments** smart button and in the reconciliation PDF.

### Step 23.3 The part paid outside the LC
When part of the goods is paid to the supplier directly (cash or TT), not through the bank: LC → tab **Paid Outside
the LC**. *Total PO Value* and *Paid Outside the LC* (PO value minus LC amount) are filled for you; type your own
figure if the agreement differs, e.g. `50000`. Add each payment as it is made (1st, 2nd, 3rd...): `30000`, Cash,
reference `CASH-1`.

**Result:** Cash Paid **30,000**, Cash Still Due **20,000**. *Adjust / Short* records a correction agreed with the
supplier.

### Step 23.4 Incoterm: no charge counted twice
Shipment S1 → **Incoterm** `CIF`. On CIF the supplier's price already pays sea freight and insurance. Add a cost
*Sea Freight* 8,000 and confirm it: Odoo refuses, and says why. If it really is an extra charge, tick **Paid on Top of
the Incoterm** on the cost line. On FOB the same charge is accepted. Mark your own cost types with **Covered by
Incoterms** (freight, insurance or duty) in *Letters of Credit → Configuration → Import Cost Types*.

### Step 23.5 Expiry warning
LC **Expiry Date** within 30 days: the form shows an orange banner, the list line turns orange (red once expired) and
the kanban card shows the days left. Every day Odoo checks running LCs and gives the **Responsible** person a to-do
30, 15 and 7 days before expiry and on the day, once each. A new expiry date (for example through an amendment)
starts the warnings again.

### Step 23.6 LC amount in the company currency
For an LC in a foreign currency, the form shows **Exchange Rate** (from the currency rates at the opening date;
type the bank's rate if different) and **LC Amount (Company Currency)**.

## Part 24 — Variant selling price

A product that comes in several sizes or thicknesses is a template with **variants**. Odoo prices a variant as the
template's *Sales Price* plus an *extra price* typed on each attribute value, which is awkward when you simply know the
price of each variant. Type that price on the variant instead.

### Step 24.1 A product with variants
*Inventory → Products → New* `SS Sheet (variants)`, Sales Price `100`. On tab **Attributes & Variants** add the
attribute **Thickness** with the values `1.0 mm` and `2.0 mm`, and give `2.0 mm` the old-style extra price `15`.

**Result:** two variants. `1.0 mm` sells at **100**, `2.0 mm` at **115** (100 + 15).

### Step 24.2 Type the variant's own selling price
Open the `2.0 mm` variant (*Variants* smart button). Under **Pricing**, **Variant Selling Price** `130`.

**Result:** the **Sales Price** of this variant is **130**, and **Extra Price** shows **30** by itself (130 − 100); the
extra price of 15 on the attribute value is no longer used for this variant. The `1.0 mm` variant and the template stay
at 100. Quotations, invoices and pricelists use 130 for `2.0 mm`.

### Step 24.3 Change the base price later
Change the template Sales Price to `110`. `1.0 mm` becomes 110; `2.0 mm` stays **130** and its **Extra Price** becomes
**20**. Empty **Variant Selling Price** to go back to the usual way (base price + the attribute's extra price).

The *Variants* list shows **Variant Selling Price** and **Extra Price** columns, so many variants can be filled in
one go. Typing a *Sales Price* on a variant that already has its own price changes that price only, never the
template's.

## Part 25 — Shipping lists: part shipments, and the LC at the port

The supplier does not send an order in one go. Some goods are ready first, or a part of a quantity, or a whole order.
Each time goods are sent there is a **shipping list**, named after the purchase order and a letter: **T038A** for the
first shipment of order T038, **T038B** for the next. Goods of two orders in one shipment give **T038BT039A** (the numbers side by side), and a quality can follow after a dash: **T038DT043A-7K**. The goods
go under a Letter of Credit only when they reach the port.

Every product is one mother coil or one crate (12 pieces in it), counted by its weight in kg: nobody types a coil or
crate quantity. The weights of each coil come when the goods arrive.

### Step 25.1 The purchase orders
Order **T038**: SS Mother Coil `10000` kg, SS Crate `600` kg. Order **T039**: SS Mother Coil `6000` kg. Only the product
and the kg. No Letter of Credit, no coil weights yet. Confirm both.

### Step 25.2 The supplier sends goods: Create Shipping List
Open order T038 → **Create Shipping List**. The window lists the order lines with *Ordered*, *Sent Before* and
*Sent Now*: keep the goods that are ready, type the kg (a part of a line is fine): mother coil `6000`, crate `600`.

**Result:** shipping list **T038A** (state *On the Way*), tab **Goods Sent**. The next time, the window offers what is
left (mother coil 4,000 kg) and the list is **T038B**. Tick several orders of one supplier in the purchase order list and
choose *Create Shipping List* from the Action menu to put goods of two orders in one shipment: **T038BT039A**. Each
order keeps its own letter. Type a **Quality** (`7K`) on the list and it follows the number after a dash. A shipping list holds one supplier's goods. To cancel a list, archive it: its goods can be
sent again.

### Step 25.3 The goods reach the port: validate the delivery
Open **T038A**. Choose the **Letter of Credit** `LC-0925-002` (and the B/L No.). Tab **Coils & Crates**: add one line per
coil or crate: choose the *Goods*, and type **N.W** and **G.W**. The **Label No.** is made for you: `T038A.01`,
`T038A.02`... (`T039A.01` for the goods of order T039). Then **Validate Delivery**.

| Goods | N.W (kg) | G.W (kg) | Label |
|---|---|---|---|
| SS Mother Coil | 3010 | 3040 | T038A.01 |
| SS Mother Coil | 2990 | 3020 | T038A.02 |
| SS Crate | 600 | 640 | T038A.03 |

**Result:** the goods are under the LC; each coil and crate is its own **lot named after its label**, with its real weight
and the LC on it; a shipment of the LC is made for you, with the B/L; the receipt is validated for the 6,600 kg that came
and the 4,000 kg still to come wait on a backorder for the next shipment (T038B). Without a Letter of Credit the delivery
cannot be validated. The next shipment of the same purchase order may come under a **new** LC (or the old one): the LC belongs to the shipping list, and each coil keeps the LC of its own shipment.

### Step 25.4 The vendor bill, paid by the LC and by TT
The supplier's invoice is a **vendor bill**, and the bill handles both payments. On the list → tab **Invoice & Payments**
→ type the **Supplier Invoice No.** and date → **Create Vendor Bill**. The bill holds the goods sent at the order's prices
(not what was received: payment does not wait for the delivery); the list's **Invoice Amount** is the bill's total. Post it.

The bill has two buttons at its top, **Shipping List** and **Letter of Credit**, to jump to them.

On the bill press **Register Payment** for each payment. Besides the amount, the window asks **Paid By** and **Rate**:
- **LC payment (bank):** the rate of that payment date is brought for you.
- **TT (paid directly):** the rate is asked: type the rate of that transfer. A TT can come in several parts.

**One LC payment for several deliveries:** the bank pays the LC once, but the deliveries under it (T038D and T043A, say) each have
their own bill. On the Letter of Credit press **Register LC Payment**: type the **LC amount paid** and the rate (the rate of the
payment date is brought; type the bank's if it differs), the account it was paid from and the bank's reference. The window lists
the posted vendor bills of the shipping lists under this LC and shares the amount over them by what each still has to pay; change
a share if the LC pays them differently (they must add up to the amount). Each share becomes an LC payment of its own bill, at the
same rate; the LC shows an **LC Payments** button. The LC can be paid in several parts (a part from the margin account, the rest from the
bank: choose the account in **Paid From** each time) and entered whenever its document is at hand, before or after the delivery and
the TT: what is still to pay is shared again, and the cost goes into the coils when the last part completes the bill. Then pay each bill's TT balance from the bill as above.

Each payment is booked at its own rate, so an LC and a TT on the same day can differ. The list shows **Paid by LC**, **TT
Balance** (invoice − LC payment), **Paid by TT**, **Still Due**, the **LC Rate**, **TT Rate**, **Average Rate** and the
**Saving from the TT Rate**.

**It goes into the cost by itself.** When the bill is fully paid and the goods are received (whichever comes last: the last payment
or the delivery), what was paid goes into the cost of the received coils, with no button to press. The goods were valued when received; the difference
with what was really paid (LC + TT, in company currency) is shared over the products of the list by their invoice value,
like any import cost, so every product's cost per kg is what was really paid. A cheaper TT rate lowers the cost. Once per
list. A note on the list records it. If something stops it (a product not valued by lot, for instance) the note says what; fix it and press
**Put Payments in the Goods Cost**. The cost goes **only on the coils of this delivery**, never on the rest of the product's stock: the product must be
set to *Valuation by Lot/Serial* (Inventory tab of the product) with average cost, so each coil keeps its own cost per kg
(old stock 300, this delivery 390, the next 330) and a sale takes the cost of the coil that goes. Without it the delivery's
cost would blend into one average for all the stock, and Odoo refuses. If goods are valued automatically in accounting, the extra cost is credited to the exchange difference account that
Odoo debited when it reconciled the bill with the payments, so profit does not change.

A list is **Received** only when what was sent has been weighed (a short of 2% is allowed); until then it stays **Partly Received** and the list says how many kg of the kg sent are in. Add the remaining coils and validate again, or correct the kg sent if the supplier really sent less. The payments go into the cost only when the list is Received, so a few coils never carry a whole invoice.

### Step 25.5 Print the documents

On a shipping list, **Print Packing List** prints the coils container by container (N.W, G.W, label, B/L weights) with a
subtotal per container and the total in red, and **Print Commercial Invoice** prints the goods with quantity in MT,
price per MT and amount, a subtotal per order when the list covers several orders, the container count, and what the
LC paid, the TT balance and what is still due. On the LC, **Print Order Tracking** prints every ordered product against
the shipping lists under the LC: ordered, sent on each list, total shipped and the balance still to come.
The LC also has **Print Packing Lists** and **Print Commercial Invoices** (every shipping list under the LC), and the
shipment has **Print Cost Sheet** (products, value share, allocated cost, landed cost per kg, and its charges).
All of them also sit under the **Print** menu (gear icon) of the record. The payments block of both shipping list
documents shows what the LC paid and what TT paid, each at its own rate, the TT balance and what is still due.

**Coil labels.** **Print Coil Labels** (on the shipping list, the shipment and the LC) prints one sticker per coil or
crate, six to an A4 page: coil number, product, coil/crate no., N.W, G.W, supplier, LC, purchase order, shipment,
shipping list, B/L, container, what is on hand of that coil and its cost per kg, with a QR code carrying all of it and a
barcode of the coil number. Print it after the delivery is validated so on-hand and cost are filled.

**Smart buttons.** The LC, the shipment and the shipping list each open what belongs to them: Products, Stock (on
hand, per location), Stock History (every move of their coils), Valuation (the value of each move in and out), Unit
Cost History (Odoo's average cost after each move), Sales (orders that took their coils), Purchases, Vendor Bills,
Landed Costs, and the LC / shipment / shipping lists they belong to.

**Shipment charges and LC charges.** A charge entered on a *shipment* (C&F agent, freight, duty, toll, labour...)
goes into the cost of that shipment's coils only, by value, when its bill is posted and the goods are received. A
charge entered on the *LC itself* (Costs tab of the LC: bank commission, amendment, premium) is a period expense unless
**Adds to the Goods** is ticked; when ticked, it goes into the cost of every coil received under the LC, by value, as
soon as the LC is marked **Goods Received** (or earlier with **Put LC Charges in the Goods**, over what has arrived so
far). Either way each coil (lot) keeps its own average cost, and a margin (security deposit) never goes into the goods.

**Shipment stage.** Validating a shipping list moves its shipment on by itself: *Arrived* while it is partly received,
*Goods Received* when every list of the shipment is received. *Costed* and *Closed* stay manual.

**Port and factory:** to follow the goods from the port to the factory, set the warehouse to receive in two steps
(*Inventory → Configuration → Warehouses*) and call its *Input* location "Port": validating the delivery receives the goods
at the port, and an internal transfer sends them on to the factory. The lot and its LC stay the same.

## Part 26 — Landed charges: C&F agent, transport, labour, toll, travel, token of appreciation

Besides the supplier's invoice, a delivery carries charges of its own. They are a **landed cost**: they go into the cost of the
goods that were delivered, in proportion to each product's price × quantity (its invoice value), so no product gets more or
less than its share, and with average cost (valued by lot) only the coils of that delivery change.

### Step 26.1 Enter the charges
Open the shipment of the delivery (or the list of costs on the LC) → add one line per charge: **Cost Type** (*C&F Agent*,
*Inland Carriage*, *Labour & Unloading*, *Toll*, *Travel*, *Token of Appreciation*, or your own: *Letters of Credit →
Configuration → Import Cost Types*), the amount, and **Paid To**, the supplier of the bill.

### Step 26.2 Create the vendor bill
Select the charges → **Action → Create Vendor Bill** (or the bill icon on a line). One vendor bill is made per supplier and
currency, with one line per charge, and the charge shows its bill. This is the accounting of the charge: the bill is paid like any
vendor bill.

### Step 26.3 Post the bill: it lands by itself
When the bill is **posted**, each charge is confirmed at the **real amount of the bill** (if the agent billed more than the
estimate, the bill wins; a charge already in the goods gets the difference added or taken back) and, once the goods are received,
it goes into their cost by itself: the shipment shows the landed cost and every product's cost per kg follows. A bill posted
before the goods arrive waits and lands with the delivery. If something stops it (a product not valued by lot), the shipment's
note says what; fix it and press *Put Costs in the Goods*.

### Step 26.4 See it
*Letters of Credit → Reporting → Landed Cost per Product*: every charge on every product (LC, shipment, charge type, quantity,
cost before, the charge, cost after, charge per kg). Group by LC, shipment, product or charge type, or open the pivot. The LC
shows its vendor bills of charges too.

---

## Part 27 — Quick Quotation (keyboard screen for salesmen)

**Sales → Orders → Quick Quotation** (also **Metal Trade → Sales → Quick Quotation**). One screen, keyboard first:

1. Type the customer's name or phone; the right panel lists customers with their previous due. **Enter** picks.
   Customer not in the list? The last row is **+ Add new customer** (or press **Enter** when nothing is found):
   type the name, mobile and, if you like, the address, and press **Enter** — the customer is added and chosen.
   What you had typed is carried over. A mobile that already belongs to a customer is refused with that
   customer's name, so nobody is added twice. The new customer's chatter says who added them.
2. Type the item name or short code; the right panel **List of Stock Items** shows the free kg of every item
   (**In stock only** ticked by default). **↑/↓** move, **Enter** picks.
   A product made in several variants (grade, surface, size, length…) is **one row** ("120 variants"). Picking it
   opens **Configure**: one row per attribute, like Odoo's *Configure your product*. **↑/↓** change the attribute,
   **←/→** change the value (the mouse works too); each value shows the kg free with the other choices kept, and a
   combination that is not made is dimmed. **Enter** takes the chosen variant to its locations. You can also type
   values in the item box — `Mirror 201 3F` lists only those variants.
3. The panel shows **Locations of the item** with free kg and coils / pieces in each. **Enter** picks the location
   (or *No location* to let the warehouse decide).
   The **Size** box comes next: type the size the customer asks for (e.g. `4 x 8 ft`, `1220 x 2440 mm`) or just press
   **Enter** to leave it empty. The size stays on the order line and goes to the delivery and the invoice; it prints
   under the product on the quotation, pro-forma, delivery slip, picking list and invoice. On the order, delivery
   and invoice forms it is the **Size** column, which can be typed or changed there too.
4. Choose the **Form** (Mother Coil, Coil, Piece, a leftover form...) next to the count; type the count, **Enter**
   (the kg is offered from the form's nominal weight), the quantity in kg the customer asks, **Enter**, the rate (the selling price is filled),
   **Enter**: the line is added and a new empty line starts. A quantity above the free stock of that location shows
   in orange.
5. **Ctrl+S** (Save Quotation) or **Ctrl+Enter** (Save & Confirm). The screen asks **"Did the customer want more than
   this?"**: type the kg the customer wanted next to an item, or just press **Enter** if that was all. A line still
   being typed is added by itself. **Customer Left** saves no quotation and keeps what was asked.
   Each save is also an order query with demand requests; what the customer wanted but did not get (the extra typed
   in the question, or a quantity above the free stock) is kept under **Demand Not Served**, so the workspace, the
   KPI dashboard and the demand reports count it.
   **Esc** goes one step back; **Backspace** in an empty item box brings the previous line back to edit.

After saving, the green strip says what was made (*Quotation saved — not confirmed yet*, or *Sales order confirmed
— the delivery is created*) and has **Print**, **Email** and **SMS** (Odoo's own windows) next to **Open**. The
quotation's chatter gets a table per product: what the customer wanted, what was quoted, how much was free in stock at
that moment, whether it was in stock, and what was not served.

Each line keeps **Deliver From** (the chosen location, also on the quotation's lines): its warehouse makes the
delivery and the goods leave from that location. Access: **Settings → Users → Metal Trade → Quick Quotation**.

## Part 28 — Stock by origin, cost on a date, and the operations dashboard

**Stock grouped by where it came from.** Every coil (lot) remembers its Letter of Credit, purchase order, shipping
list and shipment; coils cut from it keep them. In *Inventory → Stock* (and *Stock by Lot and Form*) search by
**Letter of Credit**, **Purchase Order**, **Shipping List** or **Shipment**, or group by them from the search panel.

**Cost History.** On a product, the **Cost History** button (inventory managers) shows what the product cost on a
chosen day: choose the date (and a variant if you like) and press **Show**. Every coil in stock that day is listed with
its LC, purchase order, shipment and shipping list, its weight, its cost per kg and its value, with the average cost of
the day on top. **Group by LC, Order, Shipment...** opens the same coils as a list to group and total.

**Metal Dashboard → Operations.** Buttons to Shipping Lists, Shipments, Purchase Orders, Sales Quotations and Quick
Quotation; how many LCs, shipping lists, shipments and purchase orders are in progress and complete; the stock per
form (mother coils, leftover coils, coils, crates, pieces); the stock per LC, purchase order, shipping list and
shipment; and the order desk (queries, quoted, customer left, demand requests, kg not served). Every number opens its
records. The dashboard is for administrators and the people they choose (**Settings → Users → Metal Trade → Metal
Dashboard**); it is no longer given to every user.

## Part 29 — Sold products per lot, choosing lots with their kg, and where a lot came from

A product's quantity is always kg; it can be sold as mother coils, coils, leftover coils, pieces or crates, and every
lot of the product keeps its Letter of Credit, purchase order, shipping list and shipment.

**Sales per Product & Lot** (*Metal Trade → Sales* and *Letters of Credit → Reporting*): every product that left for a
customer, lot by lot, with the form and count it went out in, the kg, the cost of that lot, the sale and the margin;
returns count back. Grouped by product by default; group by LC, purchase order, shipping list, shipment, lot, customer
or month; **Print** gives the PDF grouped by LC. The LC, the shipment, the shipping list and the purchase order have a
**Sold Products** button (and **Print Sold Products**), and the Metal Dashboard has **Sold products by origin**.

**Choosing lots in Quick Quotation (optional).** When the product's locations show, the panel also lists **Lots
(optional)**: every lot of the product with free stock, wherever it is, with its LC. Type the kg to take from each (or
**All**) and press **Use chosen lots**: 50 kg from lot A and 60 kg from lot B in the store, 70 kg from lot C in another
warehouse. Lots in different places become separate lines, each delivered from its own place, and the delivery
reserves exactly those kg from those lots. Skip it and the warehouse chooses at delivery as before.

**Where a lot came from, in the chatter.** When the seller chooses lots (Quick Quotation or the lot button on the order
line), when the warehouse answers *Which lot goes out*, and when a delivery is done, the quotation and the delivery
get a table, product first: product, lot, quantity (kg and form, e.g. 2 Piece), Letter of Credit, purchase order,
shipping list and shipment. Administrators also have smart buttons on the sales order and the delivery: **Lots**,
**Letters of Credit**, **Shipments**, **Shipping Lists**, **Purchases**.

## Part 30 — Quick Invoice (salespeople take payments)

**Metal Trade → Sales → Quick Invoice** (also **Sales → Orders → Quick Invoice**), the same keyboard-friendly look as
Quick Quotation. Access: **Settings → Users → Metal Trade → Quick Invoice**.

1. **Find the customer** by name, mobile, a sales order number or an invoice number. With nothing typed, the customers
   with the biggest due are listed, together with every customer whose goods left but are not invoiced yet; each row
   shows **Due** and **To invoice**. Before a customer is chosen, the screen lists **Delivered, not invoiced**: every
   such order with its customer, salesperson and delivered value — click a row to open that customer and invoice it.
2. The screen shows **Total Due**, **Overdue** and **Advance**, the **open invoices** (with their sales orders and
   products, overdue in red, a print button each) and the **orders delivered but not invoiced**.
3. **Invoice on: Delivered** (default) or **Ordered**, then **Invoice** on an order: the invoice for what was delivered
   and not invoiced yet is made and posted. **New Invoice** opens Odoo's own invoice form for a manual one.
4. **Take a payment**: type the amount received, choose where the money goes (cash or bank), press **Take Payment**
   (**Ctrl+Enter**). The window **How is this payment shared?** fills the open invoices oldest first; change any amount
   if the customer says so; what is not shared stays as the customer's **advance**. **Confirm Payment**.
   Example: four invoices of 5,000 (20,000 due), the customer pays 15,000 → 5,000 / 5,000 / 5,000 / 0, or any split.
5. After paying: **Print Receipt**, **Print Due Statement** (open invoices, totals and last payments, as a PDF).

## Part 31 — Quick Inventory Delivery (the store delivers; charges go on the order)

After the salesperson's quotation is confirmed, the store person does the rest on one screen:
**Metal Trade → Inventory & Operations → Quick Inventory Delivery** (also **Inventory → Operations → Transfers →
Quick Inventory Delivery**). It is a menu entry; nothing opens it by itself. Access: **Settings → Users → Metal Trade →
Quick Inventory Delivery**. The store person needs normal Inventory rights. Each extra step needs its own right:

| Step | Right needed (Settings → Users) |
|---|---|
| Add labour / transport / other charges | **Metal Trade → Delivery Charges** |
| Take a line from another warehouse | **Metal Trade → Stock from Other Warehouse** |
| Credit or Exchange after a return | **Metal Trade → Return Adjustment** |

**Customer due** on the card is for sales, not for the store: only an administrator, or a salesperson who also has
**Metal Trade → Customer Due**, sees it.

The Metal Dashboard has buttons for **Quick Quotation**, **Quick Inventory Delivery** and **Quick Invoice** (top
shortcut row and the Operations links), each shown to who has that right.

The invoice is not made here: the order waits under **Quick Invoice → Delivered, not invoiced** for the salesperson.
Without the other-warehouse right only this warehouse's stores are offered.

1. **Deliver** tab: every delivery waiting to leave — **Ready** ones on top, then those **Waiting for stock**, oldest
   first in each — with order, customer and mobile, salesperson, warehouse, kg and coils / pieces. The chips **All ·
   Ready · Waiting for stock · Late · Today** filter the list and show how many each holds. Type a customer name, mobile, sales order
   or delivery number to find one; choose a warehouse to see only its deliveries. **↑/↓** and **Enter**, or click.
2. The delivery opens with **Customer & order** on the right: customer, contact, mobile (tap to call on a phone),
   address, sales order, salesperson, customer reference, customer due and the order note.
3. Each product line shows the ordered kg (and coils / pieces). **From**: the store it leaves from —
   every store of this warehouse with its free kg, then stores of **other warehouses**. A line from another warehouse
   leaves on its own delivery of that warehouse (the rest of the order stays on this one). **Give (kg)** is filled with
   the ordered kg: change it if less or more leaves; orange means more than is free in that store. Type the
   coils / pieces next to it, and change the **form** if it leaves differently (a coil sold, pieces given): the list
   has the product's forms and every form the company uses. **Size** shows the size asked on the order and can be
   typed or corrected. Every change of kg, form, count or size is written in the chatter of the delivery **and** of
   the sales order ("Changed at delivery… kg 200 → 190, form Coil → Piece, size "4 x 8 ft" → "5 x 10 ft""), and the
   new size and form go on the order line, so the invoice prints what really left.
   **Lot** (products tracked by lot): the lot Odoo reserved is shown, and the salesperson's choice when there is one.
   Another lot with free kg can be chosen, or **Type a lot number…**. When the stock in the store has **no lot at all**
   the box turns orange and the lot is required: choose it, or type the correct number (ask your administrator) —
   that stock gets the lot and leaves; the chatter of the delivery and of the lot say who did it.
4. **Validate** (**Ctrl+Enter**). The question **How much is going out?** lists ordered, going out and the rest.
   When less than ordered leaves, choose **Backorder** (deliver the rest later on a new delivery) or **No backorder**
   (the customer will not take it).
   **Charges to the customer**: type the **Labour** and **Transport** amounts for this delivery, and **+ Add another
   charge** for anything else (crane hire, unloading…), with what it is for. Empty lines are ignored. They are added to
   the sales order as lines (*Labour Charge*, *Transport Charge*, *Other Charge* — service products whose taxes and
   income account can be set) and **invoiced by the salesperson with the goods**. The store makes **no invoice**.
   **Validate** (**Enter**).
5. The green strip says what left, where the rest went and which charges were added, with **Delivery Slip** to print.

The same charges can be added from the delivery form: **Add Charges** (outgoing deliveries of a sales order). The sales
order's chatter lists every charge, who added it and at which delivery.

**Returns.** The **Return** tab lists done deliveries, newest first. Open the one the goods came back from, type the kg
(and coils / pieces) under **Back now**, **Receive Return**. The goods are back in stock at once; then
**Credit or Exchange** opens the usual return decision (send the goods again, or reduce the order and give credit),
or press **Later** and the salesperson decides from the order.

**Stock without a lot (the normal Validate button too).** A product tracked by lot whose stock was put in without
one used to stop at Odoo's *You need to supply a Lot/Serial Number*. Now **Which Coil / LC Goes Out** opens instead,
shows the kg lying **without a lot**, and takes either an existing lot (**Lots / Coils**) or a number typed in
**Or Type the Lot / LC Number**. On **Use these lots** only the kg that leave get the lot — label only: quantity, place
and value do not change — and the delivery is validated. **Skip** explains what is missing instead of failing.
Products valued per lot are not relabelled this way: correct them with an inventory adjustment.

## Part 32 — Lot / Serial Number Generator

**Inventory → Operations → Adjustments → Lot / Serial Number Generator** (also **Metal Trade → Inventory & Operations**).
For products tracked by **lot** or **serial number**. Access: **Settings → Users → Metal Trade → Lot / Serial Number
Generator**; pressing **Apply** also needs **Inventory: Administrator**.

1. Choose what to do:
   - **Give numbers to stock without a lot / serial** — stock put in before tracking was switched on, or by an import
     without numbers. Each store's stock gets **one new lot**; a serial-tracked product gets **one serial number per
     unit**. Only the label changes: quantity, place and value stay (no stock move). The lot's chatter says who did it.
   - **Put demo stock on tracked products with no stock** — for test and demo databases: each product gets
     *Lots per Product* lots of *Quantity per Lot* (0 = one coil of the product's first form, else 10), or
     *Serial Numbers per Product* units, through Odoo's inventory adjustment (moves and value as usual; one coil / piece
     counted per lot).
2. Optionally limit to some products or a category, and set the prefixes. Numbers look like
   `LOT-AL12-261014-0001`: prefix, product code, date, running number — never one the product already has.
3. **Preview** lists each product and store with what will happen and how many numbers; nothing changes yet.
   Reserved stock keeps no number until it is unreserved; products valued per lot are left alone.
4. **Apply**. The list shows the numbers made. Running it again only finds what is still missing.

## Part 33 — Payment methods: cash, cheque, mobile wallets

**Ready by itself.** When the module is installed or upgraded — or when a chart of accounts is installed later — every
company gets, once: its cash journals marked *Cash*, bank journals *Bank Transfer*, a **Cheques** journal, and the
mobile wallets usual in its country (for example a company in Bangladesh gets bKash, Nagad, Rocket and Upay). A
journal removed afterwards is not made again.

**Add more later:** **Accounting → Configuration → Accounting → Set Up Payment Methods** (also **Metal Trade →
Configuration**), accounting administrator. Type the mobile wallets customers pay with, separated by commas, and
**Set Up**. It makes a **Cheques** journal and one journal per wallet — each a bank-type journal with its own account,
so every method is posted and reconciled apart — and marks existing cash journals *Cash* and bank journals *Bank
Transfer*. Pressing it again only adds what is missing. A journal's kind can also be set on the journal itself
(**Payment Method Kind**).

**Taking a payment** — **Pay** on an invoice, or **Take a payment** in Quick Invoice — choose the journal:

| Kind | Asks for |
|---|---|
| Cash | nothing more |
| Cheque | **cheque number** (required), cheque date, bank |
| Mobile wallet | **sender's mobile** and **transaction ID** (required), sender's name |
| Bank transfer | nothing more |

The details stay on the payment (searchable by cheque number, transaction ID or mobile), print on the payment receipt,
and show on the invoice: the **Payments Received** tab and the invoice PDF list every payment with its date, journal,
details and amount.

**Delivery charges on the invoice.** Labour, transport and other charges added at delivery are lines of the sales order
(e.g. *Transport Charge — Truck to the site*). They are invoiced with the goods — from the order's **Create Invoice** or
from **Quick Invoice**, which counts them in full even on the *Delivered* basis — and print on the invoice like any line.

## Part 34 — Advance and money in payment

When a customer pays more than the invoices take, the rest is the customer's money. It shows in two steps:

| Shown as | Means | Used on invoices |
|---|---|---|
| **In payment** | received, not confirmed by accounting yet (Odoo's *In Process*) | no — shown only |
| **Advance** | confirmed | yes, when the seller says so |

- Both show in **Quick Invoice** (customer list, the figures on top), the advance in **Quick Quotation**, on the
  Quick Inventory Delivery customer card (for those who see dues), on the quotation / order and the invoice (yellow
  strip) and on their PDFs.
- **Recognise**: an accounting administrator confirms money in payment with one click — **Recognise** next to it in
  Quick Invoice (*In payment — not confirmed yet*), or on the invoice's yellow strip. It then counts as advance (or pays
  the invoice it was for). Reconciling the bank statement does the same.
- **Using the advance**: after **Invoice** in Quick Invoice the screen asks *"This customer has an advance of …. Use it
  to pay INV/…?"* — **Yes, use it** takes it off the new invoice; **Not now** leaves it for later. On an invoice made
  from the order, **Use the Advance on this Invoice** on the yellow strip does the same. The invoice's chatter says
  who used how much.

**Paid invoices in Quick Invoice.** The open invoices show what was already **Paid** on each next to what is **Still
due**. Under them, **Paid invoices** lists the customer's last ten invoices paid in full — total, paid, paid on, paid by
(journal) and **Paid** or **In payment** (paid with money not confirmed yet) — each can be opened or printed.

## Part 35 — Charges asked at invoicing, and discount at payment

**Charges before the invoice.** In Quick Invoice, **Invoice** on an order that has no labour / transport / other
charge yet opens **Any charges for this order?**: type the amounts (and a note, optional), **Add and Invoice** — the
charges are added to the sales order first, then the invoice is made with them. **Invoice without charges** goes on
without. Orders that already carry charges (typed at delivery, Part 31) are invoiced straight away. Access: **Delivery
Charges**.

**Discount when the customer pays.** In **How is this payment shared?** each invoice has a **Discount** box next to
**Pay now**. Type the discount (and why, optional) and **Confirm Payment**:

- the sales order gets a **Discount** line with the minus amount (no tax), and its chatter says who gave how much;
- an invoice nobody paid yet is reopened, gets the same line and is posted again, so its total drops;
- an invoice already part paid keeps its total and gets a credit note for the discount, matched to it;
- both show on the quotation / order PDF and on the invoice PDF as the Discount line.

A discount can only be given up to what is still due on the invoice. A payment of 0 with only discounts is allowed.
Access: **Settings → Users → Metal Trade → Discount at Payment**.

## Part 36 — Customer-wise prices and the cost warning

Customers are not on price lists here: each one pays their own rate per product. The module remembers it.

**Where the price comes from.** When a sales order is confirmed, the price each customer paid per product (after the
line discount, without tax) is kept in **Sales → Customer Prices** (also **Metal Trade → Sales → Customer Prices**),
with the date, the order and the price before it. An invoice made without an order does the same. An older document
never replaces a newer price. On upgrade, the prices are filled from the sales already made.

**On a new quotation** a product the customer bought before starts at the **customer's last price** instead of the
product price; the salesperson can still change it. Switch it off in **Settings → Metal Trade → Customer Prices**.
The order lines show:

| Column | Shows |
|---|---|
| Customer's Last Price | price · date · order of the customer's previous purchase of the product |
| Unit Cost | cost per kg — only for users with **Cost Price on Sales** |
| Price Check | **Below cost** (red) and/or *Product price is now …, the customer last paid …* |

A red strip on top of the order counts the lines below cost. Typing a price below cost shows a warning, but does not
block it.

**Which cost.** When coils (lots) are chosen on the line, or reserved / delivered, their own cost counts: the coil's
own valuation when the product is valued per lot, else the landed cost per kg of the LC shipment it came with.
Otherwise the product's average cost.

**Quick Quotation.** After choosing the customer and the item, the rate is filled with the customer's last price. The
**Stock summary** shows *Customer's last price*, *Product price*, *Cost* (if allowed) and the warnings; a rate below
cost turns the rate box red, and the saved line says **⚠ Below cost**.

**Quick Invoice.** Each order waiting to be invoiced lists its prices with the customer's last price. **Invoice** on an
order with a price below cost asks **Invoice anyway?** first.

**Chatter.** Every change of a unit price on an order line is written on the order's chatter (old → new, the
customer's last price, below cost). Lines below cost are noted when the quotation is saved or the order confirmed.
Each customer price keeps its own chatter: every change of price, date, order and who did it.

Access: **Settings → Users → Metal Trade → Customer Prices** (the list, corrections) and **Cost Price on Sales**
(see the cost figure; administrators only by default).

## Part 37 — Daily Delivery Report

**Inventory → Reporting → Daily Delivery Report** (also **Metal Trade → Inventory & Operations**). Access: Inventory
user.

1. The dates stand on today; change them for another day or a period.
2. **Warehouses**: leave empty for all of them, or pick one (e.g. only the Store). **Stores** narrows to locations.
3. **Customer Returns** ticked: goods brought back show in red with minus kg.
4. **Print**: one part per warehouse with **Date, Invoice No., Product Item, Customer, Coils / Pieces, Total KG**, the
   warehouse total, and a grand total when there are several warehouses. Under the invoice number: the delivery and the
   sales order. A delivery not invoiced yet says *Not invoiced*.
5. **View on Screen**: the same rows grouped by warehouse, with pivot and graph; the Delivery Report list now shows the
   **Invoice No.** column and has a **Today** filter.

**Bill column.** The Daily Delivery Report tells for every delivery whether its bill exists: *Billed*, *Bill to create*,
*Partly billed* (with the kg still to bill), *No sales order*, *Nothing to bill* (the goods came back) or *Return*. Under each
warehouse total: **of which bill to create**, and the grand total repeats it.

## Part 38 — Bill To Create

**Inventory → Reporting → Bill To Create** (also **Metal Trade → Inventory & Operations**): the goods that left the store
and have no bill yet, per warehouse — date, delivery and order, product, customer, coils / pieces, delivered kg, **kg to
bill** and the **amount** at the order's price, with totals.

- **From** is empty: everything still open, however old. Fill it to see only one period.
- When an order is billed in parts, the oldest deliveries count as billed first; what is left to bill shows on the newest.
  A return lowers what is left to bill; a draft invoice counts as made.
- **Print** or **View on Screen**; when every delivery has its bill, Print says so.

## Part 39 — Mother purchase order, the supplier's PI, TT advance, several LCs and their shipments

The import as it really happens: one **mother purchase order** for the whole quantity, the supplier's **Proforma Invoice
(PI)**, a **TT advance** against the PI, then the goods come in parts under **one or several LCs** (LC-01, LC-02…), each LC
with its own **shipments**, and each shipment with its own receipt, coils, costs and landed cost.

| The real step | In Odoo |
|---|---|
| Mother PO | one **purchase order** with the whole quantity (e.g. 50,000 kg) |
| Supplier's PI | on the purchase order: **PI No.**, **PI Date**, **PI Amount** (empty amount = the order total) |
| TT advance against the PI | **Pay TT Advance** on the purchase order |
| LC-01, LC-02… | **Letters of Credit**, opened when the bank opens them |
| Shipment-01, -02… of an LC | a **shipping list** of the purchase order (T038A, T038B…) → choose its **Letter of Credit**; the shipment of the LC is made for you |
| Receipt, quantity, costs, landed cost per shipment | the shipping list's coils, its vendor bill, its import costs (Parts 25, 26, 18) |
| LC open until its shipments are done | the LC stays open; close it from the LC when the last shipment is costed |

### Step 39.1 The mother purchase order and the PI
Create the purchase order with the products and the whole kg, confirm it. In **PI No.** type the supplier's PI number,
then the **PI Date** and, when the PI differs from the order, the **PI Amount**.

### Step 39.2 The TT advance
Press **Pay TT Advance** on the purchase order. The payment is ready for the supplier, in the order's currency, marked
*TT*, for what the PI has not been paid yet: change the amount for a part, choose the bank journal, type the **Rate** of
the transfer, then **Confirm**. The order shows a **TT Advance** button with what was paid, and **TT Advance Not Used Yet**.
Several advances can be paid.

### Step 39.3 The LCs and their shipments
Open the LCs when the bank opens them (Part 3). Each time the supplier sends goods, **Create Shipping List** on the purchase
order (Part 25): it takes what is ready, a part of the order. When the goods reach the port, choose that shipment's
**Letter of Credit** on the list: LC-01 for the first lists, LC-02 for the later ones, as the bank decided. The list shows the
**PI No.** of its orders. The purchase order's **Letters of Credit** and **Shipments** buttons show where all its goods went.

### Step 39.4 The advance pays the bills by itself
When a shipping list's vendor bill is posted, the TT advance of its purchase order pays it first (oldest advance first), and
the bill's chatter says how much. An advance paid after the bill pays it at once. On the list the advance counts as
**Paid by TT** at its own rate, and only the part used on that bill: an advance larger than one shipment waits for the next
one. Then pay the rest by the LC (**Register LC Payment**) and any TT balance, as in Part 25; what was paid goes into the
cost of that shipment's coils by itself.

## Part 40 — Short codes of products with variants

A product with variants (Thickness 06, 07, 08…; Grade 201, 304; Surface 4F) has one **Short Code** on its main page, e.g.
`BM`. Each variant's code is built from it and its values, in the order of the attribute lines:

| Variant | Code |
|---|---|
| Thickness 06, Grade 201, Surface 4F | `BM06-201-4F` |
| Thickness 07, Grade 304, Surface 4F | `BM07-304-4F` |

**Set it up.** On the product → **General Information**: type the **Short Code**, or press **Auto Generate Short Codes**:
with no code yet it takes the initials of the name (*Both Mirror*: `BM`), then fills all the variants. New variants get their code
by themselves. Changing the Short Code renames the codes built from it. A code typed by hand on a variant stays; clear it to
have it built. Drag the attribute lines to change the order of the code. No two products can have the same code.

**Search by it, with or without the dashes,** in small or capital letters.

| Typed | Quotation form, Quick Quotation | Purchase order line |
|---|---|---|
| `bm06` | the wizard / variant picker opens, on thickness 06: choose the rest | lists the variants of 06 |
| `bm06201` or `bm06-201` | when more than one variant fits: the same, on 06 and 201; when only one fits, it is chosen | lists what fits |
| `bm062014f` or `bm06-201-4f` | that variant, no question asked | that variant |

**Purchase Code.** The code the purchase team and the supplier know a variant by, e.g. `6K with 2B`, `7K with 2B`. Type it on
each variant: the product's **Variants** button lists them, with a **Purchase Code** column to fill in (a product without
variants has it on its main page). On a purchase order line, type it in the product box: `6k`, `6k 2b` or the whole of it finds the
variant, and the line shows it in a **Purchase Code** column. It is found on quotations too.

## Appendix A — Test checklist

| Requirement | Test in | Pass when |
|---|---|---|
| Forms per product (QTY-02, QTY-07) | 2, 5.4 | forms saved; 2 Mother Coil · 8 Coil · 50 Piece |
| Form + number on quotation / PO / receipt / delivery / invoice (QTY-03, 04, 06) | 3.2, 7.1, 8.5, 10.1 | pre-fill works, counts as in the steps |
| On hand / free / incoming / outgoing per form (QTY-05, 08) | 3.2, 8.2, 14.2 | numbers of those steps |
| Cutting into coils and pieces of the same product (PRC-01…04) | 5 | 1,990 kg, 303.30/kg, lot keeps LC |
| LC lots, costs, profit (LC-03, 04, 06) | 3, 14.1 | lot = LC; figures of 14.1 |
| LC app on home screen (LC-07) | 1.1 | app visible |
| Stock and LC hints on quotation (SAL-01, LC-05) | 7.1 | texts of 7.1 |
| Previous due on screen and PDF (SAL-02, DUE-01, DUE-03) | 7.1, 7.3, 10.2, 13 | 25,000 / 204,900 / 104,900 |
| Order list columns and filters (SAL-04, SAL-05) | 10.3 | Partially Paid, phone search |
| Short delivery, match order, price kept (SAL-06) | 12 | 40 kg / 8 Piece at 340 |
| Ship directly / bring from other warehouse (DLV-03…05) | 8 | as in 8.2–8.4 |
| Return → exchange / credit (RET-01, 02) | 9, 11 | 82.5 kg / 1 Coil; credit note 27,225 |
| Kiosks (KSK-01, 02) | 13 | cards as described |
| Access per user, default on, settings (SEC-01) | 15 | user loses feature after unticking |
| Several companies / branches (SEC-02) | 15.3 | other company's stock and LC not visible; branch may use the head office LC |
| Short code and piece weight range | 16 | SS0001; 130 kg for 20 pieces refused |
| Shipments and packing list by label | 16.3, 17 | S1; 3 lots K-2201…K-2203, 2,995 kg |
| Import costs per shipment | 18 | 75,000 in the goods, 275.04/kg, deposit 75,000 |
| Order query and demand not served | 19 | quotation 2,995 kg; 1,005 kg recorded |
| Market demand, KPIs, LC planning | 20 | 1 demand of 5,000; short of 2,005 → Buy |
| Amendment, cash part, Incoterm, progress, expiry | 23 | AMD-1 applied; 20,000 cash due; CIF freight refused; to-do created |
| Shipping lists: part shipments, labels, LC at the port | 25 | T038A, T038B-T039A; lots T038A.01…; no validation without LC |
| Landed charges as vendor bills | 26 | C&F 30,000 + toll 2,000 + token 1,000 on one bill; all in the goods; report 33,000 |
| Variant selling price | 24 | 2.0 mm: price 130, extra 30; base 110 → extra 20 |
| Weighbridge, alerts, delivery report | 21 | net 3,010, difference 15; alert Low; WH 2,995 kg |

## Appendix B — Troubleshooting

| You see | Why | Do |
|---|---|---|
| Coil/Piece column empty, nothing to choose | The product has no forms | Add forms on the product (Part 2) |
| Number does not pre-fill kg | No nominal weight on that form, or kg typed first | Set the weight; type the number first |
| Wrong form on a line | Default is the first form | Pick Coil / Piece on the line, or reorder the forms |
| *Loose Weight* not 0 | Stock moved without a form (e.g. old opening stock) | Record the forms with *Count Adjustments* |
| Lot not filled on receipt | PO without LC, or product not tracked by lots | Set *Letter of Credit*; product → By Lots |
| Button or menu missing for a user | Feature switched off for that user | Part 15 |
| No **Get Stock from Other Warehouse** | Nothing is short, or not an open delivery | — |
| No **Adjust Returns** | Return not validated / not from this order | Validate the return |
| No **Match Order to Delivered** | A delivery or backorder is still open, or order locked | Finish or cancel it |
| SMS question when validating | Standard Odoo SMS option | Confirm or Disable SMS |
| Previous due not printed | Setting off, or no other open invoice | Part 15.2 |
| Stock Value / Input Cost hidden | Only Inventory managers see values | Inventory: Administrator |
| "cannot weigh … kg" on a quotation or delivery | Weight outside min × count … max × count of a piece form | Correct the weight or the number of pieces |
| "Label … is already used" | Every coil keeps its own label | Check the label on the coil |
| Put Costs in the Goods refused | Goods not received, or no confirmed cost that adds to the goods | Receive first; confirm the costs |
| "Cannot book …: set … first" | LC charges are booked in accounting but an account is missing | Settings → Metal Trade; account on the cost type |
| Alert never warns again | It warns once on the way down | It warns again after stock went back above the minimum |

## Appendix C — Words used

| Word | Meaning |
|---|---|
| Form | How an item exists physically: Mother Coil, Coil, Piece (more can be added as units) |
| Coil/Piece Qty | Number of items of that form |
| Weight / Quantity | kg — the unit of stock, price and invoice |
| Nominal weight | Typical kg of one item of a form, only used to pre-fill |
| Loose weight | kg not recorded in any form |
| Lot | Batch of stock; here named after the LC |
| LC | Letter of Credit, the import finance document |
| Processing order | Cutting a mother coil into coils and pieces |
| Wastage | Weight lost while cutting |
| Backorder | Delivery for the quantity sent later |
| Previous due | What the customer owes apart from the document you are looking at |
| Unused advance | Payments / credit notes not yet deducted from an invoice |

## Appendix D — What the demo data contains

Loaded with *Metal Trade → Configuration → Load Demo Data*. Delivery dates are set relative to the day you load it.

| What | Records | Where to see it |
|---|---|---|
| Warehouses | Main (WH), MH Store (MH), Field Godown (FLD) | *Inventory → Configuration → Warehouses* |
| Products and forms | Aluminium Sheet 1.2 mm (Mother Coil / Coil / Piece) · Mirror SS Sheet (Piece / Coil) · Matt SS Sheet (Piece) · Hair Line SS Sheet (Piece / Coil) · SS 304 Coil 0.8 mm (Mother Coil / Coil / Piece) | product → **Coils & Pieces**; *Inventory → Reporting → Stock* |
| LC-DEMO-001 | Received; one aluminium mother coil cut into coils and pieces of the same product | *Letters of Credit* → Profit & Stock |
| LC-DEMO-002 | Received; one SS mother coil cut into 6 coils and 20 pieces | same |
| LC-DEMO-003 | Shipped; receipt due today | *Inventory Kiosk → Receipts expected*; Stock report *Incoming* |
| LC-DEMO-004 | Draft | *Letters of Credit* (remove the *Running* filter) |
| Cutting | 2 done, 1 to do | *Processing Orders*; *Inventory Kiosk → Cutting to do* |
| Stock | Mirror and Matt in MH; Hair Line and aluminium coils in FLD | *Coil & Piece Stock* (pivot) |
| Dues | Rahman 25,000 (overdue), Karim 48,500, Asia 12,000 (overdue); Prime 15,000 unused advance | banners, *Customer Due* column, PDFs |

**Sales orders** (customers end with *(Demo)*):

| # | Customer | State | Try this |
|---|---|---|---|
| 1 | Rahman Steel House | Paid; aluminium **coils and pieces on one order**; a mirror return waits in the store | *Inventory Kiosk → Customer returns to receive* → validate → *Adjust Returns* |
| 2 | Karim Metal Works | Partially Paid | Filter *Partially Paid* |
| 3 | Nova Kitchen Equipment | Delivered 80 of 100 kg, no backorder | **Match Order to Delivered** |
| 4 | Asia Fabricators | 2 of 4 SS coils delivered, backorder late | *Has Backorder*; *Sales Kiosk → Late* |
| 5 | City Railing & Gates | From MH, due today, short | **Get Stock from Other Warehouse** |
| 6 | Prime Elevators | Delivery in 3 days; customer has an advance | *Coming deliveries*; banner |
| 7 | Rahman Steel House | Invoiced; 5 aluminium pieces returned, waiting | **Adjust Returns** |
| 8 | Karim Metal Works | Quotation: mirror as pieces and as a coil | forms, stock columns, due banner, print |
| 9 | Asia Fabricators | From MH, transfer from WH on its way | *Supply Transfers* → Validate |
| 10 | Nova Kitchen Equipment | One coil returned and exchanged, replacement today | return *Exchanged*; validate the replacement |
