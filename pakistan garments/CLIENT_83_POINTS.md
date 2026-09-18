# Detail Garments Development Project — client's 83 points (full text)

> Converted from `Detail Garmnets Development Project.docx` received 2026-09-16.

Yes. For this requirement, I would **not build the entire process as a collection of unrelated custom forms**. The better architecture is to build a dedicated **Garments Planning & Manufacturing application on top of Odoo 19 Sales, Purchase, Inventory, MRP, Quality and Project**, with the custom app acting as the orchestration/control layer.
Odoo 19 already supports product variants, subcontracting with component resupply, lots/traceability, manufacturing BoMs and inventory movements. Your customization should therefore extend those standard objects rather than duplicate them.
**Odoo 19 Garments Planning & Manufacturing**
**Complete Functional & Technical Implementation Blueprint**
**Recommended application name**
**Garments Planning & Manufacturing**
Technical module:
garments_planning_mrp
The application should control the complete lifecycle:
**Customer Order → Yarn Procurement → Knitting/Grey Fabric → Quality → Dyeing → Cutting → Embroidery/Printing → Garment Manufacturing → Packing → Export Delivery**
**1. Overall Architecture**
The system should be designed around one central document:
**Garment Manufacturing Project / Order**
This record links everything belonging to one customer order.
Sales Order
│
▼
Garment Planning Order
│
├── Yarn Procurement
│       └── Yarn Purchase
│
├── Fabric Development / Knitting
│       └── Subcontracting PO
│
├── Fabric Quality
│
├── Fabric Dyeing
│       └── Subcontracting PO
│
├── Fabric Quality
│
├── Fabric Cutting
│
├── Embroidery / Printing
│       └── Subcontracting PO
│
├── Garment Manufacturing
│       └── Manufacturing Orders
│
├── Packing
│
├── Finished Goods
│
└── Export Delivery
Every transaction must carry a common:
Garment Planning Reference
Sales Order
Customer
Style
Product
Product Variant
Color
Size
Sales Order Line
Fabric
Production Lot
Project
This is critical for traceability.
**2. Recommended Main Menu Structure**
Although your requirement initially mentions five menus, operationally there are actually **six major manufacturing stages**. I recommend implementing them as:
Garments Planning
│
├── Dashboard
│
├── Sales Orders
│
├── Garment Planning
│
├── 01 Yarn Procurement
│
├── 02 Fabric Development
│
├── 03 Fabric Dyeing
│
├── 04 Fabric Cutting
│
├── 05 Embroidery & Printing
│
├── 06 Garment Manufacturing
│
├── Packing & Dispatch
│
├── Quality Control
│
├── Project Management
│
├── Reports
│
└── Configuration
**3. Core Data Model**
The most important design decision is the data structure.
**3.1 Sales Order**
Standard Odoo Sales Order should remain the commercial document.
Example:
SO/2026/00125
Customer: ABC Garments USA
Style: TSH-001
Product: Men's T-Shirt
Colors:
Black
White
Navy
Sizes:
S
M
L
XL
Order Quantity:
10,000 pcs
Odoo product variants should be used for attributes such as size and color. Odoo 19 supports product variants and variant-specific BoM components.
**4. Garment Planning Order**
After confirmation of the Sales Order, a button should appear:
**Create Garment Plan**
This creates:
Garment Planning No: GP/2026/0001
Sales Order: SO/2026/00125
Customer: ABC Garments
Style: TSH-001
Delivery Date: 30-Oct-2026
The system should copy the required products and variants from the Sales Order.
**5. Garment Planning Header**
**General Information**
Fields:

| Field | Type |
|---|---|
| Planning No | Sequence |
| Sales Order | Many2one |
| Customer | Related |
| Style | Many2one |
| Garment Product | Many2one |
| Product Variant | Many2one |
| Order Date | Date |
| Required Delivery Date | Date |
| Quantity | Float |
| UOM | Selection |
| Customer PO | Char |
| Season | Many2one |
| Brand | Many2one |
| Production Manager | Many2one |
| Project | Many2one |
| Overall Status | Selection |

**6. Variant Planning**
A sales order may contain:
Black:
S = 500
M = 1,000
L = 1,500
XL = 1,000
White:
S = 400
M = 900
L = 1,200
XL = 800
The garment plan should automatically generate a planning matrix.
**Variant Planning**

| Color | Size | SO Qty | Cutting Qty | Embroidery Qty | Sewing Qty | Packed Qty | Balance |
|---|---|---|---|---|---|---|---|
| Black | S | 500 | 510 | 510 | 505 | 500 | 0 |
| Black | M | 1000 | 1010 | 1010 | 1005 | 1000 | 0 |
| Black | L | 1500 | 1515 | 1515 | 1505 | 1500 | 0 |
| White | S | 400 | 405 | 405 | 400 | 400 | 0 |

