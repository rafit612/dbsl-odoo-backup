# Garments — Detailed Presentation & Recording Script

This is a continuous from-scratch recording: fresh business database, manual company setup and masters, then one new order from entry through shipment and financial review. Do not run the optional sample-data wizard. The original Demonstration_Guide.md remains a feature reference; its seeded-order tour is not the route used here.

Use the PPTX on the recorded screen and this script or Recording_Companion.html on a second screen. Record chapters in order and continue with the same database and order. On one screen, print the script or record only the Odoo window. The audience PDF excludes private notes.

The full route budgets about 239 minutes before questions. Entry speed, installation, receipt checks and accounting configuration can add time. There is no shortened execution route that skips required setup or supply. The appendix is reference material, not a second preloaded scenario.

Create FS Buyer and FS T-Shirt yourself: Black S 25, Black M 25, White S 25, White M 25, at 500 per unit in company currency. Customer PO is FS-PO-001. Odoo assigns the SO, GP and other sequence numbers. Use those actual numbers throughout. All products begin with zero stock; yarn and trims enter through the purchase receipts created in the recording.

The FS prices, measurements and quantities are teaching inputs, not existing records or a claim that a new database execution has already been completed. Every main scene has narration, values/actions, and a verification checkpoint.

## Recording routes

- **full**: 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57.

## Chapter index

| Chapter | Main slides | Detailed minutes |
|---|---|---|
| 01 • THE BUSINESS | 1–4 | 7 |
| 02 • RECORDING PREPARATION | 5–6 | 5 |
| 03 • SETUP | 7–11 | 23 |
| 04 • MASTER DATA | 12–18 | 40 |
| 05 • THE BUYER ORDER | 19–22 | 16 |
| 06 • YARN | 23–27 | 19 |
| 07 • KNITTING & QUALITY | 28–29 | 11 |
| 08 • TIME & ACTION | 30–30 | 4 |
| 09 • DYEING | 31–33 | 13 |
| 10 • BOM & PROCUREMENT | 34–37 | 18 |
| 11 • CUTTING | 38–39 | 9 |
| 12 • OUTSIDE PROCESSING | 40–40 | 6 |
| 13 • PRODUCTION & QUALITY | 41–43 | 14 |
| 14 • PACKING & DELIVERY | 44–46 | 12 |
| 15 • INVOICE & PROFIT | 47–48 | 13 |
| 16 • MANAGEMENT REPORTS | 49–53 | 18 |
| 17 • COVERAGE & HANDOVER | 54–57 | 11 |

## Before recording

- [ ] Choose a fresh recording database with sample/demo business data disabled. Leave existing working databases intact.
- [ ] Have the addon deployed and available to install; enter company country, localisation, currency and timezone explicitly.
- [ ] Do not run Load Demo Data. Keep necessary installation defaults such as units, routes, stage locations, work centres and quality points.
- [ ] Show the initial empty business lists and zero stock for newly created products.
- [ ] Keep the manual-entry sheets available for the FS partners, products, rules and transaction quantities.
- [ ] Create the recording role users on screen; use separate browser profiles for planner and manager.
- [ ] Use actual assigned order/plan numbers. Do not search for document numbers from a seeded scenario.
- [ ] Create receipts, resupply transfers, manufacturing, cartons and invoices in sequence; do not jump to a record before it exists.
- [ ] Check microphone, readable zoom and notifications. Hide passwords and private presenter notes from the recording.
- [ ] Record in chapters; resume the same order. Before each next chapter, inspect the state reached in the previous one.

## Presenter-only source checks

### Blank means no business seed data

Do not run Load Demo Data or enable sample business data. Installation-created units, routes, locations, sequences, roles and quality configuration remain necessary.

### One continuous order

Create FS-PO-001 and keep its automatically assigned sales order, garment plan, project and transfers throughout. Never switch to a completed sample order.

### Manual entry versus measured results

The FS names, prices, measurements and clean baseline quantities are teaching inputs to type on screen. This revised scenario has been checked against local source and arithmetic, but was not executed end to end on a new database.

### Zero stock and purchasing

Start at zero for every new product. Buy and receive the 25 kg yarn bag, and buy/receive all aggregate MO trim requirements. Do not use an inventory adjustment to bypass missing supply.

### Subcontract rounding

Generated BOM and transfer precision can cause small quantity differences. Inspect live quantities before validation; supply any genuine shortfall with a documented additional purchase/knitting transaction. Do not force negative stock or fake receipts.

### Approval timing

Create role users during setup. Demonstrate the approval restriction only after our own yarn plan is submitted. Separate browser profiles keep roles independent.

### Grey-roll gate ordering

Create grey rolls after receipt and leave all Pending. Attempt the dyeing order only after the dyeing plan is approved; then approve qualifying grey rolls and retry. No registered rolls bypass this particular check.

### Allocation and returns

Allocation is created before knitting and actual output entered after receipt. Its stock evidence is the resupply transfer. Unissued yarn in WH/Stock is not a return from the knitter; create returns only for material actually remaining there.

### QC and rejection exercise

Our main production run has no cutting/embroidery rejects. The separate 0.10 kg yarn-scrap exercise uses only verified residual purchased stock. It does not reduce the 100 good finished pieces.

### Cartons and trims

Carton capacity is consistently 25 in both the rule and carton master. Thread rounding may occur per variant: purchase the sum of released MO demands, not a guessed three-cone total.

### Labour and financial completeness

Enter work-centre rates and operation duration explicitly, respecting their quantity basis. Enter supplier bills and customer invoice from our own flow. Review recorded stock consumption and labour coverage before describing final profit.

### Recording length and restarting

The complete blank-to-finished route includes manual entry and takes a workshop session. Record chapters in order and resume the same database. If repeating from blank, use another fresh recording database rather than deleting a working one.

## Slide-by-slide recording script

## Slide 01 — Garments Planning & Production — from blank

**Chapter:** 01 • THE BUSINESS  
**Time:** 1 minutes

**Open:** Title slide → fresh recording database

### Read aloud

Assalamu Alaikum. I am Rafiur Rahman Rafit. Today we will build the complete garment workflow from a blank business database. We will configure the module, enter our customer, suppliers and products, and create one hundred T-shirts as a new buyer order. Every purchase, receipt, production order, packing list and invoice will be created during this recording. We are not loading sample transactions.

### Do on screen

1. Introduce the from-scratch scope.
2. Explain that all example names and quantities will be entered manually on screen.
3. Keep the original empty-database state visible before entering business records.

**Verify:** The audience knows that no preloaded business scenario is being used.

**Transition:** Next, one new order through the whole factory.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 1; guide header

---

## Slide 02 — One new order through the whole factory

**Chapter:** 01 • THE BUSINESS  
**Time:** 2 minutes

**Open:** Process slide

### Read aloud

We will follow one order continuously. We begin with the records the factory must define, then create the buyer order. That order drives yarn buying, knitting and dyeing. We cut the fabric, send panels for embroidery, complete production, pack the cartons and deliver. At the end we inspect the invoice and costs generated by our own transactions. We will not jump between already completed orders.

### Do on screen

1. Trace the order of work on the diagram.
2. Explain that Time and Action and quality accompany the flow.
3. Explain that final BOM approval is required before production release.

**Verify:** One continuous order is the basis of the recording.

**Transition:** Next, why these controls matter.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Parts 1.1, 1.4; Part 4

---

## Slide 03 — Why these controls matter

**Chapter:** 01 • THE BUSINESS  
**Time:** 2 minutes

**Open:** Business introduction

### Read aloud

The factory must explain the material it buys and the garments it ships. Yarn weights, knitting yield, dyeing losses and cutting consumption affect the order cost. Panels sent outside must come back with a count and a decision on any rejects. We will create the records that make these checks possible, rather than showing reports populated in advance.

### Do on screen

1. Explain the business question behind bag weighing, yield and inspection.
2. Connect cutting reconciliation to material cost.
3. Introduce carton control and order profitability.

**Verify:** The audience understands why each record will be created.

**Transition:** Next, what installation supplies—and what we enter.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Parts 1.2–1.3

---

## Slide 04 — What installation supplies—and what we enter

**Chapter:** 01 • THE BUSINESS  
**Time:** 2 minutes

**Open:** Architecture slide; no completed plan to open yet

### Read aloud

This is one garment module connected to standard Odoo applications. Installation creates the technical structure, such as menus, sequences and garment locations. That is normal module setup. It does not mean we need to load an example factory. We will enter the business records ourselves, and the first sales order will create the linked plan and operational documents as we work.

### Do on screen

1. Explain the difference between installation defaults and preloaded business records.
2. Point to Sales, Purchase, Inventory, Manufacturing, Project, Quality and Accounting in the diagram.
3. Do not open a plan or purchase yet; none has been created.

**Verify:** The distinction between required configuration and optional sample data is clear.

**Transition:** Next, start with a blank business database.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 1.4; module manifest

---

## Slide 05 — Start with a blank business database

**Chapter:** 02 • RECORDING PREPARATION  
**Time:** 3 minutes

**Open:** New recording database → company setup → empty business lists

### Read aloud

This database is our starting point. There are no garment orders or opening quantities to rely on. Odoo may contain installation defaults such as currencies, units and warehouse configuration, and we will retain those. We will enter every customer, supplier and garment product used in this exercise. The stock we consume will come from the receipts we validate during the recording.

### Do on screen

1. Use a newly created database with sample/demo data disabled; do not delete an existing working database.
2. Select the intended company country, localisation, currency and timezone during initial setup.
3. Show empty garment plans, sales orders and purchases after the apps are installed; show zero stock for our products after creating them.
4. Test recording audio and readable zoom; keep private notes off the recorded screen.

**Verify:** No pre-existing business transaction or opening stock supports this exercise.

**Presenter note:** This is a document workflow. Creating or resetting an actual database is not performed by this presentation.

**Transition:** Next, the order we will enter ourselves.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Parts 2.7, 9.1–9.4

---

## Slide 06 — The order we will enter ourselves

**Chapter:** 02 • RECORDING PREPARATION  
**Time:** 2 minutes

**Open:** Scenario sheet only; create these records in the following scenes

### Read aloud

Our example is deliberately small so we can enter and check every line. We will create FS Buyer and a product named FS T-Shirt. The order contains twenty-five Black Small, twenty-five Black Medium, twenty-five White Small and twenty-five White Medium. At five hundred per piece, the untaxed order value is fifty thousand in the selected company currency. These are recording inputs, not records already in the system.

### Do on screen

1. Keep the manual-entry reference table open on the private screen.
2. Use buyer PO reference FS-PO-001.
3. Use the actual sequence numbers Odoo assigns; write down our sales order and garment plan references when created.
4. Explain that all prices are illustrative inputs in one company currency.

**Verify:** The presenter has one consistent dataset and no fixed Odoo document numbers.

**Transition:** Next, install the module and verify automatic setup.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 3.9; Part 4 introduction

---

## Slide 07 — Install the module and verify automatic setup

**Chapter:** 03 • SETUP  
**Time:** 5 minutes

**Open:** Apps → Update Apps List if needed → Garments Planning & Production → Activate

### Read aloud

We first install the garment module into the fresh database. Its declared dependencies provide the connected Odoo applications. After installation, we inspect the garment settings, stage locations, work centres and quality points. These are the structure required for the workflow. The garment plan list should still be empty because we have not entered any buyer order.

### Do on screen

