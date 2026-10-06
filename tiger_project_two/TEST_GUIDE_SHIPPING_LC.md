# Test guide: Purchase orders → Shipping lists → LC at the port → Bills → Payments → Cost

Server: http://127.0.0.1:8182 · database `tiger2_walk` · login admin / admin.
EUR is already active (rate 0.8: 1 EUR = 1.25 USD). Company currency USD, invoices in EUR, so the rates are visible.
Every figure was produced by running exactly this scenario. Your order numbers will differ (here P00005, P00006).

## The real order of work
1. Purchase quotations/orders are made FIRST (several, no LC yet).
2. The supplier ships some goods: a shipping list is made from the order(s).
3. The goods reach the port: NOW the LC is created/chosen, coils are weighed, delivery validated.
4. Bills, LC payment, TT payment → cost of the coils. Then extra charges.

## Scenario
- Order **P00005**: 10,000 kg mother coil at EUR 300. Order **P00006**: 5,000 kg, same product, EUR 300.
- Shipment 1 carries **6,000 kg of P00005 + 5,000 kg of P00006** (one combined list). Shipment 2 carries the **last 4,000 kg of P00005**.
- The LC is opened when shipment 1 is at the port, and covers both orders.

## Step 1 · Two purchase orders (no LC)
Purchase app → Orders → New. Vendor Shanghai Metals Co., **Currency EUR**, product *SS Mother Coil (Part 25)*, Quantity **10000**,
Unit Price **300**, no tax → **Confirm Order**. Repeat: Quantity **5000**, price **300** → Confirm.
- **You see:** no LC field to fill, no coil counts. Two confirmed orders: P00005, P00006.