This becomes the central quantity-control mechanism.
**7. Stage Status**
Each planning stage should have its own status:
Not Started
Planning
Waiting
In Progress
Partially Completed
Quality Inspection
Quality Passed
Quality Failed
Completed
Cancelled
Overall planning status can be calculated from these stages.
**8. Stage 1 — Yarn Procurement**
**Objective**
Purchase yarn specifically against the garment order and allocate it to the required fabric.
**8.1 Yarn Requirement**
The system should calculate yarn requirements from the fabric requirement.
Example:
Sales Order:
10,000 garments
Required Fabric:
5,500 KG
Yarn Requirement:
5,750 KG
Allowed Knitting Wastage:
5%
Maximum Expected Consumption:
6,037.50 KG
The 5% should be configurable rather than hard-coded.
**9. Yarn Requirement Document**
Create custom model:
garment.yarn.requirement
Fields:
Yarn Requirement No
Garment Plan
Sales Order
Fabric
Yarn
Yarn Type
Yarn Count
Color
Required Quantity
UOM
Allowed Wastage %
Expected Quantity
Vendor
Required Date
Status
**10. Yarn Purchase**
From Yarn Requirement:
**Button**
**Create Purchase Order**
The system creates an Odoo Purchase Order.
The PO should contain:
Yarn
Required Qty
Vendor
Sales Order
Garment Plan
Fabric
Yarn Requirement
**11. Yarn Weight Management**
Because yarn is purchased in LBS and packed in bags:
1 Bag = 100 LBS
Do **not** make "100 lbs" a fixed system rule.
Create configuration:
Packaging:
Yarn Bag
Standard Weight: 100 LBS
This allows another vendor/package to use 50 lbs or 80 lbs later.
**12. Yarn Receipt**
When yarn arrives:
Purchase Order
↓
Receipt
↓
Weight Recording
↓
Lot Creation
↓
Quality Check
↓
Available Yarn
Each yarn lot should have:
Yarn Lot No
Vendor
PO
Receipt
Weight
Number of Bags
Actual Weight
Fabric Allocation
Sales Order
Odoo 19 supports lot tracking and traceability, so yarn lots should use the standard Odoo lot mechanism.
**13. Yarn Bag Register**
Create custom screen:
**Yarn Bag Register**

| Bag No | Lot | Vendor | Standard LBS | Actual LBS | Fabric | SO |
|---|---|---|---|---|---|---|
| BAG001 | YRN001 | Vendor A | 100 | 99.5 | Fabric A | SO001 |
| BAG002 | YRN001 | Vendor A | 100 | 101.2 | Fabric A | SO001 |

This will provide accurate yarn accountability.
**14. Yarn Allocation to Knitting**
Once yarn is received, user selects:
**Send Yarn for Knitting**
The system asks:
Subcontractor
Fabric
Required Quantity
Yarn Lot
Yarn Quantity
Expected Wastage %
Expected Fabric Output
Example:
Yarn Sent = 5,000 lbs
Allowed Wastage = 5%
Expected Output = 4,750 lbs
The actual result will be recorded later.
**15. Subcontracting Knitting**
This should use Odoo's standard subcontracting functionality wherever possible.
Odoo's resupply subcontracting workflow allows the company to send components to the subcontractor, have the subcontractor manufacture the product, and receive the finished product back.
Create:
Purchase Order
↓
Resupply Transfer
↓
Subcontractor
↓
Grey Fabric Receipt
**16. Knitting BoM**
Example:
**Grey Fabric 40s Single Jersey**
BoM Type: Subcontracting
Output:
1 KG Grey Fabric
Component:
Yarn = 1.0526 KG
This can represent approximately 5% process loss.
However, I recommend **not hiding the wastage entirely inside the BoM**.
Instead maintain:
Standard Consumption
Expected Wastage %
Actual Consumption
Actual Wastage
This gives management meaningful production variance reporting.
**17. Knitting Production Report**
Required report:
**Yarn → Grey Fabric**

| Yarn Sent | Expected Fabric | Actual Fabric | Expected Waste | Actual Waste | Variance |
|---|---|---|---|---|---|
| 5,000 | 4,750 | 4,700 | 250 | 300 | +50 |