1. Ensure the addon is deployed on the recording server and available in the Apps list.
2. Complete company/localisation setup, then activate Garments Planning & Production.
3. Open Settings → Garments and inspect installation-created configuration.
4. Open Garments → Planning → Garment Plans and show the empty list.

**Verify:** The module is installed and its business workflow has not yet been populated.

**Transition:** Next, save the settings for this recording.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Parts 2.1–2.2

---

## Slide 08 — Save the settings for this recording

**Chapter:** 03 • SETUP  
**Time:** 5 minutes

**Open:** Settings → Garments

### Read aloud

Now we choose the rules used throughout this recording. We use gross-up calculation with three percent knitting loss and eight percent dyeing loss. Cutting loss is zero for our first successful order. Yarn approval creates RFQs, but the buyer confirms them manually. We use one-step receipts with quality checks and block delivery above completed production. For this first run, lot tracking stays off; a later exercise can enable lots and enter them on every receipt.

### Do on screen

1. Select the installation-created Colour and Size attributes.
2. Set the loss formula to 3% knitting, 8% dyeing, 0% cutting, Gross Up; create FS Loss Formula if no suitable formula exists.
3. Set bag size 25 kg, roll size 20 kg, RFQs on approval on and automatic PO confirmation off.
4. Set one-step receipt QC, lot tracking off, delivery Block, export prefix EXPORT and the 13-activity T&A template; save.

**Verify:** The recorded settings are saved before products or plans are created.

**Transition:** Next, verify warehouse locations and subcontract routes.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 2.3

---

## Slide 09 — Verify warehouse locations and subcontract routes

**Chapter:** 03 • SETUP  
**Time:** 3 minutes

**Open:** Inventory → Configuration → Warehouses / Locations

### Read aloud

The warehouse needs locations and routes before we move material. Here we inspect the resupply route for subcontractors and the garment locations for cutting, sewing, packing, leftovers and rejected goods. Their presence is configuration, not existing stock. We will receive the first yarn through purchasing and move it through actual transfers. We will not insert an opening quantity to bypass the purchase step.

### Do on screen

1. Open the recording warehouse and confirm subcontractor resupply is enabled.
2. Inspect Stock, Cutting, Embroidery / Printing, Sewing, Finishing, Packing, Leftover Fabric, Waste and Rejected locations.
3. Confirm one-step receiving agrees with the garment settings.
4. Leave opening stock at zero.

**Verify:** The warehouse can support the planned flow without seeded inventory.

**Transition:** Next, create the users who will do the work.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Parts 2.4–2.5

---

## Slide 10 — Create the users who will do the work

**Chapter:** 03 • SETUP  
**Time:** 4 minutes

**Open:** Settings → Users → New

### Read aloud

We now create the people responsible for the workflow. FS Planner receives the planner role, while FS Manager receives Planning Manager and the appropriate costing access for this recording. We will demonstrate approval when our yarn plan reaches the submitted state. There is no plan to approve yet. Separate browser profiles keep the two users’ sessions independent.

### Do on screen

1. Create local recording users FS Planner and FS Manager with the required internal-user permissions.
2. Assign Garment Planner to FS Planner and Planning Manager plus Garment Costing to FS Manager.
3. Use administrator access for setup; keep user passwords outside the recording.
4. Open separate browser profiles for the two roles. Explain Delivery Override as a separate right without using it for the main shipment.

**Verify:** The users exist before any approval is attempted.

**Transition:** Next, enter the buyer and five suppliers.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 2.6; garment stage security mixin

---

## Slide 11 — Enter the buyer and five suppliers

**Chapter:** 03 • SETUP  
**Time:** 6 minutes

**Open:** Contacts → New, repeated for each company

### Read aloud

We need partners before creating prices or transactions. I will enter our buyer and five suppliers: yarn, knitting, dyeing, embroidery and trims. We assign the relevant garment vendor role where that field is available, and complete the business address and normal purchasing or accounting information. These partners did not come from a loader; we are creating them now.

### Do on screen

1. Create company contact FS Buyer with its address and selected destination country.
2. Create FS Yarn Supplier, FS Knitter, FS Dye Mill, FS Embroidery and FS Trims Supplier.
3. Set the corresponding Garment Vendor Role for each supplier where supported.
4. Save each contact and verify its name before using it on a product or order.

**Verify:** All partners needed by the order now exist.

**Transition:** Next, create attributes and the four core products.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 2.7

---

## Slide 12 — Create attributes and the four core products

**Chapter:** 04 • MASTER DATA  
**Time:** 10 minutes

**Open:** Inventory → Configuration → Attributes; Inventory → Products → New

### Read aloud

We now build the product chain. Reuse the Colour and Size attributes created by installation and add our values. Yarn and both fabrics use kilograms. The T-shirt uses units and has both attributes, which create four variants. The dyed fabric uses Colour only, so its stock is kept in Black and White. Setting the garment item type applies the module’s stockable-product and garment-routing behaviour; we inspect the result before proceeding.

### Do on screen

1. On Colour create Black and White if absent; on Size create S and M if absent. Do not create duplicate attributes.
2. Create FS Cotton 30/1: Yarn, kg, count 30/1, content 100% cotton, bag capacity 25; vendor FS Yarn Supplier at 310/kg.
3. Create FS Grey Jersey: Grey Fabric, kg, vendor FS Knitter at 45/kg. Create FS Dyed Jersey: Dyed Fabric, kg, source FS Grey Jersey, Colour Black/White, vendor FS Dye Mill at 125/kg.
4. Create FS T-Shirt: Garment, Units, sale price 500, Colour Black/White and Size S/M. Verify four variants, Order Grid Entry, MTO and Manufacture routes; leave all stock at zero.

**Verify:** Core products exist with correct units, vendors, variants and zero stock.

**Transition:** Next, enter the grey fabric’s yarn composition.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Parts 3.1–3.2

---

## Slide 13 — Enter the grey fabric’s yarn composition

**Chapter:** 04 • MASTER DATA  
**Time:** 3 minutes

**Open:** FS Grey Jersey → Garment tab → Yarn Composition

### Read aloud

Our first fabric uses a single yarn: one hundred percent FS Cotton 30/1. This keeps the first order easy to verify while still demonstrating the composition mechanism. The shares must total one hundred percent. A blend can later use several yarns, but those yarn products and their percentages would need to be entered before planning.

### Do on screen

1. Open FS Grey Jersey and its Garment tab.
2. Add FS Cotton 30/1 to Yarn Composition with share 100.
3. Save and reopen to verify the total.
4. Explain multi-yarn composition without adding a second fabric to this first order.

**Verify:** The grey fabric has a saved 100% yarn composition.

**Transition:** Next, enter fabric consumption for both sizes.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 3.3

---

## Slide 14 — Enter fabric consumption for both sizes

**Chapter:** 04 • MASTER DATA  
**Time:** 3 minutes

**Open:** FS T-Shirt → Garment → Size-wise Fabric Consumption

### Read aloud

We enter size-specific consumption before the order. Small uses zero-point-one-eight kilograms and Medium uses zero-point-two-two kilograms. Our order will contain fifty pieces of each size, giving twenty kilograms of dyed fabric. Each colour contains twenty-five of each size, so Black and White each need ten kilograms. These are simple checks we can repeat when the plan is generated.

### Do on screen

1. Add FS Dyed Jersey, Main Fabric, Size S, 0.18 kg per piece.
2. Add FS Dyed Jersey, Main Fabric, Size M, 0.22 kg per piece.
3. Save both lines.
4. Explain Secondary Fabric as an available extension; do not add unpurchased material to this order.

**Verify:** Both ordered sizes have a complete fabric consumption rule.

**Transition:** Next, create trims and their calculation rules.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 3.4

---

## Slide 15 — Create trims and their calculation rules

**Chapter:** 04 • MASTER DATA  
**Time:** 8 minutes

**Open:** Inventory → Products → New; FS T-Shirt → Accessory & Packing Rules

### Read aloud

Small components must be created as products before their rules can calculate demand. We create a main label, polybag, carton and thread cone, all supplied by FS Trims Supplier. The label and polybag are one per garment. Cartons hold twenty-five pieces. Thread is consumed in metres but purchased in whole five-thousand-metre cones, so we round up. We will purchase the actual aggregate requirements shown on the released manufacturing orders, including any per-variant rounding.

### Do on screen

1. Create FS Main Label as Accessory, Units, vendor price 2; FS Polybag as Packing Material, Units, price 1.
2. Create FS Carton as Packing Material, Units, price 40; FS Thread Cone as Accessory, Units, price 80. Use FS Trims Supplier on all four.
3. On FS T-Shirt add label and polybag rules: Per Piece, factor 1, no rounding.
4. Add carton rule: Per Piece, factor 1, pack size 25, Round Up. Add thread rule: Consumption, factor 150, pack size 5000, Round Up. Use zero wastage and one-day lead time; save.

**Verify:** All rule components exist as purchasable, stockable products.

**Transition:** Next, create quality, packaging and style masters.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 3.5

---

## Slide 16 — Create quality, packaging and style masters

**Chapter:** 04 • MASTER DATA  
**Time:** 10 minutes

**Open:** Garments → Configuration → the relevant master → New

### Read aloud

We now enter the standards used later. The grey and dyed jersey use a consistent quality target of one hundred and eighty GSM and sixty inches width, with the stated tolerances. Black and White each receive an approved lab dip. The carton type uses the same twenty-five-piece capacity as the packing rule. We also create a style, a season, a brand, a defect and an embroidery process type, so the later forms do not depend on pre-existing example masters.

### Do on screen

1. Create FS Jersey fabric type; FS Jersey 180 quality: GSM 180, tolerance 5, width 60 inches, tolerance 1. Assign fabric type and quality to both fabric products.
2. Create FS Style TS-001, FS Season and FS Brand; assign the style to FS T-Shirt and use season/brand on its plan later.
3. Create FS Black Dip and FS White Dip with matching colours and FS Dye Mill; approve each. Create FS Oil Stain defect and FS Flat Embroidery process type.
4. Create FS Yarn Bag 25 kg for FS Cotton 30/1. Create FS Carton 25: dimensions 60/40/30 cm, capacity 25, empty weight 0.8 kg; verify 0.072 CBM.

**Verify:** All masters used by later screens have been entered during the recording.

**Transition:** Next, confirm the loss formula and rule selection.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 3.6

---

## Slide 17 — Confirm the loss formula and rule selection

**Chapter:** 04 • MASTER DATA  
**Time:** 3 minutes

**Open:** Garments → Configuration → Loss Formulas / Wastage Rules

### Read aloud

Before planning, we confirm the loss formula saved in settings. We use three percent knitting and eight percent dyeing with the gross-up method. For the first order, we do not introduce a vendor-specific exception. I will show the Wastage Rules form so you can see where supplier-specific agreements belong, then return without saving an extra rule that would change our expected calculations.

### Do on screen

1. Open FS Loss Formula or the exact formula selected in settings.
2. Verify 3, 8 and 0 percent and the Gross Up method.
3. Inspect existing applicable rules and ensure none unexpectedly overrides this scenario.
4. Show the fields on a new Wastage Rule, then discard the unsaved example.

**Verify:** The first order uses the percentages stated in the scenario.

**Transition:** Next, calculate what the first order will need.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 3.7

---

## Slide 18 — Calculate what the first order will need

**Chapter:** 04 • MASTER DATA  
**Time:** 3 minutes

**Open:** Calculation slide before creating the sales order

### Read aloud

