# Garments Manufactring Planning Module — client requirement document (full text)

> Converted from the client's file `Garments Manufactring Planning Module.docx` (33 pages, Letter).
> Section numbers are the client's own; the section → page map is in `01_CLIENT_REQUIREMENT_FLOW.md` §0.
> Numbered headings below (## N. Title) are the client's 42 sections.

Absolutely. Below is a structured **Business Process Logic / Functional Specification** for the proposed **Garments Planning & Production Management customization in Odoo 19**. It is written in a format that can be shared with the client, functional consultant, or development team.

**Business Process Logic – Garments Planning & Production Management**

## 1. Purpose of Customization

The purpose of this customization is to develop a dedicated **Garments Planning & Production Management Module** in Odoo 19 to manage the complete garment manufacturing cycle from:

**Sales Order → Garment Planning → Yarn Procurement → Fabric Manufacturing → Time & Action Plan → Dyeing → Cutting → Final BOM → Garment Manufacturing → Finished Goods → Delivery**

The module will integrate with the standard Odoo modules:

Sales

Purchase

Inventory

Manufacturing (MRP)

Project

Subcontracting

Accounting/Costing

The customization will maintain the relationship between **Sales Order, Product Variant, Color, Size, Fabric, Yarn, Accessories, Manufacturing Orders and Finished Goods** throughout the complete manufacturing process.

## 2. Overall Business Process Flow

CUSTOMER SALES ORDER

│

▼

Product / Garment Variants

(Color + Size + Other Attributes)

│

▼

Automatic Garment BOM / MO Creation

│

▼

GARMENT PLANNING

│

├──────────────► 1. Yarn / Grey Fabric Planning

│                     │

│                     ▼

│                Yarn Requirement

│                     │

│                     ▼

│                Purchase Order

│                     │

│                     ▼

│                Fabric BOM

│                     │

│                     ▼

│                Fabric MO / Subcontract MO

│

├──────────────► 2. Time & Action Plan

│                     │

│                     ▼

│                 Project Tasks

│

├──────────────► 3. Dyeing Plan

│                     │

│                     ▼

│                Dyeing Subcontract

│

├──────────────► 4. Cutting Plan

│                     │

│                     ▼

│                Cutting Consumption

│

└──────────────► 5. Final BOM

│

▼

Accessories + Fabric

+ Carton + Components

│

▼

Main Garment MO

│

▼

Finished Garments

│

▼

Color + Size Stock

│

▼

DELIVERY

## 3. Sales Order Integration

### 3.1 Sales Order Creation

The process starts from the standard **Odoo Sales Order**.

The Sales Order will contain:

Customer

Order Date

Product

Product Variant

Color

Size

Ordered Quantity

Quantity in Dozen

Delivery Date

Other garment attributes

**Example**

| Product | Color | Size | Qty |
|---|---|---|---|
| Polo Shirt | Black | S | 100 |
| Polo Shirt | Black | M | 200 |
| Polo Shirt | Black | L | 200 |
| Polo Shirt | White | S | 100 |
| Polo Shirt | White | M | 200 |
| Polo Shirt | White | L | 200 |

The system should maintain the relationship between each **variant, color and size** and the original Sales Order.

## 4. Automatic BOM & Manufacturing Order Creation

Once the Sales Order is confirmed, the customization should automatically initiate the manufacturing structure.

**System Logic**

Confirm Sales Order

↓

Check Product / Variant

↓

Check Garment Manufacturing Configuration

↓

Create / Prepare BOM

↓

Create Main Manufacturing Order

↓

Link MO with Sales Order

↓

Create Garments Planning Record

The main MO should contain a reference to:

Sales Order

Customer

Product

Product Variant

Color

Size

Ordered Quantity

The system should prevent duplicate planning/MO creation for the same Sales Order unless specifically authorized.

## 5. Garments Planning Module

A separate custom module named, for example:

**Garments Planning**

will be developed.

Each planning record will be linked to:

Sales Order

Sales Order Line

Product

Product Variant

Main Manufacturing Order

Customer

Delivery Date

The module will contain five major planning stages/tabs:

Yarn / Grey Fabric Planning

Time & Action Plan

Dyeing Plan

Cutting Plan

Final BOM

## 6. Stage 1 – Yarn / Grey Fabric Planning

### 6.1 Objective

The purpose of this stage is to determine the yarn requirement for producing the required grey fabric for the garment order.

The user will create a **Grey Fabric Planning** record against the Sales Order.

**Required Information**

The planning screen should include:

Planning Number

Sales Order

Customer

Fabric

Fabric Type

Fabric Requirement

Planning Date

Yarn Procurement Date

Procurement Deadline

Fabric Production Date

Required Completion Date

Related MO

Subcontracting option

## 7. Yarn Requirement Calculation

The user should be able to add multiple yarn lines.

Each yarn line will contain:

| Field | Description |
|---|---|
| Yarn | Yarn Product |
| Yarn Count | Yarn count |
| Content | Yarn composition |
| Yield | Production yield |
| KG/DZN | Yarn consumption per dozen |
| Qty DZN | Required garment quantity in dozen |
| Required KG | Automatically calculated |
| Bags | Automatically calculated |
| Procurement Date | Required procurement date |
| Deadline | Procurement deadline |

**Calculation Logic**

For example:

**Required KG = KG/DZN × Quantity in Dozen**

If:

KG/DZN = 2.50 KG

Quantity = 100 dozen

Then:

**Required Yarn = 2.50 × 100 = 250 KG**

If yarn bag capacity is 25 KG:

**Total Bags = 250 ÷ 25 = 10 Bags**

The exact formula for yield and wastage should be configurable according to the company's production formula.

## 8. Automatic Yarn Purchase Order

Once Yarn Planning is approved, the system should automatically generate the required procurement transaction.

**Logic**

Yarn Planning

↓

Calculate Yarn Requirement

↓

Check Existing Stock

↓

Required Procurement Quantity

↓

Create RFQ / Purchase Order

↓

Select Vendor

↓

Confirm Purchase Order

↓

Receive Yarn

The system should provide a configurable option:

**Create Purchase Order**

The PO should contain:

Yarn

Required Quantity

UOM

Vendor

Required Delivery Date

Planning Reference

Sales Order Reference

Fabric Planning Reference

## 9. Fabric BOM Creation

The Grey Fabric Planning should also generate/create the relevant **Fabric BOM**.

Example:

GREY FABRIC

│

├── Yarn 1

├── Yarn 2

├── Yarn 3

└── Production Loss / Yield

The yarn should be treated as the component of the fabric BOM.

The BOM should maintain:

Fabric

Yarn Components

Consumption

Yield

Waste

Quantity

Cost

## 10. Fabric Subcontracting

The system should provide an option:

**☑****This Fabric MO is Subcontracted**

If selected:

Fabric Planning

↓

Fabric BOM

↓

Subcontracting MO

↓

Send Yarn / Components to Vendor

↓

Vendor Produces Grey Fabric

↓

Receive Grey Fabric

The subcontracting vendor should be linked with the relevant fabric planning.

The system should track:

Quantity sent

Quantity expected

Quantity received

Balance quantity

Vendor

Dispatch date

Expected return date

Actual receipt date

Rejection/Wastage, if applicable

## 11. Stage 1 Reports

The following reports should be available:

**Fabric Planning Report**

Sales Order

Customer

Fabric

Variant

Required Quantity

Planning Date

Fabric Production Date

Status

**Yarn Requirement Report**

Sales Order

Fabric

Yarn

Yarn Count

Content

Yield

KG/DZN

Qty DZN

Required KG

Bags

Stock Available

Procurement Quantity

**Yarn Procurement Report**

Yarn

Vendor

PO Number

PO Date

Required Date

Procurement Deadline

Ordered Quantity

Received Quantity

Balance

## 12. Stage 2 – Time & Action Plan

The second tab will manage the complete **Time & Action (T&A)** plan for the garment order.

The system should automatically create or link a **Project** with the Sales Order.

Example:

Sales Order SO001

↓

Garment Production Project

↓

Tasks

## 13. T&A Task Management

The user should be able to define tasks such as:

Yarn Procurement

Knitting

Grey Fabric Inspection

Dyeing

Fabric Inspection

Cutting

Sewing

Embroidery

Printing

Finishing

Packing

Final Inspection

Dispatch

Each task should contain:

| Field | Description |
|---|---|
| Task | Activity |
| Description | Task details |
| Required Qty | Required production quantity |
| Plan Per Day | Planned daily capacity |
| Will Start | Planned start date |
| Will End | Planned completion date |
| Responsible Person | Responsible user |
| Department | Department |
| Status | Planned / In Progress / Completed |
| Actual Start | Actual start |
| Actual End | Actual completion |

## 14. T&A Automatic Date Calculation

Where applicable, the system should calculate the planned completion date based on:

**Required Quantity ÷ Planned Daily Capacity**

Example:

Required Qty = 10,000 pcs

Plan Per Day = 2,000 pcs

Required Days:

**10,000 ÷ 2,000 = 5 days**

The system should calculate:

**Will Start + 5 working days = Will End**

Working calendars and holidays should ideally be configurable.

## 15. Project Plan Report

The system should provide a **Time & Action Planning Report** showing:

Sales Order

Customer

Product

Task

Description

Required Qty

Plan/Day

Planned Start

Planned End

Actual Start

Actual End

Delay Days

Responsible Person

Status

A Gantt-style view can also be considered if required.

## 16. Stage 3 – Dyeing Plan

The third stage will manage the dyeing of grey knitted fabric.

The process will be:

Grey Fabric Available

↓

Dyeing Planning

↓

Select Color

↓

Select Dye Mill

↓

Define Required Quantity

↓

Send Fabric to Dye Mill

↓

Dyeing Process

↓

Receive Dyed Fabric

## 17. Dyeing Plan by Variant & Color

The dyeing plan should be linked with:

Sales Order

Product

Variant

Color

Fabric

Required Quantity

The system should allow the user to define the quantity for each color.

Example:

| Color | Qty Dozen | KG/Dozen | Required KG |
|---|---|---|---|
| Black | 100 | 2.50 | 250 |
| White | 150 | 2.50 | 375 |
| Navy | 80 | 2.50 | 200 |

The system should calculate the required KG automatically.

## 18. Dyeing Plan Fields

The dyeing planning screen should include:

**General**

Sales Order

Product

Variant

Planning Date

Dyeing Deadline

Dye Mill

Vendor

Status

**Color Information**

Color

Approved Lab Option

Required Quantity

Qty Dozen

KG/DZN

Required KG

**Fabric Information**

The system should provide:

**Fabric 1 Details**

and

**Fabric 2 Details**

with an option to add additional fabrics where required.

## 19. Approved Lab Option

For each color, the system should provide an option to select the approved laboratory/color standard.

Example:

Color: Navy Blue

Approved Lab Option:

[ Navy Blue - Lab Dip 001 ]

Dye Mill:

[ ABC Dyeing ]

Status:

Approved

The selected approved color/lab option should remain linked to the dyeing transaction.

## 20. Dyeing Subcontracting

Dyeing should be handled as a subcontracting process.

Grey Fabric

↓

Dyeing Plan

↓

Dye Mill

↓

Send Fabric

↓

Subcontracting Process

↓

Receive Dyed Fabric

The system should track:

Fabric sent

Fabric received

Expected quantity

Actual quantity

Shortage

Rejection

Dyeing wastage

Sending date

Expected receipt date

Actual receipt date

## 21. Dyeing Reports

**Dyeing Planning Report**

Sales Order

Fabric

Color

Variant

Dye Mill

Required KG

Quantity Sent

Quantity Received

Balance

Deadline

Actual Receipt

Delay

**Dyeing Vendor Report**

The system should provide vendor-wise analysis:

Vendor

Number of dyeing orders

Total KG sent

Total KG received

Rejection

Wastage

Pending quantity

Average completion time

## 22. Stage 4 – Cutting Plan

The fourth stage manages the cutting of dyed fabric into garment pieces.

The process:

Dyed Fabric

↓

Cutting Plan

↓

Color

↓

Size

↓

Required PCS

↓

Fabric Consumption

↓

Cutting

↓

Good PCS

↓

Excess / Rejection

↓

Remaining Fabric / Wastage

## 23. Cutting Plan by Color & Size

The cutting plan should automatically fetch the required quantities from the Sales Order.

Example:

| Color | Size | SO Qty | Cutting Qty |
|---|---|---|---|
| Black | S | 100 | 100 |
| Black | M | 200 | 200 |
| Black | L | 200 | 200 |
| White | S | 100 | 100 |
| White | M | 200 | 200 |

The user should be able to record actual cutting quantities.

## 24. Size-wise Fabric Consumption

Each size should have configurable fabric consumption.

Example:

| Size | Consumption/Piece |
|---|---|
| S | 0.35 KG |
| M | 0.38 KG |
| L | 0.42 KG |
| XL | 0.46 KG |

The system should calculate:

**Total Fabric Consumption = Cutting PCS × Consumption per Piece**

Example:

200 pieces × 0.38 KG = **76 KG**

## 25. Cutting Excess & Rejection

The cutting module should separately track:

Required PCS

Planned Cutting PCS

Actual Cutting PCS

Good PCS

Excess PCS

Rejected PCS

Fabric Consumed

Remaining Fabric

Cutting Waste

Example:

Required = 1,000 PCS

Cutting = 1,020 PCS

Good = 1,000 PCS

Excess = 20 PCS

Rejected = 5 PCS

Excess and rejected quantities should be reported separately.

## 26. Cutting Fabric Reconciliation

The system should provide a proper reconciliation:

Available Dyed Fabric

-

Actual Fabric Consumed

=

Remaining Fabric

-

Wastage

=

Final Balance

The report should show:

Opening Fabric

Fabric Received

Available Fabric

Fabric Consumed

Wastage

Rejection

Remaining Fabric

## 27. Stage 5 – Final Bill of Material

The fifth stage is the final BOM preparation for the main garment MO.

The final BOM can include:

**Fabric**

Dyed Fabric

Different Fabric Types

Main Fabric

Secondary Fabric

**Accessories**

Buttons

Zippers

Labels

Thread

Elastic

Tags

Polybags

Cartons

Packaging materials

Other accessories

## 28. Accessory Consumption by Variant

Each accessory should have configurable consumption rules.

For example:

| Accessory | Consumption |
|---|---|
| Button | 3 PCS/Garment |
| Main Label | 1 PCS/Garment |
| Size Label | 1 PCS/Garment |
| Polybag | 1 PCS/Garment |
| Carton | 20 PCS/Carton |

The system should calculate accessory requirements according to the relevant garment quantity/variant.

## 29. Accessory Calculation Properties

Each accessory line should have a configurable **Calculation Property**.

Possible calculation methods:

Per Piece

Per Dozen

Percentage

Fixed Quantity

Per Color

Per Size

Per Order

Consumption-based

Example:

**Button**

Calculation:

**Garment Quantity × 3**

**Polybag**

Calculation:

**Garment Quantity × 1**

**Carton**

Calculation:

**Garment Quantity ÷ 20**

The calculation method should be configurable rather than hard-coded wherever possible.

## 30. Final Garment BOM Hierarchy

The final BOM should provide a complete hierarchy.

Example:

GARMENT – POLO SHIRT

│

├── FABRIC

│   ├── Dyed Fabric

│   │   └── Grey Fabric

│   │       ├── Yarn A

│   │       └── Yarn B

│

├── ACCESSORIES

│   ├── Button

│   ├── Main Label

│   ├── Size Label

│   ├── Thread

│   └── Polybag

│

├── PACKING

│   ├── Carton

│   └── Packing Material

│

└── PRODUCTION COST

├── Material Cost

├── Subcontracting Cost

├── Labor Cost

└── Other Manufacturing Cost

## 31. Complete BOM Cost Report

A major requirement is a **Complete MO BOM Hierarchy with Cost**.

The report should show:

| Level | Component | Qty | Unit Cost | Total Cost |
|---|---|---|---|---|
| 0 | Garment | 1 | — | — |
| 1 | Fabric | 1 | $X | $X |
| 2 | Yarn | X KG | $X | $X |
| 1 | Button | 3 PCS | $X | $X |
| 1 | Label | 1 PCS | $X | $X |
| 1 | Carton | 0.05 | $X | $X |

The report should calculate:

**Material Cost + Subcontracting Cost + Manufacturing Cost + Other Costs = Final Product Cost**

The report should support multi-level BOM explosion.

## 32. Main Manufacturing Order

Once all planning stages are completed/approved, the system should process the main garment MO.

The main MO should be linked with:

Sales Order

Garment Planning

Fabric Planning

Dyeing Plan

Cutting Plan

Final BOM

Accessories

Finished Goods

The MO should use the final approved BOM.

## 33. Production Completion

Once the manufacturing process is completed:

Cutting Completed

↓

Garment Production

↓

Quality Inspection

↓

Packing

↓

Finished Goods

↓

Inventory

Finished goods should be created in Odoo Inventory according to:

Product

Color

Size

Variant

Quantity

## 34. Delivery Logic

The final requirement is that once the MO is completed, each size and color from the Sales Order should become available for delivery.

Example:

Sales Order:

| Color | Size | Ordered | Manufactured | Available |
|---|---|---|---|---|
| Black | S | 100 | 100 | 100 |
| Black | M | 200 | 200 | 200 |
| Black | L | 200 | 200 | 200 |
| White | S | 100 | 100 | 100 |

The delivery order should automatically reserve the corresponding finished products.

**Important Control**

The system should ensure that:

**Manufactured Quantity ≤ Available Production Quantity**

and delivery should only be allowed against available finished goods unless an authorized user overrides the restriction.

## 35. End-to-End Status Tracking

The Garments Planning record should provide an overall status dashboard.

Example:

| Stage | Status |
|---|---|
| Sales Order | Confirmed |
| Yarn Planning | Completed |
| Yarn Procurement | Received |
| Grey Fabric | Completed |
| Time & Action | In Progress |
| Dyeing | Completed |
| Cutting | Completed |
| Final BOM | Approved |
| Main MO | In Progress |
| Finished Goods | Completed |
| Delivery | Ready |

This will allow management to immediately identify where an order is currently pending.

## 36. Key Reports Required

The customization should provide at least the following reports.

## 1. Garment Production Planning Report

Sales Order

Customer

Product

Variant

Color

Size

Quantity

Current Stage

Planned Completion Date

Actual Completion Date

Delay

## 2. Yarn Requirement Report

Yarn

Count

Content

Yield

KG/DZN

Required DZN

Required KG

Bags

Stock

Procurement Qty

PO

Vendor

## 3. Fabric Planning Report

Fabric

Sales Order

Required Qty

Produced Qty

Sent to Vendor

Received

Balance

Deadline

## 4. Time & Action Report

Activity

Start Date

End Date

Required Qty

Daily Plan

Actual Qty

Delay

## 5. Dyeing Report

Dye Mill

Fabric

Color

Quantity Sent

Quantity Received

Rejection

Balance

Deadline

## 6. Cutting Report

Color

Size

Required PCS

Cut PCS

Good PCS

Excess

Rejection

Fabric Consumption

Remaining Fabric

Waste

## 7. BOM Cost Report

Main Product

BOM Level

Component

Quantity

Unit Cost

Total Cost

Subcontract Cost

Manufacturing Cost

Final Cost

## 8. Order Status Report

A consolidated management report:

Sales Order

↓

Yarn

↓

Fabric

↓

Dyeing

↓

Cutting

↓

Production

↓

Packing

↓

Finished Goods

↓

Delivery

## 37. Recommended Approval Workflow

For proper control, each major planning stage should have an approval workflow.

**Suggested workflow**

Draft

↓

Prepared

↓

Submitted

↓

Approved

↓

In Progress

↓

Completed

For example:

**Yarn Planning**

**Draft → Submitted → Approved → PO Created → Yarn Received → Completed**

**Dyeing**

**Draft → Approved → Fabric Sent → Processing → Received → Completed**

**Cutting**

**Draft → Approved → Cutting Started → Cutting Completed → Reconciled**

**Final BOM**

**Draft → Submitted → Approved → MO Released**

This will prevent users from changing critical planning information after production has started without proper authorization.

## 38. Master Data Required

For the customization to work properly, the following master data should be configured.

**Product Master**

Garment

Fabric

Grey Fabric

Yarn

Accessories

Packing Materials

**Attributes**

Color

Size

Style

Fabric Type

Yarn Count

Content

**Production Configuration**

Fabric consumption

Yarn consumption

KG/DZN

Yield

Waste %

Size-wise consumption

Accessory consumption

**Vendor Master**

Yarn suppliers

Knitting vendors

Dyeing mills

Other subcontractors

## 39. Important Business Controls

The customization should include controls for:

**Sales Order → Planning linkage**

**Planning → MO linkage**

**Planning → PO linkage**

**Fabric → Yarn traceability**

**Grey Fabric → Dyeing traceability**

**Dyed Fabric → Cutting traceability**

**Cutting → Main MO traceability**

**Main MO → Finished Goods traceability**

**Finished Goods → Delivery traceability**

Every transaction should retain its source document/reference.

## 40. Proposed Final Architecture

The recommended architecture is:

SALES ORDER

│

▼

GARMENT PLANNING

│

┌────────────────┼─────────────────┐

│                │                 │

▼                ▼                 ▼

YARN/FABRIC       TIME & ACTION       DYEING

PLANNING             PLAN             PLAN

│                │                 │

▼                ▼                 ▼

PURCHASE PO        PROJECT          SUBCONTRACT

│                                  │

▼                                  ▼

YARN RECEIPT                       DYED FABRIC

│                                  │

▼                                  ▼

FABRIC MO                         CUTTING PLAN

│                                  │

└──────────────┬───────────────────┘

▼

FINAL BOM

│

▼

MAIN GARMENT MO

│

▼

FINISHED GARMENTS

│

┌─────────┴─────────┐

▼                   ▼

COLOR                 SIZE

│                   │

└─────────┬─────────┘

▼

DELIVERY

## 41. Key Development Principle

I would recommend **not developing this as a completely independent manufacturing system**. The customization should act as a **Garments Planning & Control layer over Odoo's standard Sales, Purchase, Inventory, MRP, Project and Subcontracting functionality**.

This is important because the custom module should create and update standard Odoo documents rather than duplicate them.

For example:

Yarn procurement → standard **Purchase Order**

Fabric manufacturing → standard **Manufacturing Order**

Fabric subcontracting → standard **Subcontracting**

Dyeing → standard **Subcontracting**

T&A → standard **Project/Tasks**

Finished goods → standard **Inventory**

Final production → standard **Manufacturing Order**

Customer dispatch → standard **Delivery Order**

The custom **Garments Planning** module should primarily control the planning, calculations, relationships, approvals, and reports across these standard Odoo transactions.

This approach will make the customization significantly easier to maintain and will preserve Odoo's standard inventory valuation, procurement, MRP, subcontracting, costing, traceability, and delivery mechanisms.

**42.** **Analytical Account**

Yes. **You can add an Analytical Account on the Sales Order in Odoo 19** and use it to track export orders, profitability, revenue, and related costs.

For your garments/export workflow, I would actually recommend using **Analytic Account + Analytic Distribution** rather than only adding a simple field.

**Recommended structure**

For example:

**Analytic Account:** EXPORT – USA – Customer ABC – SO001

Then link the Sales Order and relevant costs to that analytic account.

Sales Order

│

├── Analytical Account

│       ↓

│   Export Order Tracking

│

├── Yarn Purchase

├── Fabric Production

├── Dyeing

├── Cutting

├── Accessories

├── Garment Production

├── Freight / Logistics

├── Other Export Costs

│

└── Sales Revenue

↓

Profitability Analysis

**For your Garments Planning customization**

I would add these fields to the **Sales Order**:

| Field | Purpose |
|---|---|
| Export Order | Yes/No |
| Export Customer | Customer |
| Export Country | Destination |
| Export Order/Project | Reference |
| Analytical Account | Tracking account |
| Export Cost Center | Optional |
| Shipment/Container Ref. | Export tracking |
| LC/Contract Ref. | If applicable |

When the Sales Order is confirmed, the system can **automatically create or assign an Analytical Account**.

For example:

SO/2026/0058

Customer: ABC USA

Country: USA

Product: Polo Shirt

Qty: 10,000 PCS

Analytic Account:

EXPORT/ABC-USA/SO0058

**What you can then track**

You can analyze the complete export order:

**Revenue**

Sales Order value

Invoice value

Customer receipts

**Production Cost**

Yarn

Fabric

Dyeing

Cutting

Accessories

Manufacturing

**Export Cost**

Freight

Clearing

Customs

Transportation

Documentation

Port charges

Other export expenses

Then you can obtain:

**Export Order Profit = Revenue − Total Allocated Costs**

**One important point**

If your objective is **one analytical account per export Sales Order**, this is straightforward.

But if you want to analyze:

Customer → Export Country → Sales Order → Product → Production Stage

then I recommend designing **multiple analytic dimensions** rather than creating hundreds of analytical accounts.

For example:

Analytic Plan: Export Orders

│

├── Customer

├── Country

├── Sales Order

├── Product/Style

└── Export Shipment

This would give you much better reporting in Odoo 19.