Also show:
Total Yarn Purchased
Total Yarn Received
Total Yarn Sent
Total Yarn Consumed
Total Yarn Returned
Balance Yarn
Expected Waste
Actual Waste
Waste %
**18. Yarn Return**
Subcontractor may return unused yarn.
Create:
**Yarn Return**
Subcontractor
Yarn
Lot
Quantity
Weight
Reason
Date
Garment Plan
The return should generate an inventory transfer back to the factory.
**19. Stage 2 — Fabric Development / Knitting**
Once yarn is available:
Yarn
↓
Knitting PO
↓
Yarn Resupply
↓
Grey Fabric Production
↓
Grey Fabric Receipt
↓
Quality Inspection
**20. Fabric Development PO**
The PO should automatically show:
Sales Order
Garment Plan
Fabric
Fabric Quality
Fabric GSM
Fabric Width
Fabric Construction
Color
Required Quantity
Allowed Wastage %
Expected Output
**21. Fabric Quality Master**
Create:
Fabric Quality Master
Fields:
Fabric Code
Fabric Name
Construction
GSM
Width
Composition
Yarn Count
Color
Tolerance GSM
Tolerance Width
**22. Grey Fabric Receipt**
Fabric may arrive partially.
Therefore the system must support:
Ordered = 5,000 KG
Receipt 1 = 2,000 KG
Receipt 2 = 1,500 KG
Receipt 3 = 1,500 KG
Total Received = 5,000 KG
Balance = 0
Standard Odoo partial receipts can be used, while the custom Garments application aggregates them against the planning record.
**23. Grey Fabric Quality Control**
On receipt, automatically create a Quality Control Point / Inspection.
Suggested fields:
Fabric Lot
Roll No
Weight
GSM
Width
Color
Shrinkage
Appearance
Defects
Inspection Result
Inspector
Inspection Date
Result:
Passed
Rejected
Hold
Conditional Approval
**24. Fabric Roll Tracking**
I strongly recommend tracking grey and dyed fabric by **roll/lot**.
Example:
GREY-LOT-001
Roll 001 = 85 KG
Roll 002 = 92 KG
Roll 003 = 88 KG
This becomes extremely important later when determining:
Which yarn
→ produced which fabric
→ dyed into which color
→ cut into which garments
→ manufactured into which finished goods.
Odoo's lot traceability is suitable for this chain.
**25. Stage 2 Reports**
**Fabric Development Report**
Show:
Sales Order
Fabric
Vendor
PO Qty
Received Qty
Pending Qty
Expected Waste
Actual Waste
Rejected Qty
Approved Qty
Balance
**26. Stage 3 — Fabric Dyeing**
This stage should start only from **approved grey fabric**.
Workflow:
Approved Grey Fabric
↓
Dyeing Allocation
↓
Color-wise Allocation
↓
Dyeing PO
↓
Send Fabric
↓
Dyeing
↓
Dyed Fabric Receipt
↓
Quality Inspection
↓
Approved Dyed Fabric
**27. Dyeing Allocation**
This is one of the most important custom screens.
Suppose:
Grey Fabric Available = 5,000 KG
Required:
Black = 1,500 KG
White = 1,200 KG
Navy = 1,000 KG
Red = 800 KG
The allocation table should show:

| Color | Required KG | Allocated KG | Sent KG | Received KG | Waste | Balance |
|---|---|---|---|---|---|---|
| Black | 1,500 | 1,500 | 1,500 | 1,425 | 75 | 0 |
| White | 1,200 | 1,200 | 1,200 | 1,140 | 60 | 0 |
| Navy | 1,000 | 1,000 | 1,000 | 950 | 50 | 0 |

**28. Dyeing Wastage**
Configuration:
Standard Dyeing Wastage = 5%
But the transaction stores:
Allocated Qty
Sent Qty
Received Qty
Expected Waste
Actual Waste
Waste %
Formula:
Actual Waste =
Sent Qty - Accepted Received Qty
**29. Dyeing Purchase Order**
System creates PO:
Vendor
Dyed Fabric
Color
Quantity
Rate
Sales Order
Garment Plan
Fabric Allocation
Expected Date
The grey fabric sent to the subcontractor should be traceable to the dyeing PO.
**30. Dyed Fabric Quality**
Each received color should undergo QC.
Example:
Color: Navy
Shade: Approved
GSM: 180
Width: 72"
Shrinkage: 3%
Appearance: Passed
Quantity: 1,420 KG
QC status:
Passed
Rejected
Hold
**31. Stage 4 — Fabric Cutting**
Once dyed fabric is approved:
Dyed Fabric
↓
Cutting Plan
↓
Cutting
↓
Cut Panels / Pieces
↓
Counting
↓
Rejected Pieces
↓
Approved Cut Pieces
**32. Cutting Plan**
The cutting plan should be generated from the Sales Order variants.
Example:

| Color | Size | Sales Qty | Required Cut Qty | Actual Cut | Reject | Balance |
|---|---|---|---|---|---|---|
| Black | S | 500 | 510 | 515 | 5 | 0 |
| Black | M | 1,000 | 1,010 | 1,015 | 8 | 0 |
| Black | L | 1,500 | 1,515 | 1,520 | 5 | 0 |