We can predict the main requirements from the data we entered. Twenty kilograms of dyed fabric requires approximately twenty-one-point-seven-three-nine kilograms of grey fabric at eight percent dyeing loss. With three percent knitting loss, that needs approximately twenty-two-point-four-one-one kilograms of yarn. We will buy one whole twenty-five-kilogram bag, because opening stock is zero. The difference remains material we own and must account for, rather than an invisible opening balance.

### Do on screen

1. Read the three equations with their units.
2. Explain gross-up as division by the remaining yield.
3. Explain that the purchase is rounded deliberately to one 25 kg bag after reviewing the generated RFQ.
4. At execution, use the actual generated BOM and transfer precision; resolve any rounding shortage through a documented supply transaction.

**Verify:** The audience can connect master data to planned demand.

**Transition:** Next, create and save the first buyer quotation.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Parts 3.7–3.9

---

## Slide 19 — Create and save the first buyer quotation

**Chapter:** 05 • THE BUYER ORDER  
**Time:** 5 minutes

**Open:** Sales → Orders → Quotations → New

### Read aloud

Now we create the first order. I select the customer and T-shirt we entered, open the colour-and-size grid and type twenty-five into each of the four combinations. We verify the four order lines, the total quantity and the untaxed amount. We will add the commercial references before confirming, so all later documents originate from this complete order.

### Do on screen

1. Click New quotation and select FS Buyer.
2. Add FS T-Shirt using Order Grid Entry.
3. Enter Black S 25, Black M 25, White S 25 and White M 25; accept the grid.
4. Verify price 500 per unit, total 100 pieces and untaxed 50,000; save but do not confirm until the next scene.

**Verify:** The first quotation exists with four correct variant lines.

**Transition:** Next, enter references and confirm our order.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 1

---

## Slide 20 — Enter references and confirm our order

**Chapter:** 05 • THE BUYER ORDER  
**Time:** 4 minutes

**Open:** Our quotation → Export / Other Info → Confirm

### Read aloud

We enter the buyer’s reference and planned delivery date. For this export example we add an export reference, destination and contract reference. The order project field is left for the module to create. When we confirm, Odoo assigns its own order number and creates the linked garment plan and manufacturing records. We write down those actual references and use this same order for the rest of the recording.

### Do on screen

1. Enter Customer Reference FS-PO-001 and delivery date 60 days ahead.
2. On Export, select the buyer destination, reference FS-EXP-001, cost centre FS-EXPORT, shipment FS-SHIP-001 and contract FS-LC-001.
3. Leave Project empty for automatic creation; confirm the quotation.
4. Record the assigned sales order, garment plan and project references; open their smart buttons.

**Verify:** Our new order has its own plan, project and four draft garment manufacturing orders.

**Transition:** Next, inspect the plan our order just created.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 1; Part 2.3

---

## Slide 21 — Inspect the plan our order just created

**Chapter:** 05 • THE BUYER ORDER  
**Time:** 3 minutes

**Open:** Our sales order → Garment Plan

### Read aloud

This is the garment plan created from the order we just confirmed. It is not a completed example. We add the style metadata and responsible manager, then inspect the four order lines. Cut, produced, packed and delivered quantities are still zero. As we perform each operation, we will return to this same screen and watch the quantities and statuses change.

### Do on screen

1. Open the new Garment Plan and assign the style/season/brand and FS Manager where applicable.
2. Verify four lines of 25 pieces and 100 total.
3. Show zero execution quantities and the initial stage status.
4. Open the linked Project and draft garment MOs, then return.

**Verify:** The new plan agrees with the order and has no completed execution quantities.

**Transition:** Next, generate stage plans for this order.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 2

---

## Slide 22 — Generate stage plans for this order

**Chapter:** 05 • THE BUYER ORDER  
**Time:** 4 minutes

**Open:** Our garment plan → Generate Stage Plans

### Read aloud

The master data is now complete, so we generate the stage plans. We inspect the created records instead of relying on a success message alone. Black and White each need ten kilograms of dyed fabric. The fabric plan should show approximately twenty-one-point-seven-four kilograms grey and twenty-two-point-four-one kilograms yarn under our selected formula. We verify the precise live values and keep every stage linked to this order.

### Do on screen

1. Click Generate Stage Plans once.
2. Open Yarn & Grey Fabric and inspect grey requirement and yarn lines.
3. Open Dyeing and check Black 10 kg and White 10 kg requirements with their grey inputs.
4. Open Cutting and Final BOM; verify four variant lines and draft BOM state.

**Verify:** All required stage plans are newly generated from the entered masters.

**Transition:** Next, set the knitting supplier and check zero stock.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 2; HOW_TO_USE stage-plan generation

---

## Slide 23 — Set the knitting supplier and check zero stock

**Chapter:** 06 • YARN  
**Time:** 4 minutes

**Open:** Our plan → Yarn & Grey Fabric → its new fabric plan

### Read aloud

We complete supplier and date information before approval. The fabric is subcontracted to FS Knitter, and our yarn comes from FS Yarn Supplier. We run Check Stock now. Because we began without opening stock, the full calculated procurement requirement must be purchased. The bag count and kilogram requirement are related but distinct: we will review and round the purchase to one whole bag.

### Do on screen

1. Set procurement date today, yarn deadline +7 days, fabric production +14 and required completion +21.
2. Tick Subcontract Knitting and select FS Knitter before approval.
3. Verify the yarn vendor and FS Yarn Bag 25 kg packaging where available.
4. Click Check Stock; confirm Free Stock 0 and read the generated procurement quantity.

**Verify:** Yarn demand is not reduced by hidden opening stock.

**Transition:** Next, submit, approve and create the first yarn purchase.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 3; Part 3.9

---

## Slide 24 — Submit, approve and create the first yarn purchase

**Chapter:** 06 • YARN  
**Time:** 5 minutes

**Open:** Our fabric plan → Submit → Approve → Purchases

### Read aloud

The planner submits this actual plan. We show that planner permissions do not provide the manager’s approval right, then approve in the manager session. With our settings, that approval generates the yarn RFQ. We inspect its calculated quantity, then deliberately change the purchase to one twenty-five-kilogram bag at three hundred and ten per kilogram. The purchase amount is seven thousand seven hundred and fifty before tax.

### Do on screen

1. As FS Planner, submit this yarn plan; show that Approve is hidden or refused for that role.
2. As FS Manager, open the same submitted plan and approve it.
3. Open the generated FS Yarn Supplier RFQ. Review the calculated quantity, then set purchase quantity 25 kg and price 310; note whole-bag rounding.
4. Verify order/project links and confirm the purchase order.

**Verify:** The first confirmed purchase supplies all yarn from a real incoming receipt.

**Transition:** Next, receive the 25 kg yarn bag.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 3; Part 2.3

---

## Slide 25 — Receive the 25 kg yarn bag

**Chapter:** 06 • YARN  
**Time:** 3 minutes

**Open:** Our yarn purchase → Receipt

### Read aloud

The purchase is not stock until we receive it. We record twenty-five kilograms, complete the yarn receipt quality instruction and then validate the receipt itself. Those are separate actions. Afterwards we inspect the product quantity and return to the fabric plan to see the received state. This is the first source of yarn in our database.

### Do on screen

1. Open the receipt created by our yarn PO and record actual quantity 25 kg.
2. Complete each Quality Check using the buttons shown by its type; instruction checks use Validate.
3. Validate the receipt and confirm Done.
4. Inspect FS Cotton 30/1 on hand and the fabric plan’s receipt status.

**Verify:** Twenty-five kilograms are in stock because of the completed purchase receipt.

**Transition:** Next, create the bag register for our receipt.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Parts 2.3–2.5; Stage 3; HOW_TO_USE yarn receipt

---

## Slide 26 — Create the bag register for our receipt

**Chapter:** 06 • YARN  
**Time:** 3 minutes

**Open:** Our fabric plan → Bag Register; or Yarn → Yarn Bag Register → New

### Read aloud

Now we create the bag-level evidence for the receipt we just validated. Our first bag has a standard and actual weight of twenty-five kilograms, so its difference is zero. That is a valid result; we do not need an artificial shortage to demonstrate the control. If a real bag were short, its measured weight would produce the difference and support the supplier claim.

### Do on screen

1. Generate the bag row from our fabric plan, or create it manually if needed.
2. Use bag number FS-BAG-001, yarn FS Cotton 30/1, supplier FS Yarn Supplier and our completed receipt.
3. Set standard and actual weight to 25 kg; remove any unsaved duplicate rows rather than counting a bag twice.
4. Save and print the bag register; verify zero difference.

**Verify:** One physical bag is represented once and totals 25 kg.

**Transition:** Next, create yarn allocation before issuing it.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 3b

---

## Slide 27 — Create yarn allocation before issuing it

**Chapter:** 06 • YARN  
**Time:** 4 minutes

**Open:** Our fabric plan → Allocate Yarn

### Read aloud

We create an allocation for the yarn that will go to FS Knitter. It records input and expected output, while the standard resupply transfer records the stock movement. We will reconcile this allocation after the knitting receipt exists. The unissued remainder of our purchased bag stays in our own stock; it is not a yarn return from the knitter.

### Do on screen

1. Click Allocate Yarn and add the plan yarn if the lines are empty.
2. Set FS Knitter and the planned allocation quantity from the generated knitting requirement.
3. Inspect the expected output and allowance. Record the intended issue, but do not create a duplicate stock transfer.
4. After the next scene, update actual issue/output from the validated documents. Create a Yarn Return only if a confirmed positive quantity really remains at the knitter.

**Verify:** Allocation is created; received output is intentionally still unrecorded.

**Presenter note:** A yarn-return quantity of zero needs no return document. Explain the return form without fabricating a movement.

**Transition:** Next, knit our yarn into grey fabric.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 3b; yarn views

---

## Slide 28 — Knit our yarn into grey fabric

**Chapter:** 07 • KNITTING & QUALITY  
**Time:** 7 minutes

**Open:** Our fabric plan → Generate Fabric BOM / Start Knitting → Purchases

### Read aloud

We generate the knitting BOM and create the subcontract purchase for FS Knitter. We then process the actual yarn resupply and receive grey fabric. The purchase uses the knitter’s forty-five-per-kilogram service price entered on the grey product. Quantity precision can differ between the plan and the generated BOM, so we use the live transfer requirements and check availability before validation. We do not manufacture a stock balance to make the screen pass.

### Do on screen

1. Generate Fabric BOM, inspect the yarn component and quantity basis, then Start Knitting.
2. Open the created PO for FS Knitter, verify grey quantity and 45/kg price, and confirm.
3. Open Resupply; record and validate the yarn actually required by this PO, using stock from the 25 kg receipt.
4. Receive the full intended grey output, complete receipt QC and validate. Inspect subcontract component consumption; if rounding demands slightly more yarn, supply it from our purchased remainder with a linked transfer. Update allocation actuals and complete the fabric plan as its state allows.

**Verify:** Grey stock and allocation output come from this subcontract receipt.

**Presenter note:** If the next dyeing BOM requires a small rounding top-up of grey, arrange additional knitting and its yarn supply before dyeing; do not force negative stock.

**Transition:** Next, create grey-roll inspection records.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 4

---

## Slide 29 — Create grey-roll inspection records

**Chapter:** 07 • KNITTING & QUALITY  
**Time:** 4 minutes

**Open:** Our fabric plan → Roll Register

### Read aloud