## Step 2 · Shipment 1 leaves the supplier: one list for both orders
Purchase → Orders (list view): tick **both** orders → **Actions → Create Shipping List**. In the window:
P00005 Sent Now **6000**, P00006 Sent Now **5000** → **Create Shipping List**.
- **You see:** list number **P00005AP00006A** (each order's own letter, side by side), state *On the Way*, tab *Goods Sent* with two rows.
- (From one order's form the button **Create Shipping List** does the same for that order alone.)

## Step 3 · Goods reach the port: create the LC, enter the coils, validate
1. Letters of Credit app → LC Operations → Letters of Credit → **New**: Number `LC-GUIDE-01`, Beneficiary Shanghai Metals Co.,
   Currency USD, Amount 3,000,000 → Save → **Mark as Opened**.
2. Open the shipping list (Letters of Credit → LC Operations → **Shipping Lists**) → tab **Coils & Crates** → Add a line, Goods =
   *P00005 · SS Mother Coil*, N.W **3010**, G.W **3040**; again N.W **2990**, G.W **3020**; then Goods = *P00006 · …*: N.W **2500**
   (G.W 2530) twice.
   - **You see:** Label No. by itself: `P00005A.01`, `P00005A.02`, `P00006A.01`, `P00006A.02`; Coil 1, Coil 2 per goods.
3. Choose **Letter of Credit = LC-GUIDE-01**, B/L `BL-1` → **Validate Delivery**.
   - **You see:** state *Received* (11,000 of 11,000 kg). Both orders now show LC-GUIDE-01. LC form → **Lots** button: 4 lots
     named after the labels. The rest of P00005 (4,000 kg) waits on a backorder.

## Step 4 · Shipment 2: the last 4,000 kg of P00005
Order P00005 → **Create Shipping List**: window shows Ordered 10,000, **Sent Before 6,000**, Sent Now **4000** → Create.
- **You see:** number **P00005B**. Coils: N.W **2000** (G.W 2020) twice; LC = LC-GUIDE-01 → Validate Delivery → *Received*.
- Try choosing another LC for it: refused (one purchase order stays under one LC).

## Step 5 · Vendor bills
On each list → tab **Invoice & Payments** → **Create Vendor Bill** → open it → **Post**.
- **You see:** bill of shipment 1 = **EUR 3,300,000** (11,000 kg × 300), bill of shipment 2 = **EUR 1,200,000**.

## Step 6 · LC payment (one amount for both bills)
Letters of Credit → LC-GUIDE-01 → **Register LC Payment**: Amount **2500000**.
- **You see:** Rate **1.25** (rate of the day), shares by what each bill still has to pay: 1,833,333.33 / 666,666.67.
- Change the shares to **1,800,000** and **700,000** (must add up to 2,500,000, else a message) → **Register LC Payment**.
- **You see:** each list → Invoice & Payments: Paid by LC 1,800,000 / 700,000; **TT Balance 1,500,000 / 500,000**.
  No cost in the goods yet. LC form has a button **LC Payments** (2).
- The LC may also come in parts, from different accounts, and later (even after the TT): repeat this step.

## Step 7 · TT payments (own rate)
Open bill of shipment 1 → **Pay**. **Paid By = TT**, **Rate** is asked (empty): Amount **1500000**, Rate **1.20** → Create Payment.
Bill of shipment 2: TT, Amount **500000**, Rate **1.10**.
- **You see (after the last payment, no button to press):**

| | Shipment 1 | Shipment 2 |
|---|---|---|
| Paid, company currency | 1,800,000×1.25 + 1,500,000×1.20 = **4,050,000** | 700,000×1.25 + 500,000×1.10 = **1,425,000** |
| Receipt had valued the goods at (EUR × 1.25) | 4,125,000 | 1,500,000 |
| Difference put into the goods | **−75,000** | **−75,000** |
| Cost per kg of its coils | **368.18** (all four lots) | **356.25** |
| Still due | 0 | 0 |

- Check in Inventory → Lots: `P00005A.01/.02` and `P00006A.01/.02` 368.18/kg; `P00005B.01/.02` 356.25/kg. Older stock is unchanged.

## Step 8 · Extra charges on shipment 1 (C&F agent, toll, token)
Shipping list 1 → button **Shipment** → tab *Costs of this Shipment* → three lines, Paid To = a new supplier "C&F Agent":
C&F Agent **30000**, Toll **2000**, Token of Appreciation **1000** (USD). Select the three lines → **Action → Create Vendor Bill** → open the bill → **Post**.
- **You see:** one bill of **33,000**; the three charges become *In the Goods*; the 11,000 kg of shipment 1 go from 368.18 to
  **371.18 /kg** (33,000 ÷ 11,000 = 3.00). Shipment 2 stays 356.25.

## Step 9 · Report
Letters of Credit → Reporting → **Landed Cost per Product** (list / pivot / graph; group by LC, product, charge type).
- **You see:** C&F 30,000 · Toll 2,000 · Token 1,000 on the 11,000 kg, plus two rows "Goods paid (LC + TT) against the receipt value": −75,000 and −75,000.

## Step 10 · Must be refused or wait
| Do this | Expect |
|---|---|
| Validate Delivery without an LC | "Choose the Letter of Credit…" |
| Second bill on the same list | message |
| LC payment shares ≠ amount, or more than a bill's balance | message |
| TT with empty rate | "Type the rate of this … payment" |
| Pay an ordinary vendor bill | no Paid By / Rate fields |
| Product without *Valuation by Lot/Serial* | cost does not land; the note on the list says what to tick; *Put Payments in the Goods Cost* retries |
| Same label twice | "a coil label can be used only once" |
| Weighed far below the kg sent | list stays *Partly Received*, cost waits |
| A purchase order shipped under two LCs | refused |

## PDFs
LC form → **Reconciliation** · KPI / Demand planning / Order query / Weighbridge prints · Purchase order, Sale quotation/order/invoice · Delivery slip.
(Picking / Reception / Return PDFs fail on this machine only: the barcode library is missing.)

## Known limits
- One purchase order stays under one LC.
- Cost lands only on the coils of the delivery (product needs *Valuation by Lot/Serial*).
- A list is *Received* at 98% of the kg sent.
- Inside one list, the same product from two orders at **different prices** is shared by quantity, not by price (use different products, or the same price, as here).
- One list holds one supplier and one currency.