The system must prevent the user from accidentally allocating fabric belonging to another Sales Order unless authorized.
**33. Cutting Marker**
If required, add:
Marker No
Fabric Lot
Fabric Roll
Lay Length
No. of Layers
Marker Ratio
Expected Pieces
Actual Pieces
Fabric Consumption
This is useful for garment factories with detailed cutting operations.
**34. Cutting Wastage**
Record:
Fabric Issued
Fabric Consumed
Fabric Scrap
Fabric Return
Rejected Fabric
Expected Consumption
Actual Consumption
Variance
Example:
Issued = 1,000 KG
Consumed = 940 KG
Return = 30 KG
Waste = 30 KG
**35. Cut Piece Inventory**
This is important.
Don't treat all cut pieces merely as a text field.
Create an inventory/product structure such as:
CUT PANEL / CUT COMPONENT
or use internal manufacturing locations:
WH/Cutting
WH/Cutting/Approved
WH/Cutting/Rejected
WH/Cutting/Scrap
Every cutting transaction should generate inventory movements.
**36. Stage 5 — Embroidery / Printing**
This should be optional.
Planning status:
Required = Yes / No
If No:
Cutting → Sewing
If Yes:
Cutting
↓
Embroidery/Printing
↓
Subcontractor
↓
Receipt
↓
Quality
↓
Sewing
**37. Embroidery / Printing PO**
Create PO automatically.
Fields:
Vendor
Process Type
Style
Sales Order
Garment Plan
Color
Size
Quantity
Design
Artwork
Placement
Thread
Print Type
Required Date
**38. Embroidery/Printing Issue**
Create transfer:
Factory
↓
Embroidery Vendor
Track:
Issued Qty
Received Qty
Rejected Qty
Damaged Qty
Balance
**39. Embroidery/Printing Quality**
Example:
Artwork Correct
Placement Correct
Color Correct
Thread Correct
Print Quality
Stitch Quality
Measurement
Result:
Passed
Rejected
Rework
**40. Stage 6 — Garment Manufacturing**
This is the final internal manufacturing stage.
The system should create actual Odoo Manufacturing Orders.
Odoo supports BoMs and variant-specific manufacturing configurations.
**41. Garment BoM**
Example:
**T-Shirt Black / L**
Components:
Cut Fabric
Thread
Main Label
Size Label
Care Label
Hang Tag
Poly Bag
Carton
Button
Zipper
Embroidery
Print
Other Accessories
BoM structure:
Finished Garment
│
├── Fabric
├── Thread
├── Labels
├── Buttons
├── Zipper
├── Hang Tag
├── Poly Bag
├── Carton
└── Other Accessories
**42. Accessories Master**
Create separate accessory categories:
Labels
Buttons
Zippers
Threads
Tags
Poly Bags
Cartons
Stickers
Hangers
Packing Material
Other Accessories
Each item should have:
Product
UOM
Vendor
Lead Time
Consumption
Wastage %
**43. Dynamic Garment BoM**
The system should create a garment-specific BoM from:
Style
Color
Size
Fabric
Customer
Sales Order
Accessories
Packing Requirements
For example:
SO001
└── T-Shirt
├── Black
│    ├── S
│    ├── M
│    ├── L
│    └── XL
└── White
├── S
├── M
├── L
└── XL
**44. MO Creation**
Once cutting/embroidery material is available:
**Create Manufacturing Order**
Example:
MO/2026/00450
Product: T-Shirt
Variant: Black/L
Planned Qty: 1,500 PCS
Sales Order: SO001
Garment Plan: GP001
Components are automatically reserved.
**45. MO Status**
Draft
Confirmed
Material Available
Ready
In Production
Quality Check
Completed
Cancelled
**46. Finished Garment Receipt**
When MO is completed:
Finished Garment
↓
Finished Goods Location
↓
Sales Order Availability
The planning module should show:
SO Qty: 10,000
Manufactured: 9,800
Packed: 9,600
Available: 9,600
Balance: 400
**47. Sales Order Availability**
Add a custom smart button to Sales Order:
**Garment Production**
It opens:
Garment Plan
Production Status
Yarn Status
Fabric Status
Dyeing Status
Cutting Status
Embroidery Status
Manufacturing Status
Packing Status
**48. Final Packing**
Packing should be a separate controlled process.
Example:
Finished Garments
↓
Packing Plan
↓
Poly Bag
↓
Carton
↓
Carton Number
↓
Packing List
**49. Packing List**
System should generate:
**Export Packing List**
Customer
Sales Order
PO Number
Style
Carton No
Color
Size
Quantity
Net Weight
Gross Weight
Carton Dimensions
CBM
Example:

| Carton | Color | S | M | L | XL | Total |
|---|---|---|---|---|---|---|
| CTN001 | Black | 20 | 30 | 30 | 20 | 100 |
| CTN002 | Black | 20 | 30 | 30 | 20 | 100 |