The grey fabric has arrived, so we can register and inspect its rolls. We enter the measured GSM and width against the quality master created earlier. For this recording we leave the results pending briefly, so that we can show the dyeing approval gate before releasing the material. We have not approved any grey roll yet.

### Do on screen

1. Generate or create the roll rows from this fabric plan’s actual receipt.
2. Reconcile roll net weights to the actual grey received; use actual generated row sizes, including a partial roll if applicable.
3. Set FS Jersey 180 quality, measured GSM 180 and width 60 on each row.
4. Save results as Pending; do not mark any row Approved until scene 32.

**Verify:** Grey rolls exist and none has a passing result yet.

**Transition:** Next, inspect the calendar created by our order.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 4; Part 3.6

---

## Slide 30 — Inspect the calendar created by our order

**Chapter:** 08 • TIME & ACTION  
**Time:** 4 minutes

**Open:** Our plan → Tasks / Time & Action

### Read aloud

The order confirmation created its Time and Action activities from the template. We now review those tasks and assign responsible users. Yarn procurement and knitting have happened in our recording, so we can enter their actual dates and quantities. Later operations remain open. Recording a workflow quickly does not mean the factory physically completed weeks of production in minutes; dates here illustrate the process.

### Do on screen

1. Filter Time & Action to our order project.
2. Assign owners and review planned start/end, working-day calendar and Waits for.
3. Enter the yarn and knitting actuals from the documents just completed; leave future-stage actuals empty.
4. Switch to Gantt and explain dependencies; use Reschedule T&A only if our chosen dates need correction.

**Verify:** The calendar belongs to our order and reflects only the work recorded so far.

**Transition:** Next, complete our colour-wise dyeing plan.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Parts 3.8; 4 Stage 5

---

## Slide 31 — Complete our colour-wise dyeing plan

**Chapter:** 09 • DYEING  
**Time:** 3 minutes

**Open:** Our plan → Dyeing → its new dyeing plan

### Read aloud

Now we complete the dyeing plan for the same order. Black needs ten kilograms and White needs ten kilograms. We choose FS Dye Mill and the matching approved lab dip on each line. The grey input is calculated using our eight percent gross-up formula. Grey rolls are still pending, which lets us demonstrate the inspection gate next.

### Do on screen

1. Set FS Dye Mill and deadline 30 days ahead.
2. Select FS Black Dip on Black and FS White Dip on White.
3. Verify required dyed and grey quantities and the applied loss rate.
4. Save and approve the dyeing plan as FS Manager; keep the grey rolls pending.

**Verify:** The dyeing plan is approved, but no dyeing PO has been created.

**Transition:** Next, show the gate, then approve our grey rolls.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 6

---

## Slide 32 — Show the gate, then approve our grey rolls

**Chapter:** 09 • DYEING  
**Time:** 4 minutes

**Open:** Our approved dyeing plan → Create Dye-Mill Order

### Read aloud

This order has registered grey rolls but none is approved. We attempt to create the dye-mill order and read the inspection message. We then return to our roll register, verify the measured values, approve the rolls and retry on the same plan. This demonstrates a real state transition in the order we are building, without loading another example.

### Do on screen

1. With all registered grey rolls Pending, click Create Dye-Mill Order and read the refusal.
2. Return to our grey rolls and confirm all measurements are within the quality tolerance.
3. Set each qualifying roll to Approved and save.
4. Retry Create Dye-Mill Order on the same dyeing plan; open the newly created PO.

**Verify:** The blocked attempt becomes a valid order after our inspection decisions.

**Presenter note:** The implementation checks that registered rolls have at least one pass. With no registered rolls this particular gate is bypassed; do not claim it certifies every kilogram.

**Transition:** Next, send grey and receive both dyed colours.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 6; garment_dyeing_plan.py _garment_check_grey_approved

---

## Slide 33 — Send grey and receive both dyed colours

**Chapter:** 09 • DYEING  
**Time:** 6 minutes

**Open:** Our dye-mill PO → Resupply / Receipt; dyeing plan → Roll Register

### Read aloud

We confirm the dyeing purchase, inspect the generated grey requirement and validate the resupply from our received fabric. Then we receive ten kilograms of Black and ten kilograms of White. The receipt quality checks and dyed-roll measurements record acceptance. After receipt we return to the plan and compare sent, received, rejected and wastage quantities. Every figure now comes from this order’s transactions.

### Do on screen

1. Confirm the FS Dye Mill PO and verify two 10 kg output lines at 125/kg.
2. Compare resupply requirements with actual available grey; complete any documented rounding top-up before validating resupply.
3. Receive 10 kg Black and 10 kg White, complete receipt QC, then validate.
4. Register dyed rolls, reconcile weights to these receipts, enter GSM 180, width 60 and the correct shade/lab dip; approve passing rolls. Complete the dyeing plan when its tracking permits.

**Verify:** Twenty kilograms of accepted dyed fabric are available from our own flow.

**Transition:** Next, generate the final bom from our rules.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 6; Part 5 Wastage Analysis

---

## Slide 34 — Generate the final BOM from our rules

**Chapter:** 10 • BOM & PROCUREMENT  
**Time:** 4 minutes

**Open:** Our plan → Final BOM → Generate BOM

### Read aloud

We generate the final garment BOM from the consumption and accessory rules already entered. We inspect the basis of each component quantity and confirm the correct colour and size application. Order-level items and whole-pack rounding need particular attention. This is the recipe our own manufacturing orders will use when we release them.

### Do on screen

1. Open our draft Final BOM and Generate BOM.
2. Verify dyed fabric per colour/size and label/polybag rules.
3. Inspect carton and thread calculations and their quantity bases.
4. Open BoM Overview and confirm the garment and fabric chain belongs to our products.

**Verify:** Our BOM contains only products and rules created in this recording.

**Transition:** Next, enter labour inputs and compute the cost.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 7; Part 3.5

---

## Slide 35 — Enter labour inputs and compute the cost

**Chapter:** 10 • BOM & PROCUREMENT  
**Time:** 5 minutes

**Open:** Manufacturing → Configuration → Work Centers; our BOM → Operations / Compute Cost

### Read aloud

A fresh installation may have zero labour rates or operation times. We therefore enter those inputs explicitly rather than relying on populated examples. For this exercise we use sixty per hour for each work centre and one minute per piece for each operation. We inspect how the operation’s duration basis is represented before saving. Other cost is forty-eight per dozen. Then we compute and explain the live cost; we do not promise a predetermined margin.

### Do on screen

1. Open Cutting, Sewing, Quality and Packing work centres; enter exercise cost 60 per hour in the company currency.
2. On generated BOM operations, enter a duration representing one minute per piece for each operation; convert to the displayed BOM/cycle quantity basis and check its estimate.
3. Set Other Cost per Dozen 48 on our Final BOM.
4. Compute Cost, inspect material/subcontract/labour/other components and print the result.

**Verify:** Nonzero labour inputs were explicitly entered, and the cost basis is explained.

**Presenter note:** These rates and durations are teaching values, not the factory’s measured standards.

**Transition:** Next, release our four production orders.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stages 7, 10

---

## Slide 36 — Release our four production orders

**Chapter:** 10 • BOM & PROCUREMENT  
**Time:** 4 minutes

**Open:** Our Final BOM → Submit → Approve → Release Production

### Read aloud

We submit and approve the completed recipe, then release production. The four garment manufacturing orders become executable. Dyed fabric is available because we received it, but trims are still missing because we have not bought them yet. That is the correct result from a blank database. We inspect component demand across all four MOs and use it as the purchase checklist in the next scene.

### Do on screen

1. Submit our Final BOM, approve as FS Manager, then Release Production.
2. Open its garment Production Orders and verify four variants of 25 pieces.
3. Inspect each MO’s components and shortages.
4. Sum required FS Main Label, FS Polybag, FS Carton and FS Thread Cone quantities across the four MOs; write these totals into the next RFQ.

**Verify:** Released MOs show genuine component availability and remaining procurement needs.

**Transition:** Next, buy and receive the missing trims.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 7; final BOM views

---

## Slide 37 — Buy and receive the missing trims

**Chapter:** 10 • BOM & PROCUREMENT  
**Time:** 5 minutes

**Open:** Purchase → Requests for Quotation → New

### Read aloud

We create a new trims purchase for this order and select its project. The quantities come from the four manufacturing orders, including their whole-pack rounding. Labels and polybags should each total one hundred, and our carton arrangement should require four. Thread may be rounded per variant, so we use the actual aggregate requirement rather than forcing the three-cone order-level arithmetic. We confirm and receive these items before starting production.

### Do on screen

1. Create a new RFQ to FS Trims Supplier and select our order’s project in Other Information.
2. Add FS Main Label, FS Polybag, FS Carton and FS Thread Cone at the aggregate quantities recorded in scene 36.
3. Verify vendor prices 2, 1, 40 and 80 respectively; confirm the PO.
4. Validate its receipt with actual quantities and return to the garment MOs to check component availability.

**Verify:** Every trim used by production now has a purchase and receipt from zero stock.

**Transition:** Next, enter the marker and cut our 100 pieces.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 8

---

## Slide 38 — Enter the marker and cut our 100 pieces

**Chapter:** 11 • CUTTING  
**Time:** 5 minutes

**Open:** Our plan → Cutting → Markers / Colour x Size

### Read aloud

We now record the cutting plan. Each colour uses a marker ratio of one Small and one Medium across twenty-five layers, giving fifty pieces per colour. We enter the actual lay dimensions used in our exercise and ten kilograms per colour. On the colour-and-size lines, each actual cut quantity is twenty-five with no rejects. A zero-rejection first run keeps the primary order complete while still showing where real rejects would be entered.

### Do on screen

1. Approve our cutting plan.
2. Create markers FS-BLACK-01 and FS-WHITE-01 with matching fabric colour, 25 layers and ratio S 1 / M 1.
3. Enter illustrative lay length 1 metre, width 60 inches and fabric used 10 kg per marker; explain these are entered teaching measurements, not calculated marker optimisation.
4. Set all four actual-cut quantities to 25 and rejected pieces to 0; save.

**Verify:** Markers yield 100 pieces and each required variant has 25 good pieces.

**Transition:** Next, reconcile fabric and register the bundles.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 9

---

## Slide 39 — Reconcile fabric and register the bundles

**Chapter:** 11 • CUTTING  
**Time:** 4 minutes

**Open:** Our cutting plan → reconciliation block and action buttons

### Read aloud

For this first order, we issue the twenty kilograms received from dyeing and use them for the hundred good pieces. Cutting waste, rejects and returns are zero, so the issue variance is zero. We complete cutting, post the quantities to the production orders and reconcile. Then we generate bundle records. These records track the panels; they do not replace the stock documents we already processed.

### Do on screen

1. Set Opening Fabric 0, Fabric Issued 20, Cutting Wastage 0 and Fabric Returned 0.
2. Verify consumed 20 kg, rejection 0, remaining 0 and issue variance 0 under our entered quantities.
3. Complete Cutting, Post to Production Orders and Reconcile, observing the result of each action.
4. Register Cut Pieces; verify total pieces 100 and their Cutting location. Update the appropriate bundle stage/location when panels move to embroidery and then sewing.

**Verify:** Cutting balances to zero and bundle totals agree with the four order lines.

**Transition:** Next, create and complete our embroidery job.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 9; garment_cutting_plan.py; garment_cutting_extra.py

---

## Slide 40 — Create and complete our embroidery job

