# How to Use — Metal Trade (`dotbd_metal_coil_trade`)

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

All are **on for every internal user** after installation. Untick one on a user: the button or menu disappears, and the
server also refuses it (*You are not allowed to use "Sales Kiosk"…*). Standard Sales / Inventory / Purchase rights still
apply as usual.

### Step 15.2 Settings
*Metal Trade → Configuration → Settings*:
- **New users get every feature** — untick to give features user by user; new users then get none.
- **Manage Users** · **Give every feature to all users** (one click, e.g. after you added staff with it unticked).
- **Previous due on quotations and invoices** (per company).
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