**50. Export Delivery**
Delivery should remain the standard Odoo Inventory delivery linked to Sales Order.
The custom module should add:
Garment Plan
Packing List
Carton Details
Export Reference
Container
Shipment
Once finished quantity is available:
Ready for Export
The user can process the delivery.
**51. Leftover Stock**
This requirement needs a proper inventory design.
Create dedicated locations:
WH/Production Leftover
WH/Production Rejected
WH/Cutting Scrap
WH/Fabric Waste
WH/Accessories Leftover
WH/Finished Goods Reject
Every leftover transaction must record:
Sales Order
Garment Plan
Stage
Product
Quantity
Lot
Reason
User
Date
**52. Rejected Stock**
Rejected stock should never simply disappear.
Workflow:
Production
↓
Rejected
↓
Quality Decision
├── Rework
├── Downgrade
├── Scrap
└── Return to Stock
This gives management complete production-loss visibility.
**53. Quality Management**
Use Odoo Quality as the base framework.
Custom quality checkpoints should be created for:
Yarn Receiving
Grey Fabric
Dyed Fabric
Cutting
Embroidery
Printing
Sewing
Final Garment
Packing
Each inspection should contain:
Inspection No
Stage
Product
Lot
Sales Order
Garment Plan
Vendor
Inspector
Inspection Date
Result
Defect
Remarks
**54. Defect Master**
Create:
Fabric Defects
├── Hole
├── Shade Variation
├── GSM Variation
├── Width Variation
├── Stain
└── Other
Garment Defects
├── Stitching
├── Measurement
├── Print
├── Embroidery
├── Label
├── Button
├── Packing
└── Other
**55. Project Management Integration**
The complete garment order should automatically create an Odoo Project.
Example:
Project:
ABC Garments - SO001
Tasks:
01 Yarn Procurement
02 Yarn Receipt
03 Knitting
04 Grey Fabric QC
05 Dyeing
06 Dyed Fabric QC
07 Cutting
08 Embroidery
09 Sewing
10 Final QC
11 Packing
12 Export Dispatch
**56. Automatic Task Creation**
When Garment Plan is confirmed:
Create Project
↓
Create Tasks
↓
Assign Users
↓
Set Planned Dates
↓
Set Dependencies
Example:
Yarn Procurement
↓
Knitting
↓
Grey Fabric QC
↓
Dyeing
↓
Dyed Fabric QC
↓
Cutting
↓
Embroidery
↓
Sewing
↓
Final QC
↓
Packing
↓
Export
If embroidery isn't required:
Cutting → Sewing
**57. Task Status**
Each task:
New
Planning
In Progress
Waiting
Blocked
Quality Hold
Completed
Cancelled
Add:
Planned Start
Planned End
Actual Start
Actual End
Responsible User
Department
Vendor
Quantity
Completed Quantity
Balance Quantity
**58. Project Dashboard**
Management dashboard should show:
Total Garment Orders
Orders in Production
Orders Delayed
Yarn Pending
Fabric Pending
Dyeing Pending
Cutting Pending
Embroidery Pending
Sewing Pending
Packing Pending
Ready for Export
**59. Main Management Dashboard**
I recommend a dashboard like:
┌──────────────────────────────────────────┐
│ GARMENTS MANUFACTURING DASHBOARD         │
├────────────┬────────────┬────────────────┤
│ Open Orders│ In Process │ Ready Export   │
├────────────┼────────────┼────────────────┤
│ Yarn       │ Fabric     │ Dyeing         │
│ 12         │ 8          │ 6              │
├────────────┼────────────┼────────────────┤
│ Cutting    │ Embroidery │ Sewing        │
│ 5          │ 3          │ 7              │
├────────────┴────────────┴────────────────┤
│ Production Progress                       │
│ ████████████████ 72%                      │
├───────────────────────────────────────────┤
│ Delayed Orders                            │
└───────────────────────────────────────────┘
**60. Required Reports**
**A. Yarn Procurement Report**
Sales Order
Customer
Yarn
Vendor
Purchased
Received
Sent for Knitting
Consumed
Returned
Balance
Waste
**B. Knitting Report**
Fabric
Yarn Issued
Expected Fabric
Actual Fabric
Expected Waste
Actual Waste
Waste %
Variance
Vendor
**C. Grey Fabric Report**
PO
Fabric
Ordered
Received
Rejected
Approved
Pending
Waste
**D. Dyeing Report**
Fabric
Color
Grey Fabric Allocated
Sent
Received
Expected Waste
Actual Waste
Approved
Rejected
Balance
**E. Cutting Report**
Sales Order
Style
Color
Size
Fabric Issued
Pieces Required
Pieces Cut
Rejected
Wastage
Balance
**F. Embroidery Report**
SO
Style
Color
Size
Issued
Received
Rejected
Rework
Balance
**G. Manufacturing Report**
MO
SO
Style
Variant
Planned
Produced
Rejected
Rework
Good Qty
Balance
**61. Complete Production Tracking Report**
This should be one of the most important reports.
Example:

| Stage | Required | Completed | Balance | Status |
|---|---|---|---|---|
| Sales Order | 10,000 | 10,000 | 0 | Complete |
| Yarn | 5,800 KG | 5,800 | 0 | Complete |
| Grey Fabric | 5,500 KG | 5,420 | 80 | Complete |
| Dyed Fabric | 5,200 KG | 5,050 | 150 | Complete |
| Cutting | 10,000 PCS | 10,150 | 0 | Complete |
| Embroidery | 10,000 PCS | 10,050 | 0 | Complete |
| Sewing | 10,000 PCS | 9,850 | 150 | In Progress |
| Packing | 10,000 PCS | 9,700 | 300 | Pending |

**62. Wastage Analysis**
A dedicated report should compare:
Stage
Standard Waste %
Actual Waste %
Variance
Example:

| Process | Standard | Actual | Variance |
|---|---|---|---|
| Knitting | 5% | 4.8% | -0.2% |
| Dyeing | 5% | 6.2% | +1.2% |
| Cutting | 3% | 4.5% | +1.5% |

This gives management a direct view of production efficiency.
**63. Vendor Performance**
For every subcontractor:
Vendor
PO Count
On-Time %
Average Lead Time
Received Qty
Rejected Qty
Wastage %
Quality Pass %
Rework %
This is extremely useful for selecting subcontractors.
**64. Sales Order Profitability**
Because everything is linked to the Sales Order, you can eventually calculate:
Sales Revenue
- Yarn Cost
- Knitting Cost
- Dyeing Cost
- Embroidery Cost
- Fabric Cost
- Cutting Cost
- Sewing Cost
- Accessories
- Packing
- Freight
- Other Costs
------------------
Estimated/Actual Gross Margin
For an export manufacturing operation, I would also associate the Sales Order / Garment Plan with an **Analytic Account** so the entire order can be analyzed financially.
**65. Recommended Analytic Structure**
Example:
Customer
└── ABC Garments
Analytic Account
└── SO001 / Style TSH001
Analytic Distribution
├── Yarn
├── Knitting
├── Dyeing
├── Embroidery
├── Manufacturing
└── Packing
This will allow accounting and management to compare actual production cost against the sales order.
**66. Configuration Masters**
Create a **Configuration** menu with:
**Garment Masters**
Styles
Seasons
Brands
Product Attributes
Colors
Sizes
Fabric Qualities
Fabric Types
Yarn Types
Yarn Counts
Dyeing Types
Printing Types
Embroidery Types
Garment Operations
Defect Types
Wastage Rules
Packing Types
Carton Types
**67. Wastage Rule Master**
Do not hard-code 5%.
Create:
**Wastage Rule**