**Chapter:** 12 • OUTSIDE PROCESSING  
**Time:** 6 minutes

**Open:** Garments → Embroidery / Printing → Embroidery / Printing Plans → New

### Read aloud

We create the outside-processing plan now. It belongs to our same order and uses FS Embroidery and the process type entered earlier. We add the colours and sizes, approve and create the vendor order. Each line sends twenty-five pieces and receives twenty-five accepted pieces at a rate of five, giving a process cost of five hundred. The service purchase must also be reviewed and billed later so the financial record follows the operation.

### Do on screen

1. Create a new embroidery plan for our garment plan, FS Embroidery, FS Flat Embroidery, and an agreed exercise deadline.
2. Add Colours & Sizes; set planned 25 and rate 5 on each of four lines; approve and Create Vendor Order.
3. Confirm the linked service PO. Mark Sent and record sent 25 per line.
4. Record received 25, rejected 0 and passing quality on every line; complete the job. If service billing uses received quantities, ensure the PO service received quantities reflect this completed work.

**Verify:** All 100 panels have returned and the service document is linked to this order.

**Transition:** Next, produce all four garment variants.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 9b; garment_embroidery_plan.py

---

## Slide 41 — Produce all four garment variants

**Chapter:** 13 • PRODUCTION & QUALITY  
**Time:** 7 minutes

**Open:** Our Final BOM → Production Orders

### Read aloud

All required fabric, trims and outside processing are now available. We open each garment manufacturing order, verify availability and execute its work orders. We record the actual exercise time and consumption, complete required quality checks and finish twenty-five pieces. After all four MOs are complete, finished quantity should total one hundred. We inspect the component consumption rather than assuming that a Done state alone proves the intended material quantities.

### Do on screen

1. Open each of the four garment MOs and check availability; reserve received components where needed.
2. Start and finish its Cutting, Sewing, Quality and Packing operations with recorded exercise times.
3. Complete required final-garment checks and record produced quantity 25 for each variant.
4. Finish all four MOs and inspect consumed fabric, trims, finished stock and the plan’s 100 produced pieces.

**Verify:** One hundred finished garments exist through completed manufacturing orders.

**Transition:** Next, review the quality records we created.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 10

---

## Slide 42 — Review the quality records we created

**Chapter:** 13 • PRODUCTION & QUALITY  
**Time:** 3 minutes

**Open:** Quality → checks filtered to our receipts and manufacturing orders

### Read aloud

The quality list now contains records because we performed inspections during this order. We review the yarn, grey and dyed receipts and the final garment checks. We can also open the separate roll records to see the measurements. Our main production run passed inspection. Next we will demonstrate a rejection decision using a small quantity of the yarn remaining from our purchased bag, without taking material needed by the finished order.

### Do on screen

1. Filter quality checks to our receipts and MOs.
2. Open a completed receipt check and a completed garment check.
3. Open our grey and dyed roll results.
4. Confirm our remaining FS Cotton stock before the separate rejection exercise.

**Verify:** All shown quality evidence was created during this recording.

**Transition:** Next, create a rejection decision from our remaining yarn.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Parts 2.2; 4 Stages 10, 13

---

## Slide 43 — Create a rejection decision from our remaining yarn

**Chapter:** 13 • PRODUCTION & QUALITY  
**Time:** 4 minutes

**Open:** Garments → Quality → Rejected Goods → New

### Read aloud

We bought twenty-five kilograms of yarn and used less than that for the main order. After confirming the remaining stock, we enter a separate teaching example: zero-point-one kilograms of that remainder has an oil stain. We create its rejection record and choose Scrap. Then we inspect the stock scrap and the named decision. This example uses material we actually received; it does not introduce a preloaded rejection or reduce the completed garment quantity.

### Do on screen

1. Verify at least 0.10 kg FS Cotton remains in our actual internal location after subcontract consumption and any top-ups.
2. Create Rejected Goods linked to our plan: stage Yarn, FS Cotton 30/1, quantity 0.10 kg, FS Yarn Supplier, FS Oil Stain, reason “Exercise: stained residual yarn”, and the actual source location.
3. Choose Scrap once and open the generated stock scrap; verify quantity, source and Done state.
4. Inspect decision user/date and close the rejection. If no residual yarn exists, explain the available decisions and skip the stock action instead of inventing stock.

**Verify:** The rejection decision and its stock effect are traceable to purchased residual yarn.

**Transition:** Next, create the packing plan and four cartons.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 13

---

## Slide 44 — Create the packing plan and four cartons

**Chapter:** 14 • PACKING & DELIVERY  
**Time:** 5 minutes

**Open:** Garments → Packing & Export → Packing Plans → New

### Read aloud

We create the packing plan after producing the garments. We select our order, its delivery and the carton type created earlier. Number the Cartons generates four cartons because each of the four variant lines has twenty-five pieces. We inspect the contents and enter a teaching net weight of five kilograms per carton. With zero-point-eight kilograms empty weight, each gross weight is five-point-eight kilograms.

### Do on screen

1. Create a new Packing Plan for our garment order and link the actual delivery created by our sales order.
2. Choose FS Carton 25 and Number the Cartons.
3. Inspect four cartons, each containing 25 pieces of its intended variant. Enter net weight 5 kg and shipping mark FS-PO-001 per carton.
4. Verify tare 0.8, gross 5.8 and CBM 0.072 each; approve as manager, then Mark Packed.

**Verify:** Packed total is 100 pieces across four numbered cartons.

**Transition:** Next, print our newly created packing list.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 10b

---

## Slide 45 — Print our newly created packing list

**Chapter:** 14 • PACKING & DELIVERY  
**Time:** 3 minutes

**Open:** Our packing plan → Packing List PDF

### Read aloud

This is the packing list generated from the records we just entered. Four cartons give twenty kilograms net, twenty-three-point-two kilograms gross and zero-point-two-eight-eight cubic metres. We inspect the buyer reference, the variant contents and carton numbers on the actual PDF. These weights are teaching measurements entered for the recording; a real shipment uses measured packing weights.

### Do on screen

1. Click Packing List PDF.
2. Verify four cartons, 100 pieces, net 20, gross 23.2 and CBM 0.288.
3. Check FS-PO-001 and the available export/shipment references.
4. Open the linked delivery to verify it is the delivery for our sales order.

**Verify:** The PDF is generated from this order’s packing records.

**Transition:** Next, validate the delivery at the produced quantity.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 10b

---

## Slide 46 — Validate the delivery at the produced quantity

**Chapter:** 14 • PACKING & DELIVERY  
**Time:** 4 minutes

**Open:** Our sales order → Delivery

### Read aloud

We use the delivery that belongs to our own order. To demonstrate the control, we temporarily propose twenty-six pieces on one line even though its MO produced twenty-five. We read the validation message without completing an excess shipment. We then restore the correct quantity and validate the hundred-piece delivery. The delivery override is a separate permission; it is not needed to complete this order correctly.

### Do on screen

1. Open our delivery and verify the produced and intended shipped quantities for all four variants.
2. Temporarily enter 26 on one line and attempt Validate; inspect the actual refusal. If a standard stock check appears first, explain it rather than claiming another control was exercised.
3. Restore every delivery line to 25, confirm total 100, then validate the legitimate delivery.
4. Check delivered quantities on the sales order and Mark Shipped on the linked packing plan.

**Verify:** Exactly the 100 pieces produced are delivered; no over-delivery is left in the story.

**Transition:** Next, create our invoice and enter supplier bills.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 11; Part 2.6

---

## Slide 47 — Create our invoice and enter supplier bills

**Chapter:** 15 • INVOICE & PROFIT  
**Time:** 8 minutes

**Open:** Our sales order → Create Invoice; our purchases → Create Bill

### Read aloud

We invoice the delivered order and inspect its quantities, prices, tax treatment and references before posting in this recording database. Its untaxed value is fifty thousand. We also create and review the supplier bills for purchases performed during the flow, using the amounts and references on those orders. That gives the profitability discussion actual recorded financial documents instead of relying on bills from a seeded scenario. Posting an invoice is not the same as receiving payment.

### Do on screen

1. From our sales order create the invoice; inspect 100 pieces at 500, tax/currency/references, then post the exercise invoice.
2. From each confirmed and received yarn, knitting, dyeing and trims PO, create its vendor bill, enter the vendor document reference/date and review the amounts.
3. Create the embroidery service bill after confirming its completed/received service quantities; review all order/project relationships.
4. Post the exercise vendor bills under the configured accounts and taxes; do not enter a customer payment unless separately demonstrating an actual exercise receipt.

**Verify:** Revenue and supplier charges come from financial documents entered during this walkthrough.

**Transition:** Next, review the cost of the order we just completed.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 4 Stage 12

---

## Slide 48 — Review the cost of the order we just completed

**Chapter:** 15 • INVOICE & PROFIT  
**Time:** 5 minutes

**Open:** Our garment plan → Profitability / project

### Read aloud

We can now review the result of our own order. Revenue is supported by the invoice, and purchases and service bills explain the supplier charges. We inspect material consumption and labour coverage in the configured profitability view. Buying a whole bag leaves residual stock, so the entire purchase amount should not automatically be described as the garment’s consumed yarn cost. Any remaining cost gap is explained explicitly rather than hidden inside a promised final margin.

### Do on screen

1. Open this plan’s Profitability and confirm its sales-order/project reference.
2. Trace the customer invoice and each of our five supplier purchase/bill groups.
3. Inspect stock consumption, recorded labour and other cost treatment; identify anything this configured view does not include.
4. Compare the estimate with recorded actuals and explain the remaining yarn, the 0.10 kg scrap and any unposted cost before discussing final profit.

**Verify:** Every amount shown has a document created in this recording.

**Transition:** Next, watch the dashboard become populated.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 3.9 Step 10; Part 4 Stage 12

---

## Slide 49 — Watch the dashboard become populated

**Chapter:** 16 • MANAGEMENT REPORTS  
**Time:** 3 minutes

**Open:** Garments → Dashboard / Planning → Order Status

### Read aloud

At the start these screens had no garment order. Now they show the order we created and completed. We inspect its stage and quantities and open the supporting plan. A blank database does not need artificial cards in every stage for the dashboard to work. As the factory enters more real orders, the same views will contain those orders at their own current stages.

### Do on screen

1. Open Dashboard and Order Status.
2. Locate our one order by its assigned reference.
3. Open its plan and compare ordered 100, produced 100, packed 100 and delivered 100.
4. Review remaining T&A tasks and close only those activities actually recorded as complete.

**Verify:** The dashboard is populated by our own workflow, not a sample-data loader.

**Transition:** Next, open material reports for our transactions.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 5

---

## Slide 50 — Open material reports for our transactions

**Chapter:** 16 • MANAGEMENT REPORTS  
**Time:** 4 minutes

**Open:** Garments → Reporting; Yarn / Knitting registers

### Read aloud

The material reports now have data because we purchased, transferred and inspected material. We filter them to our order and explain the required quantity alongside the larger whole-bag purchase. We inspect receipt quantities, bag weights and roll results, then show the dyeing colour lines. There is only one supplier per process in this exercise, so we explain comparison capabilities without pretending there is a multi-vendor performance history.

### Do on screen

1. Filter Yarn Requirement and Yarn Procurement to our plan.
2. Show planned kilograms, zero initial free stock, 25 kg bought and actual receipt balance.
3. Show Fabric Planning, our bag register and grey/dyed rolls.
4. Open Dyeing and Dye-Mill Vendors for our transactions and inspect live loss quantities.

