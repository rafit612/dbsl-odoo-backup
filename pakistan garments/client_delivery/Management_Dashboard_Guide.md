# Management dashboard

Open **Garments → Dashboard** after upgrading `dotbd_garment_planning` to 19.0.3.25.0.
The previous stage board remains under **Planning → Order Board**.

## Look and feel

The whole module — this dashboard, every list (including Quality Checks and the Time &
Action calendar), every order form, every kanban board — now uses one visual design instead
of the Odoo default: **monochromatic indigo with a glass (frosted) surface**. Panels, filter bars, KPI tiles, the order form's sheet and every
kanban card sit as translucent, blurred cards over a soft gradient canvas, in one colour
family rather than Odoo's stock white-and-grey. Status colours (done/in progress/blocked)
are kept, but muted to sit inside the same palette rather than fighting it — an order that
needs attention still needs to visibly need attention.

The screen follows the Odoo colour scheme chosen in **My Profile → Preferences → Colour Scheme**:
light and dark are both supported, including the charts, and both use the same design.

![Order status board, light](order_status_board_light.png)
![Order status board, dark](order_status_board_dark.png)

## Finding a screen without the menus

Odoo's menu → submenu structure is fine once you know it and slow while you are learning it, so
the dashboard carries its own **sidebar** down the left:

- Every screen you are allowed to open, **grouped by category** — Planning, Yarn, Knitting, Dyeing,
  Cutting, Embroidery / Printing, Production, Quality, Packing & Export, Reporting, Configuration —
  the same grouping as the menus, one click instead of two or three.
- A **search box** at the top of the sidebar: type a few letters (*dye*, *carton*, *roll*, *bag*) and
  the list narrows to the matching screens as you type. Press **Enter** to open the first match.
- The sidebar shows only what **your role** may open: a user without the costing role never sees
  the costing screens there, because it is built from the same menu permissions Odoo already applies.
- It is there even while the figures are still loading, so it works as a launcher regardless.
- **Hide menu / Show menu** (top right) folds the sidebar away and gives the dashboard the full
  width; the choice is remembered on that computer.

While the sidebar is open, **Odoo's own row of menus at the top is hidden** — the sidebar already
lists the same screens, and users told us the menu → submenu row was the confusing part. Hide the
sidebar and the top menus come straight back, so there is never a screen with no way out. The app
switcher, the *Garments* name and the icons on the right never move.

On a narrow screen the sidebar moves above the dashboard as a short scrollable block.

## Run a management review
1. Select created-date or promised-delivery date, then a date range.
   **Customer, Style, Season, Manager and Stage are type-to-find fields**: start typing and the
   list narrows to what matches — a factory with three hundred customers never has to scroll a
   dropdown. Arrow keys and Enter work; pick **All** at the top of the list to clear that filter.
   Press **Apply filters** when the selection is right.
2. Optionally narrow by customer, style, season, production manager, stage and status.
3. Choose the comparison grouping and press **Apply filters**.
4. Review overdue deliveries, pieces awaiting production and pieces ready to ship.
5. **Order status board** — every order in the current filter, one row each, with the
   same eight status pills (Yarn, Grey Fabric, Dyeing, Final BOM, Cutting,
   Embroidery / Printing, Production, Delivery) an order's own stage strip shows. This is
   the fastest way to see which orders are stuck and exactly where, without opening each
   one. It sits right under the KPI cards, before the charts, as its own dedicated section.
   The board scrolls inside its own panel with the stage names pinned at the top, so a long
   order book never pushes the charts off the screen. The *Find in these results* search
   further down the page narrows this board as well as the Orders & shipments table.
6. Read the production comparison, stage mix, monthly order intake, delivery-delay
   histogram, roll inspection mix and order-size/completion scatter chart.
7. Expand **View values** for accessible chart data. Open an order — from the status board
   or the production comparison — to act on its plan.
8. Review quality decisions, shipment statuses, stock availability and commercial values.
9. Print **Summary PDF** for the currently applied filters. It contains the filters,
   production bars, orders, shipment status, quality, commercial values and current stock.

Refresh manually or turn on the 60-second refresh. Updates reflect saved Odoo records;
this is not a machine telemetry feed. The timestamp is shown in UTC.

## Meaning of the numbers
- Date filters select plans, not individual production events. Monthly intake is pieces
  grouped by the plan's creation month, not pieces manufactured that month.
- Awaiting production = max(ordered − produced, 0), summed per plan.
- Ready to ship = max(produced − delivered, 0), summed per plan.
- Overdue orders have undelivered pieces and a promised date before today.
- Quality charts count fabric rolls. Rejections count cases; a case may have several defects.
- Inventory is current internal-location stock for enabled companies. It does not change
  with customer/order date filters. Quantities stay in each product's own unit.
- Commercial values require Garments Costing access. Order values exclude tax and margin
  is estimated sales margin. Posted invoice values include tax and subtract refunds;
  a shared invoice can contain orders outside the selected cohort. Currencies stay separate.
- Correlation appears only for at least three orders with varying observations. It does
  not show causation or measure worker productivity.

## Detailed analysis
Reporting → Production Tracking, Wastage Analysis and Vendor Performance now offer graph,
list and pivot modes. Use native Filters, Group By and Favourites for custom conditions,
saved searches and multiple grouping levels. Date filters and monthly grouping are added
to operational and analysis searches where supported. All existing export/PDF actions remain.