| Process | Standard Waste |
|---|---|
| Knitting | 5% |
| Dyeing | 5% |
| Cutting | 3% |
| Embroidery | 2% |
| Sewing | 2% |

Allow:
Effective Date
Product
Fabric
Process
Vendor
Percentage
Therefore different fabrics/vendors can have different limits.
**68. Approval Workflow**
I recommend approvals at major stages.
**Garment Plan**
Draft
↓
Submitted
↓
Approved
**Purchase**
RFQ
↓
Approved
↓
Confirmed
**Production**
Planned
↓
Released
↓
In Production
↓
Completed
**Quality**
Pending
↓
Inspection
├── Passed
├── Failed
└── Hold
**69. Security Groups**
Create:
Garments User
Garments Planner
Yarn Procurement User
Fabric Manager
Dyeing Manager
Cutting Manager
Embroidery Manager
Production Manager
Quality Manager
Packing Manager
Garments Accountant
Garments Manager
Garments Administrator
**70. Access Restrictions**
For example:
**Yarn User**
Can:
View yarn planning
Create yarn requirement
Create RFQ
Receive yarn
View yarn reports
Cannot:
Modify Sales Order
Complete MO
Change accounting
**Production Manager**
Can:
View all production
Create MO
Complete MO
Approve production
**71. Audit Trail**
Every important change should capture:
Created By
Created Date
Last Updated By
Last Updated Date
Approved By
Approval Date
Cancelled By
Cancellation Reason
For quantity adjustments:
Old Quantity
New Quantity
Reason
User
Date
**72. Technical Module Architecture**
I recommend breaking the development into logical components rather than one huge Python file.
garments_planning_mrp/
│
├── __init__.py
├── __manifest__.py
│
├── models/
│   ├── garment_plan.py
│   ├── garment_plan_line.py
│   ├── yarn_requirement.py
│   ├── yarn_allocation.py
│   ├── fabric_development.py
│   ├── fabric_allocation.py
│   ├── dyeing_plan.py
│   ├── dyeing_allocation.py
│   ├── cutting_plan.py
│   ├── cutting_line.py
│   ├── embroidery_plan.py
│   ├── garment_production.py
│   ├── packing_plan.py
│   ├── quality.py
│   └── project_integration.py
│
├── views/
│   ├── garment_plan_views.xml
│   ├── yarn_views.xml
│   ├── fabric_views.xml
│   ├── dyeing_views.xml
│   ├── cutting_views.xml
│   ├── embroidery_views.xml
│   ├── production_views.xml
│   ├── packing_views.xml
│   └── dashboard_views.xml
│
├── reports/
│   ├── yarn_report.xml
│   ├── fabric_report.xml
│   ├── dyeing_report.xml
│   ├── cutting_report.xml
│   ├── production_report.xml
│   └── packing_list.xml
│
├── security/
│   ├── ir.model.access.csv
│   └── security.xml
│
├── data/
│   ├── sequence.xml
│   ├── stages.xml
│   └── cron.xml
│
└── wizard/
├── yarn_allocation.py
├── dyeing_allocation.py
├── cutting_confirmation.py
└── production_creation.py
**73. Core Models**
I recommend at minimum:
garment.plan
garment.plan.line
garment.yarn.requirement
garment.yarn.allocation
garment.fabric.plan
garment.fabric.receipt
garment.dyeing.plan
garment.dyeing.line
garment.cutting.plan
garment.cutting.line
garment.embroidery.plan
garment.embroidery.line
garment.production.plan
garment.production.line
garment.packing.plan
garment.packing.line
garment.quality.inspection
garment.wastage.rule
garment.defect
garment.process.stage
**74. Important Relationships**
For example:
garment.plan
│
├── sale.order_id
│
├── project_id
│
├── yarn_requirement_ids
│
├── fabric_plan_ids
│
├── dyeing_plan_ids
│
├── cutting_plan_ids
│
├── embroidery_plan_ids
│
├── production_plan_ids
│
└── packing_plan_ids
Every child document should contain:
garment_plan_id
sale_order_id
sale_order_line_id
product_id
product_variant_id
where applicable.
**75. Automation Logic**
The most important automation is:
**Sales Order Confirmation**
When Sales Order is confirmed:
IF garment product
↓
Create Garment Plan
↓
Copy variants
↓
Calculate required fabric
↓
Calculate yarn requirement
↓
Create planning tasks
↓
Set delivery schedule
I recommend making the final PO/MO creation **controlled by the planner**, rather than automatically creating dozens of transactions immediately. This gives the production team an opportunity to review requirements before releasing procurement.
**76. Procurement Automation**
From Garment Plan:
Calculate Requirement
↓
Check Available Stock
↓
Required Qty = Demand - Available
↓
Create Purchase Request/RFQ
This can later be integrated with Odoo's replenishment/MTO mechanisms where appropriate. Odoo 19 supports MTO, reordering rules and MPS as replenishment strategies.
**77. Subcontracting Architecture**
For knitting, dyeing and embroidery, use:
Odoo Purchase
+
Odoo Subcontracting
+
Odoo Inventory
+
Custom Garment Planning
rather than developing a completely separate purchasing system.
For resupply subcontracting, Odoo already creates the subcontractor resupply order and finished-goods receipt from the confirmed PO.
**78. Inventory Locations**
Recommended structure:
WH
│
├── Raw Materials
│   ├── Yarn
│   ├── Accessories
│   └── Packing
│
├── Subcontracting
│
├── Grey Fabric
│
├── Dyed Fabric
│
├── Cutting
│   ├── Issued
│   ├── Approved
│   ├── Rejected
│   └── Scrap
│
├── Embroidery
│
├── Production
│
├── Finished Goods
│
├── Packing
│
├── Leftover
│
└── Rejected
**79. Lot Traceability**
I strongly recommend:
**Yarn**
Yarn Lot
**Grey Fabric**
Fabric Lot + Roll
**Dyed Fabric**
Dyed Lot + Roll
**Cut Pieces**
Cutting Batch
**Finished Garment**
Finished Production Lot
This creates a chain:
Finished Garment Lot
↓
MO
↓
Cutting Batch
↓
Dyed Fabric Roll
↓
Grey Fabric Roll
↓
Yarn Lot
↓
Yarn Vendor
Odoo 19's lot traceability and inventory move history can support this foundation.
**80. Costing**
For accurate garment costing, configure inventory valuation carefully.
Odoo 19 supports valuation by lot/serial and valuation layers, allowing actual component costs to flow into manufactured product valuation.
Use:
Yarn Cost
+ Knitting Cost
+ Grey Fabric Cost
+ Dyeing Cost
+ Cutting Cost
+ Embroidery Cost
+ Sewing Cost
+ Accessories
+ Packing
+ Other Manufacturing Cost
=
Garment Manufacturing Cost
Where applicable, landed costs can also be incorporated into inventory valuation for shipping, customs, insurance and related charges.
**81. Recommended Development Sequence**
Do **not** develop everything simultaneously.
Implement in this order.
**Phase 1 — Foundation**
1. Install Odoo 19
2. Install Sales
3. Install Purchase
4. Install Inventory
5. Install Manufacturing
6. Install Quality
7. Install Project
8. Configure warehouses
9. Configure locations
10. Configure product categories
11. Configure UOM
12. Configure lot tracking
**Phase 2 — Product Structure**
1. Garment products
2. Product attributes
3. Colors
4. Sizes
5. Styles
6. Fabric products
7. Yarn products
8. Accessories
9. Packing materials
10. Fabric qualities
**Phase 3 — Garment Planning**
Develop:
Garment Plan
Variant Planning
Production Schedule
Project Integration
Dashboard
**Phase 4 — Yarn**
Develop:
Yarn Requirement
Yarn PO
Yarn Receipt
Yarn Lot
Yarn Bag
Yarn Allocation
Yarn Return
Knitting Subcontracting
Yarn Reports
**Phase 5 — Fabric Development**
Develop:
Fabric Plan
Knitting PO
Resupply
Grey Fabric Receipt
Roll Tracking
Fabric QC
Fabric Reports
**Phase 6 — Dyeing**
Develop:
Dyeing Allocation
Color Allocation
Dyeing PO
Fabric Issue
Dyed Fabric Receipt
Dyed Fabric QC
Wastage Calculation
Dyeing Reports
**Phase 7 — Cutting**
Develop:
Cutting Plan
Variant Quantity Matrix
Fabric Issue
Marker
Cutting Batch
Cut Piece Inventory
Reject/Waste
Cutting Reports
**Phase 8 — Embroidery/Printing**
Develop:
Optional Process
Vendor Assignment
PO
Issue
Receipt
QC
Reject/Rework
Reports
**Phase 9 — Garment Manufacturing**
Develop:
Dynamic BoM
Accessory Management
MO Creation
Material Reservation
Production
Finished Goods
Rejected Goods
Rework
Manufacturing Reports
**Phase 10 — Packing & Export**
Develop:
Packing Plan
Carton Management
Packing List
Carton Labels
Export Delivery
Shipment Reference
**Phase 11 — Project Management**
Develop:
Automatic Project
Tasks
Dependencies
Deadlines
Responsibilities
Stage Dashboard
Delay Alerts
**Phase 12 — Reporting**
Finally develop:
Management Dashboard
Production Dashboard
Wastage Dashboard
Vendor Performance
Order Tracking
Costing
Profitability
Export Reports
**82. Recommended End-to-End Transaction**
The final implementation should work like this:
CUSTOMER
│
▼
SALES ORDER
│
▼
GARMENT PLAN
│
├───────────────┐
▼               ▼
YARN REQUIREMENT   PROJECT
│
▼
YARN PURCHASE
│
▼
YARN RECEIPT
│
▼
YARN LOT
│
▼
KNITTING PO
│
▼
YARN RESUPPLY
│
▼
GREY FABRIC
│
▼
GREY FABRIC QC
│
▼
DYEING ALLOCATION
│
▼
DYEING PO
│
▼
DYED FABRIC
│
▼
DYED FABRIC QC
│
▼
CUTTING PLAN
│
▼
CUT PIECES
│
├───────────────┐
│               │
▼               ▼
EMBROIDERY      DIRECT SEWING
│
▼
EMBROIDERY QC
│
▼
GARMENT MO
│
▼
SEWING
│
▼
FINAL QC
│
▼
FINISHED GOODS
│
▼
PACKING
│
▼
PACKING LIST
│
▼
EXPORT DELIVERY
│
▼
CUSTOMER
**83. Most Important Design Principle**
I would make **Garment Planning the "control tower"**, not the replacement for Odoo's standard applications.
**Standard Odoo should remain responsible for:**