**Verify:** Material reports can be traced to the documents we entered.

**Transition:** Next, open production, packing and schedule reports.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 5

---

## Slide 51 — Open production, packing and schedule reports

**Chapter:** 16 • MANAGEMENT REPORTS  
**Time:** 4 minutes

**Open:** Garments → Reporting

### Read aloud

We review the production and commercial reports using the same order filter. Cutting explains the fabric balance, embroidery shows all panels returned, and Cartons shows the four packages. BOM Cost reflects the recipe and rates we entered. Time and Action needs actual completion information just like the rest of the system, so we update completed activities from the records and leave anything genuinely outstanding visible.

### Do on screen

1. Open Cutting and Embroidery / Printing; inspect quantities, zero remaining balance and service cost.
2. Open Cartons and verify four cartons for our packing plan.
3. Open BOM Cost with costing access and inspect its current estimate.
4. Update completed T&A actuals from our recorded steps, then inspect Production Tracking for any remaining pending stage.

**Verify:** Reports describe this order’s actual recording state.

**Transition:** Next, explain actual loss and vendor performance.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 5

---

## Slide 52 — Explain actual loss and vendor performance

**Chapter:** 16 • MANAGEMENT REPORTS  
**Time:** 4 minutes

**Open:** Garments → Reporting → Wastage Analysis / Vendor Performance

### Read aloud

We finish the control reports by comparing the actual loss with the allowance for our processes. We read the base quantity and calculation on each row before comparing results. Cutting has zero waste in our baseline order, which is an honest result of the quantities we entered. The separate damaged-yarn scrap has its own document and should not be presented as a cutting variance. Vendor timing is based on the recorded dates and received lines.

### Do on screen

1. Filter Wastage Analysis to our order and read process, base, allowance, actual and variance.
2. Explain positive as loss above allowance and negative as below allowance.
3. Trace any value that differs from the simple planning equation to its source document and rounding.
4. Open Vendor Performance; show the records created so far, and use embroidery plan dates for service timing without a stock receipt.

**Verify:** No old sample variance or unsupported performance comparison is quoted.

**Transition:** Next, print the reports created by this order.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 5 Wastage Analysis

---

## Slide 53 — Print the reports created by this order

**Chapter:** 16 • MANAGEMENT REPORTS  
**Time:** 3 minutes

**Open:** Our filtered reports → list view → Print

### Read aloud

We have now created the data needed to generate reports. We select only our order’s rows and print the output. Then we verify its reference, quantities and totals against the on-screen records. These PDFs are the result of this blank-to-finished walkthrough. The same list can be exported using the available Odoo export controls when a spreadsheet is needed.

### Do on screen

1. Filter Yarn Requirement or Wastage Analysis to our assigned plan reference.
2. Switch to list view, select intended rows and Print.
3. Inspect the PDF for this order and compare totals.
4. Save the packing list, cost report and selected material report as the recording’s outputs.

**Verify:** Printed outputs contain our manually created order, not preloaded examples.

**Transition:** Next, match requirements to the work we performed.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 5; Part 9.4

---

## Slide 54 — Match requirements to the work we performed

**Chapter:** 17 • COVERAGE & HANDOVER  
**Time:** 3 minutes

**Open:** Requirement coverage appendix and supplied status sheet

### Read aloud

We can now connect the requirements to the workflow performed on screen. We created masters, entered a buyer order, processed materials, manufactured, packed, delivered and invoiced. Some alternatives, such as a second fabric or a different receipt route, were explained without adding extra transactions to this first order. The coverage table identifies those features, while the recording shows exactly what we executed.

### Do on screen

1. Open the two requirement maps in the appendix.
2. Point to examples we executed: yarn purchase, grey-roll gate, embroidery, packing and invoice.
3. Identify alternatives discussed only, such as lot tracking, yarn returns when none exist, and delivery override.
4. Use agreed acceptance cases for any additional validation.

**Verify:** The scope of the recorded evidence is stated accurately.

**Transition:** Next, explain optional choices after the baseline works.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 6

---

## Slide 55 — Explain optional choices after the baseline works

**Chapter:** 17 • COVERAGE & HANDOVER  
**Time:** 3 minutes

**Open:** Scope appendix; configuration forms if clarification is needed

### Read aloud

We completed the first order with a deliberately small dataset. The same setup can be extended with lot tracking, three-step receiving, blended yarns or a second fabric, provided the corresponding masters and transaction inputs are maintained. These are separate choices from adding a machine-level planning system or buyer EDI. Starting from blank demonstrates what information the factory must supply for each enabled feature.

### Do on screen

1. Explain the settings and master-data extensions from the scope appendix.
2. Use our completed order to show why enabling an extra requirement creates extra data-entry obligations.
3. List requested new development separately from the current workflow.

**Verify:** The audience understands the baseline and its extensions.

**Transition:** Next, replace the exercise values with factory data.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 7.2

---

## Slide 56 — Replace the exercise values with factory data

**Chapter:** 17 • COVERAGE & HANDOVER  
**Time:** 3 minutes

**Open:** Factory data checklist

### Read aloud

The recording shows the sequence and the required information. For implementation, the factory supplies its actual style consumption, vendor prices, process losses, quality limits and carton measurements. Our example rates and measurements are not production standards. We review those real masters, then process a representative pilot order through the same sequence and reconcile its quantities and costs.

### Do on screen

1. Use the master-data checklist to assign factory data owners.
2. Replace FS exercise names, prices and measurements with approved business data in the real implementation environment.
3. Use opening stock only when the actual business has stock and a verified opening balance; this recording started at zero.
4. Pilot and reconcile the factory’s own order before agreeing rollout.

**Verify:** The next step is grounded in the actual factory’s inputs.

**Transition:** Next, from blank database to a completed order.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Part 7.3; Part 8

---

## Slide 57 — From blank database to a completed order

**Chapter:** 17 • COVERAGE & HANDOVER  
**Time:** 2 minutes

**Open:** Our garment plan and printed packing list

### Read aloud

We started without garment orders or opening stock. We entered the masters and followed one order through purchasing, knitting, dyeing, cutting, embroidery, manufacturing, packing and delivery. We also created its invoice and reviewed the costs and reports. No sample-data loader was needed. The system’s business information came from the steps you watched us perform. Thank you.

### Do on screen

1. Return to our plan and show its final quantities.
2. Show the invoice, packing list and one control report.
3. Recap the factory inputs needed for its own pilot.
4. End the recording after the audience sees the result of the same order created at the start.

**Verify:** The recording closes the same order it created from blank.

**Source:** Demonstration_Guide.md — From-scratch recording scenario; Parts 7–8

---

## Slide 58 — Manual entry sheet • customer and products • 1/3

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Manual entry sheet • customer and products

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Enter these records manually. Prices are illustrative amounts in the chosen company currency; opening stock is zero.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Record to create | Fields / values to enter | When |
|---|---|---|
| FS Buyer | Company contact; actual exercise address and destination country | Scene 11 |
| Five suppliers | FS Yarn Supplier; FS Knitter; FS Dye Mill; FS Embroidery; FS Trims Supplier. Assign matching garment vendor roles. | Scene 11 |
| Colour / Size | Reuse installation attributes. Add Black, White and S, M if absent. | Scene 12 |
| FS Cotton 30/1 | Yarn; kg; 100% cotton; count 30/1; bag 25 kg; vendor FS Yarn Supplier at 310/kg. | Scene 12 |

**Source:** Demonstration_Guide.md — From-scratch scenario

---

## Slide 59 — Manual entry sheet • customer and products • 2/3

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Manual entry sheet • customer and products

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Enter these records manually. Prices are illustrative amounts in the chosen company currency; opening stock is zero.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Record to create | Fields / values to enter | When |
|---|---|---|
| FS Grey Jersey | Grey Fabric; kg; FS Knitter at 45/kg; composition FS Cotton 30/1 = 100%. | Scenes 12–13 |
| FS Dyed Jersey | Dyed Fabric; kg; source FS Grey Jersey; Colour Black / White; FS Dye Mill at 125/kg. | Scene 12 |
| FS T-Shirt | Garment; Units; sale price 500; Black/White × S/M = four variants; Order Grid Entry; MTO + Manufacture. | Scene 12 |
| Fabric consumption | FS Dyed Jersey, Main Fabric: S 0.18 kg/piece; M 0.22 kg/piece. | Scene 14 |

**Source:** Demonstration_Guide.md — From-scratch scenario

---

## Slide 60 — Manual entry sheet • customer and products • 3/3

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Manual entry sheet • customer and products

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Enter these records manually. Prices are illustrative amounts in the chosen company currency; opening stock is zero.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Record to create | Fields / values to enter | When |
|---|---|---|
| FS Main Label / FS Polybag | Stockable Units; Accessory / Packing Material; FS Trims Supplier prices 2 / 1; Per Piece factor 1. | Scene 15 |
| FS Carton | Packing Material, Units; supplier price 40; Per Piece factor 1; pack 25; Round Up. | Scene 15 |
| FS Thread Cone | Accessory, Units; supplier price 80; Consumption 150 m/piece; pack 5000 m; Round Up. Buy aggregate MO demand. | Scene 15 |

**Source:** Demonstration_Guide.md — From-scratch scenario

---

## Slide 61 — Manual entry sheet • settings and masters • 1/3

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Manual entry sheet • settings and masters

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Create or configure these before the relevant transaction. Installation defaults may be reused; no example business data is loaded.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Setting / master | Value to enter | Purpose |
|---|---|---|
| FS Loss Formula | Gross Up: knitting 3%, dyeing 8%, cutting 0%; no overriding vendor rule in this first run. | Requirement calculations |
| Garment settings | Bag 25 kg; roll 20 kg; RFQs on approval on; auto PO confirmation off; one-step receipt QC; delivery Block; lots off. | Baseline process |
| FS Jersey / FS Jersey 180 | Fabric type FS Jersey; quality GSM 180 ± 5, width 60 ± 1 inch. Assign to both fabrics. | Consistent roll inspection |

**Source:** Demonstration_Guide.md — From-scratch scenario

---

## Slide 62 — Manual entry sheet • settings and masters • 2/3

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Manual entry sheet • settings and masters

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Create or configure these before the relevant transaction. Installation defaults may be reused; no example business data is loaded.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Setting / master | Value to enter | Purpose |
|---|---|---|
| Style metadata | FS Style TS-001; FS Season; FS Brand. Assign to product and plan as relevant. | Identification and reporting |
| Lab dips | FS Black Dip and FS White Dip: matching colours, FS Dye Mill; approve both. | Colour approval |
| Defect / process | FS Oil Stain; FS Flat Embroidery. | Rejection and outside processing |

**Source:** Demonstration_Guide.md — From-scratch scenario

---

## Slide 63 — Manual entry sheet • settings and masters • 3/3

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Manual entry sheet • settings and masters

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Create or configure these before the relevant transaction. Installation defaults may be reused; no example business data is loaded.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Setting / master | Value to enter | Purpose |
|---|---|---|
| Packaging masters | FS Yarn Bag 25 kg. FS Carton 25: 60 × 40 × 30 cm; 25 pieces; empty weight 0.8 kg. | Bag and carton records |
| Work centres / BOM operations | 60 per hour per centre; exercise duration equivalent to 1 minute/piece per operation, converted to the actual duration basis. | Explicit labour inputs |
| Other Cost per Dozen | 48 on our Final BOM. | Teaching estimate input |