| Function | Odoo |
|---|---|
| Customer | Contacts |
| Sales Order | Sales |
| Purchase Order | Purchase |
| Inventory | Inventory |
| Stock Moves | Inventory |
| Lots | Inventory |
| Subcontracting | MRP/Purchase/Inventory |
| BoM | MRP |
| MO | MRP |
| Quality | Quality |
| Accounting | Accounting |
| Analytic Accounting | Accounting |
| Project | Project |

**Custom Garments App should control:**

| Function | Custom |
|---|---|
| Garment Planning | ✓ |
| Style/Variant production planning | ✓ |
| Yarn allocation | ✓ |
| Yarn accountability | ✓ |
| Fabric allocation | ✓ |
| Color allocation | ✓ |
| Cutting planning | ✓ |
| Embroidery planning | ✓ |
| Production progress | ✓ |
| Wastage calculation | ✓ |
| Stage-wise reporting | ✓ |
| Garment order dashboard | ✓ |
| Production project | ✓ |
| Order traceability | ✓ |

This approach will make the solution considerably easier to maintain and upgrade.
**84. Final Recommended Application Structure**
The finished Odoo 19 application should look approximately like this:
GARMENTS PLANNING & MANUFACTURING
│
├── Dashboard
│
├── Garment Orders
│   ├── All Orders
│   ├── Draft
│   ├── In Production
│   ├── Delayed
│   └── Completed
│
├── Yarn Procurement
│   ├── Yarn Requirements
│   ├── Purchase Orders
│   ├── Yarn Receipts
│   ├── Yarn Allocation
│   ├── Yarn Returns
│   └── Reports
│
├── Fabric Development
│   ├── Fabric Plans
│   ├── Knitting Orders
│   ├── Grey Fabric Receipts
│   ├── Quality Control
│   └── Reports
│
├── Fabric Dyeing
│   ├── Dyeing Plans
│   ├── Color Allocation
│   ├── Dyeing Orders
│   ├── Dyed Fabric
│   ├── Quality Control
│   └── Reports
│
├── Fabric Cutting
│   ├── Cutting Plans
│   ├── Cutting Batches
│   ├── Cut Pieces
│   ├── Rejects
│   └── Reports
│
├── Embroidery & Printing
│   ├── Plans
│   ├── Vendor Orders
│   ├── Issue/Receipt
│   ├── Quality
│   └── Reports
│
├── Garment Manufacturing
│   ├── Production Plans
│   ├── Manufacturing Orders
│   ├── Accessories
│   ├── Finished Goods
│   ├── Rejects/Rework
│   └── Reports
│
├── Packing & Export
│   ├── Packing Plans
│   ├── Cartons
│   ├── Packing Lists
│   ├── Export Deliveries
│   └── Reports
│
├── Quality
│   ├── Inspections
│   ├── Defects
│   ├── Rejections
│   └── Quality Reports
│
├── Project Management
│   ├── Projects
│   ├── Tasks
│   ├── Delays
│   └── Project Reports
│
├── Reports
│   ├── Order Tracking
│   ├── Yarn
│   ├── Fabric
│   ├── Dyeing
│   ├── Cutting
│   ├── Embroidery
│   ├── Manufacturing
│   ├── Wastage
│   ├── Vendor Performance
│   ├── Costing
│   └── Profitability
│
└── Configuration
├── Styles
├── Fabric Qualities
├── Yarn
├── Wastage Rules
├── Processes
├── Defects
└── Settings
**My recommendation for the actual development**
For your project, I would divide the implementation into **three technical layers**:
**Layer 1 — Odoo Standard:** Sales + Purchase + Inventory + MRP + Quality + Project + Accounting.
**Layer 2 — Garment Control Module:** Garment Plan, stage allocation, yarn/fabric/color/cutting quantities, wastage, subcontractor tracking and production synchronization.
**Layer 3 — Management Reporting:** order-wise production dashboard, stage-wise quantity reconciliation, wastage analysis, vendor performance, costing and profitability.
This will prevent the custom application from becoming a second ERP inside Odoo and will preserve Odoo's standard inventory/accounting traceability. In particular, Odoo's existing subcontracting workflow should be leveraged for knitting, dyeing and embroidery rather than recreated.
**One important point before coding:** the 5% wastage should be implemented as a **configurable standard wastage rule**, with actual wastage recorded independently. Otherwise management will not be able to distinguish an approved process allowance from actual production loss.
If you want to proceed to development, the next logical document is a **Technical Specification / SRS for the developer**, containing every model, field name, field type, computed formula, button, workflow state, automated action, security group, menu, view and report required for Odoo 19. That can be turned directly into a development backlog for an Odoo.sh implementation.