**Source:** Demonstration_Guide.md — From-scratch scenario

---

## Slide 64 — Manual entry sheet • transaction checkpoints • 1/3

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Manual entry sheet • transaction checkpoints

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. All transactions are created during the continuous recording. These are scenario inputs and arithmetic checks, not results of a new live execution.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Step | Input or expected checkpoint | Important distinction |
|---|---|---|
| Buyer order | FS-PO-001; 25 each Black S, Black M, White S, White M; price 500; total 100 pcs, untaxed 50,000. | Odoo assigns its own SO/GP numbers. |
| References | FS-EXP-001; FS-LC-001; FS-SHIP-001; cost centre FS-EXPORT; delivery today +60 days. | Use chosen exercise destination and company currency. |
| Requirements | 20 kg dyed; about 21.739 kg grey; about 22.411 kg yarn. | Use live BOM/transfer precision, not rounded slide figures. |
| Yarn purchase | After reviewing the generated RFQ, order and receive one 25 kg bag at 310/kg = 7,750 untaxed. | The unissued remainder stays in owned stock. |

**Source:** Demonstration_Guide.md — From-scratch scenario

---

## Slide 65 — Manual entry sheet • transaction checkpoints • 2/3

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Manual entry sheet • transaction checkpoints

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. All transactions are created during the continuous recording. These are scenario inputs and arithmetic checks, not results of a new live execution.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Step | Input or expected checkpoint | Important distinction |
|---|---|---|
| Bag register | FS-BAG-001; standard 25 kg; actual 25 kg; variance zero. | One receipt bag, counted once. |
| Knitting / dyeing | Receive the generated grey requirement; supply BOM-required grey; receive 10 kg Black + 10 kg White. | Resolve rounding shortages through documented additional supply. |
| Cutting | Two markers: 25 layers × (S 1 + M 1); actual 25 each variant; zero rejects/waste; issued and consumed 20 kg. | First run is a clean baseline, not fabricated loss statistics. |
| Embroidery | FS Embroidery; 25 sent/received per variant; rate 5; cost 500; rejects zero. | Confirm the service PO and enter its bill. |

**Source:** Demonstration_Guide.md — From-scratch scenario

---

## Slide 66 — Manual entry sheet • transaction checkpoints • 3/3

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Manual entry sheet • transaction checkpoints

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. All transactions are created during the continuous recording. These are scenario inputs and arithmetic checks, not results of a new live execution.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Step | Input or expected checkpoint | Important distinction |
|---|---|---|
| Residual-yarn rejection | 0.10 kg FS Cotton from verified remaining internal stock; defect FS Oil Stain; Scrap. | Skip the stock action if no actual surplus is available. |
| Packing | Four cartons ×25 pieces; enter net 5 kg each; tare 0.8; gross total 23.2; total CBM 0.288. | These weights are entered teaching measurements. |
| Production / delivery | Complete 25 per garment MO; four MOs; deliver 25 each = 100. | Any temporary over-delivery attempt is corrected before validation. |
| Invoice and bills | Invoice 100 ×500; review/post the five supplier groups and actual cost coverage. | An invoice is not a payment; purchase spend is not all consumed material. |

**Source:** Demonstration_Guide.md — From-scratch scenario

---

## Slide 67 — Access roles • all fourteen • 1/3

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Access roles • all fourteen

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Source: Demonstration_Guide.md 2.6. Capability reference; enter all business records manually.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Role | Typical person | Can do |
|---|---|---|
| User | store keeper, line supervisor | read plans and reports; type actuals: bag weights, roll inspection, cutting quantities, T&A dates |
| Planner | planning officer | create and submit stage plans, generate RFQs and subcontract orders, post cutting |
| Yarn Procurement User | yarn buyer | yarn requirement, RFQs, bag register, yarn receipts |
| Fabric Manager | knitting in-charge | yarn & fabric plans, knitter orders, grey roll register, yarn returns |
| Dyeing Manager | dyeing in-charge | dyeing plans, dye-mill orders, dyed roll register |

**Source:** Demonstration_Guide.md — ## 2.6

---

## Slide 68 — Access roles • all fourteen • 2/3

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Access roles • all fourteen

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Source: Demonstration_Guide.md 2.6. Capability reference; enter all business records manually.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Role | Typical person | Can do |
|---|---|---|
| Cutting Manager | cutting in-charge | cutting plans, markers, cut piece register |
| Embroidery Manager | embroidery in-charge | embroidery / printing plans and vendor orders |
| Production Manager | production in-charge | final BOMs, production orders, work orders |
| Quality Manager | QC head | quality checks, roll inspection, defects, decisions on rejected goods |
| Packing Manager | packing in-charge | packing plans, cartons, packing list |

**Source:** Demonstration_Guide.md — ## 2.6

---

## Slide 69 — Access roles • all fourteen • 3/3

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Access roles • all fourteen

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Source: Demonstration_Guide.md 2.6. Capability reference; enter all business records manually.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Role | Typical person | Can do |
|---|---|---|
| Planning Manager | factory manager | approves everything, releases production, re-plans, edits locked data |
| Garments Administrator | key user / IT | all configuration and masters |
| Garment Costing (the client's Garments Accountant*) | accounts | BOM cost, production cost, order profitability |
| Delivery Override | commercial manager | validate a delivery above the produced quantity |

**Source:** Demonstration_Guide.md — ## 2.6

---

## Slide 70 — First specification • section coverage • 1/4

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → First specification • section coverage

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Project-documented coverage. “Stage” references refer to the source guide, not preloaded records. Actual recording follows scenes 1–57.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Client sections | Subject | Where you showed it |
|---|---|---|
| §1–§2 | Purpose, overall flow | Part 1 + the Garment Plan status strip |
| §3–§4 | Sales order integration, automatic BOM and MO | Stage 1, Stage 7 |
| §5 | Planning module, five stages | Stage 2 |
| §6–§11 | Stage 1: yarn and grey fabric, calculation, purchase, fabric BOM, subcontracting, reports | Stage 3, 3b, 4 |
| §12–§15 | Stage 2: Time & Action, tasks, dates, Gantt | Stage 5 |

**Source:** Demonstration_Guide.md — ## 6.1

---

## Slide 71 — First specification • section coverage • 2/4

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → First specification • section coverage

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Project-documented coverage. “Stage” references refer to the source guide, not preloaded records. Actual recording follows scenes 1–57.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Client sections | Subject | Where you showed it |
|---|---|---|
| §16–§21 | Stage 3: dyeing by variant and colour, lab dips, subcontracting, reports | Stage 6 |
| §22–§26 | Stage 4: cutting by colour and size, consumption, excess and rejection, reconciliation | Stage 9 |
| §27–§31 | Stage 5: final BOM, accessory rules, hierarchy, cost report | Stage 7 |
| §32–§33 | Manufacturing order, production completion | Stage 10 |
| §34 | Delivery logic and control | Stage 11 |

**Source:** Demonstration_Guide.md — ## 6.1

---

## Slide 72 — First specification • section coverage • 3/4

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → First specification • section coverage

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Project-documented coverage. “Stage” references refer to the source guide, not preloaded records. Actual recording follows scenes 1–57.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Client sections | Subject | Where you showed it |
|---|---|---|
| §35 | End-to-end status tracking | Stage 2 + Order Status |
| §36 | The eight key reports | Part 5 |
| §37 | Approval workflow | Stage 3 (approve as manager) |
| §38 | Master data | Part 3 |
| §39 | Business controls and traceability | Stage 3b, 4, 13 |

**Source:** Demonstration_Guide.md — ## 6.1

---

## Slide 73 — First specification • section coverage • 4/4

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → First specification • section coverage

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Project-documented coverage. “Stage” references refer to the source guide, not preloaded records. Actual recording follows scenes 1–57.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Client sections | Subject | Where you showed it |
|---|---|---|
| §40–§41 | Architecture, standard documents | Part 1.4 |
| §42 | Analytic account, export fields, profitability | Stage 1, Stage 12 |

**Source:** Demonstration_Guide.md — ## 6.1

---

## Slide 74 — Second specification • all 84 points • 1/4

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Second specification • all 84 points

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Project-documented coverage. “Stage” references refer to the source guide, not preloaded records. Actual recording follows scenes 1–57.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Points | Subject | Demonstrated in |
|---|---|---|
| 1–7 | Architecture, menus, data model, plan header, variant matrix, stage statuses | Part 2.2, Stage 1–2 |
| 8–10 | Yarn requirement and purchase | Stage 3 |
| 11, 13, 14, 18 | LBS packaging, bag register, allocation, yarn return | Stage 3b |
| 12, 79 | Lot tracking yarn → fabric → garment | Part 2.3 (setting) + Stage 4 |
| 15–17, 19–22, 25 | Knitting, fabric BOM, production report, partial receipts | Stage 4 + Wastage Analysis |

**Source:** Demonstration_Guide.md — ## 6.2

---

## Slide 75 — Second specification • all 84 points • 2/4

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Second specification • all 84 points

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Project-documented coverage. “Stage” references refer to the source guide, not preloaded records. Actual recording follows scenes 1–57.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Points | Subject | Demonstrated in |
|---|---|---|
| 20, 21, 23, 24, 30 | Fabric development PO, quality master, roll inspection | Stage 4, Stage 6 |
| 26–29 | Dyeing from approved grey, allocation per colour, wastage, dye order | Stage 6 |
| 31–35 | Cutting plan, marker, wastage, cut piece inventory | Stage 9 |
| 36–39 | Embroidery / printing stage | Stage 9b |
| 40–47 | Manufacturing, BOM, variants, MO status, finished goods, SO status | Stage 7, 10 |

**Source:** Demonstration_Guide.md — ## 6.2

---

## Slide 76 — Second specification • all 84 points • 3/4

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Second specification • all 84 points

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Project-documented coverage. “Stage” references refer to the source guide, not preloaded records. Actual recording follows scenes 1–57.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Points | Subject | Demonstrated in |
|---|---|---|
| 48–50 | Packing plan, packing list, export delivery | Stage 10b |
| 51, 78 | Leftover and stage locations | Part 2.4, Stage 9 |
| 52–54 | Rejected stock workflow, nine checkpoints, defect master | Stage 13, Part 3.6 |
| 55–57 | Project per order, automatic tasks, task status | Stage 5 |
| 58–63 | Dashboards, reports A–G, tracking, wastage, vendor performance | Part 5 |

**Source:** Demonstration_Guide.md — ## 6.2

---

## Slide 77 — Second specification • all 84 points • 4/4

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Second specification • all 84 points

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Project-documented coverage. “Stage” references refer to the source guide, not preloaded records. Actual recording follows scenes 1–57.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Points | Subject | Demonstrated in |
|---|---|---|
| 64–65, 80 | Profitability, analytic structure, costing | Stage 12 |
| 66–67 | Configuration masters, wastage rule master | Part 3.6, 3.7 |
| 68–71 | Approval workflow, 13 roles, access, audit trail | Part 2.6 + Stage 3 |
| 72–77, 81–83 | Technical architecture, models, relationships, automation, subcontracting | Part 1.4 (say it, do not show code) |
| 84 | Final menu structure | Part 2.2 |

**Source:** Demonstration_Guide.md — ## 6.2

---

## Slide 78 — Scope and requested extensions • 1/2

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Scope and requested extensions

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Source: Demonstration_Guide.md 7.2. Capability reference; enter all business records manually.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Not there | Why | What to do if the client wants it |
|---|---|---|
| Per-operation sewing waste field | Sewing losses are standard Odoo scrap on the production order plus the final inspection | Change request: a small model per operation |
| A separate "loss account" per stage in accounting | Losses stay on the order's cost, which is where they belong for profit | Change request: analytic distribution per stage |
| What happens inside the knitter's factory | We only see what went out and what came back | Nothing can fix this except the vendor's own system |
| Machine-level planning (which knitting machine, which needle) | Out of scope of both documents | Change request, or Odoo's own work-centre capacity |

**Source:** Demonstration_Guide.md — ## 7.2

---

## Slide 79 — Scope and requested extensions • 2/2

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Scope and requested extensions

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Source: Demonstration_Guide.md 7.2. Capability reference; enter all business records manually.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Not there | Why | What to do if the client wants it |
|---|---|---|
| Payroll, HR, attendance | Different product | Odoo has its own apps |
| Barcode scanning on the floor | Not requested in either document | Odoo Barcode app + a small integration; quotable |
| Mobile app | Not requested; Odoo's web screens work on a tablet | — |
| Automatic buyer EDI / portal integration | Not requested | Quotable per buyer |

**Source:** Demonstration_Guide.md — ## 7.2

---

## Slide 80 — Factory data for go-live • 1/2

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Factory data for go-live

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Source: Demonstration_Guide.md 7.3. Capability reference; enter all business records manually.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| # | What | Why it matters |
|---|---|---|
| 1 | Product list: yarns, fabrics, trims, packing, garments | nothing calculates without them |
| 2 | Yarn composition per fabric (%) | yarn requirement |
| 3 | Size-wise consumption (kg per piece per size) | fabric requirement and cutting |
| 4 | Accessory rules per style | BOM and trim buying |
| 5 | Agreed loss percentages, and any per-vendor exceptions | every plan and the wastage analysis |

**Source:** Demonstration_Guide.md — ## 7.3

---

## Slide 81 — Factory data for go-live • 2/2

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Factory data for go-live

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Source: Demonstration_Guide.md 7.3. Capability reference; enter all business records manually.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| # | What | Why it matters |
|---|---|---|
| 6 | Fabric qualities with GSM and width tolerances | roll inspection |
| 7 | Carton types with sizes and pieces per carton | packing and CBM |
| 8 | Vendor list with roles (spinner, knitter, dye mill, embroidery, trims) | orders and vendor performance |
| 9 | Opening stock of yarn and fabric | first orders buy only the difference |
| 10 | Who approves what (the 14 roles) | approvals and audit trail |

**Source:** Demonstration_Guide.md — ## 7.3

---

## Slide 82 — All management reports • 1/4

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → All management reports

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Reports and registers use their actual Garments menu locations. Service-order timing is reviewed on the embroidery plan; service lines may have no stock receipt.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Screen / report | Question answered | Show this field or view |
|---|---|---|
| Dashboard / Order Status | What is running and where is it waiting? | Current stage; stage board |
| Production Planning | Which order, colour and size is delayed? | Quantities and delay |
| Yarn Requirement | What yarn and packaging do we need? | Required KG, bags, procurement |
| Yarn Procurement | What is outstanding or overdue? | Receipt balance and dates |

**Source:** Demonstration_Guide.md — Part 5

---

## Slide 83 — All management reports • 2/4

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → All management reports

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Reports and registers use their actual Garments menu locations. Service-order timing is reviewed on the embroidery plan; service lines may have no stock receipt.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Screen / report | Question answered | Show this field or view |
|---|---|---|
| Fabric Planning | How much is accepted or rejected? | Sent, received, approved, rejected |
| Yarn Bag Register | Which supplier bags are short? | Actual − standard weight |
| Fabric Roll Register | Which rolls failed specification? | GSM, width, defects, result |
| Time & Action | Which activity is holding the order? | Delay, dependencies, Gantt |

**Source:** Demonstration_Guide.md — Part 5

---

## Slide 84 — All management reports • 3/4

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → All management reports

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Reports and registers use their actual Garments menu locations. Service-order timing is reviewed on the embroidery plan; service lines may have no stock receipt.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Screen / report | Question answered | Show this field or view |
|---|---|---|
| Dyeing / Dye-Mill Vendors | Which colour or mill needs attention? | Wastage and colour balance |
| Cutting | What was cut and what fabric remains? | Good pieces, rejection, reconciliation |
| Embroidery / Printing | What remains with the vendor? | Sent, received, rejected, balance, cost |
| Cartons | What is in the shipment? | Contents, weights, carton numbers, CBM |

**Source:** Demonstration_Guide.md — Part 5

---

## Slide 85 — All management reports • 4/4

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → All management reports

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Reports and registers use their actual Garments menu locations. Service-order timing is reviewed on the embroidery plan; service lines may have no stock receipt.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Screen / report | Question answered | Show this field or view |
|---|---|---|
| BOM Cost | What is the planned garment cost? | Material, subcontracting, labour, per piece / dozen |
| Production Tracking | Which order and stage is pending? | Group by stage; Pending filter |
| Wastage Analysis | Where is actual loss above allowance? | Base, allowed, actual, variance |
| Vendor Performance | Who is late and what is pending? | On Time ÷ Received Lines; open balances |

**Source:** Demonstration_Guide.md — Part 5

---

## Slide 86 — Client questions and careful answers • 1/5

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Client questions and careful answers

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Suggested spoken answers, adapted from the guide to avoid unsupported upgrade, timing or commercial guarantees.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Question | Suggested answer |
|---|---|
| Is it standard Odoo? | One custom garment module extends Odoo 19 Enterprise; operational execution uses linked standard documents. |
| What happens on an Odoo upgrade? | Plan a compatibility review, module migration and regression test. Standard patterns help; they do not guarantee a zero-effort upgrade. |
| Can it support woven garments? | The documented planning, cutting, packing and reporting can be adapted. Confirm and pilot a purchased-fabric route; the yarn-to-knitting chain is knit-specific. |
| Can one garment use two fabrics? | Yes in the documented flow: use separate Main / Secondary consumption lines and inspect the generated fabric plans. |

**Source:** Demonstration_Guide.md — Part 8 (adapted)

---

## Slide 87 — Client questions and careful answers • 2/5

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Client questions and careful answers

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Suggested spoken answers, adapted from the guide to avoid unsupported upgrade, timing or commercial guarantees.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Question | Suggested answer |
|---|---|
| Can losses vary by vendor and season? | Use process, fabric, product, vendor and effective-date rules. Verify the applied rate and recalculation behaviour on the relevant plan. |
| Can we buy yarn in pounds? | The guide includes 100 lb packaging shown as 45.36 kg. Verify the packaging conversion and bag-count rounding. |
| Can a planner approve? | Approval is restricted to the Planning Manager role. Demonstrate with correctly assigned roles and a submitted plan. |
| What if the buyer changes an order? | Use Re-plan on a new exercise after completing the baseline order, inspect the old and new revisions and review all downstream document impacts before execution. |

**Source:** Demonstration_Guide.md — Part 8 (adapted)

---

## Slide 88 — Client questions and careful answers • 3/5

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Client questions and careful answers

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Suggested spoken answers, adapted from the guide to avoid unsupported upgrade, timing or commercial guarantees.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Question | Suggested answer |
|---|---|
| Can we see leftover fabric? | Show cutting reconciliation and the leftover location; inspect actual stock movements as well as register fields. |
| Can everything be printed or exported? | The guide provides document PDFs and selected-row report printing. Lists have Odoo export controls; demonstrate the specific output required. |
| How long will implementation take? | The guide gives indicative setup and data-preparation timing. Agree scope, data readiness, training and pilot results before committing a date. |
| How many users can use it? | Discuss the applicable Odoo licensing and commercial agreement separately; do not quote unverified current licence terms or prices in this recording. |

**Source:** Demonstration_Guide.md — Part 8 (adapted)

---

## Slide 89 — Client questions and careful answers • 4/5

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Client questions and careful answers

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Suggested spoken answers, adapted from the guide to avoid unsupported upgrade, timing or commercial guarantees.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Question | Suggested answer |
|---|---|
| Can we use Odoo Online? | The project guide targets custom-module hosting on Odoo.sh or an own server. Confirm the proposed hosting arrangement before deployment. |
| Can we import existing data? | The supplied import templates cover products, composition, consumption and accessory rules. Validate a sample import before full loading. |
| What if the network goes down? | Users need access to the Odoo server. Agree a temporary operating procedure and reconcile later entries; do not describe this module as offline-capable. |
| Can we add washing or another stage? | Process Types can represent washing in the documented outside-processing flow. A distinct new workflow stage needs scoped design and testing. |

**Source:** Demonstration_Guide.md — Part 8 (adapted)

---

## Slide 90 — Client questions and careful answers • 5/5

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Client questions and careful answers

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Suggested spoken answers, adapted from the guide to avoid unsupported upgrade, timing or commercial guarantees.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Question | Suggested answer |
|---|---|
| Are bags and rolls mandatory? | They are optional documents in the current implementation. Without them, the associated evidence is absent; the no-roll dyeing gate is bypassed. |
| Do we receive source code? | Source delivery and permitted use depend on the commercial licence and agreement. The implementation is an Odoo addon. |
| Who supports the factory after go-live? | Use the agreed support contract, contact path, response terms and responsibilities; these are not established by a product demonstration. |

**Source:** Demonstration_Guide.md — Part 8 (adapted)

---

## Slide 91 — Troubleshooting during recording • 1/2

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Troubleshooting during recording

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Pause the recording when a problem needs investigation. Resume after inspecting the cause; do not improvise transaction changes outside the current order’s documented sequence.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Symptom | Presenter response / action |
|---|---|
| An action seems to do nothing | Read the notification, then open the related tab or smart button; inspect the created document. |
| Approval is unavailable or refused | Explain the role control. Switch to the separate manager session on a submitted record. |
| Dye-mill order is refused | Inspect registered grey rolls and the absence of a passing roll; also verify lab dips, supplier and plan state. |
| Delivery is blocked | Read produced versus proposed quantity. Restore the produced quantity on our current delivery, then validate the correct shipment. Explain override as a separate permission. |

**Source:** Demonstration_Guide.md — Part 9.4

---

## Slide 92 — Troubleshooting during recording • 2/2

**Chapter:** APPENDIX • REFERENCE  
**Time:** optional reference

**Open:** Reference appendix → Troubleshooting during recording

### Read aloud

Use this reference when the audience asks for the detailed configuration or coverage. Pause the recording when a problem needs investigation. Resume after inspecting the cause; do not improvise transaction changes outside the current order’s documented sequence.

### Do on screen

1. Locate the relevant row.
2. Open the matching master, setting or workflow in Odoo if a live example is needed.
3. Read the source field and confirm it matches the intended company setup.

**Verify:** The question is answered using the relevant record or documented project scope.

**Presenter note:** This appendix is optional in the main recording.

| Symptom | Presenter response / action |
|---|---|
| Report opens a pivot | Switch to list view, filter, select rows, then Print. |
| Quality check has no Pass button | Use the actual check-type controls; instruction checks may use Validate / Next / Discard. |
| Figures differ from this script | Read the live field label, unit and value. Do not mix data from other orders. |
| Action button is missing on our order | Check this order’s state. If the action already created its document, open that document; otherwise finish the prerequisite. Do not switch to a seeded order. |

**Source:** Demonstration_Guide.md — Part 9.4

---
