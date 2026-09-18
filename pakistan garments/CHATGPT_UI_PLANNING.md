# Garments UI planning

## Information hierarchy
Dashboard first. Keep familiar stage menus so the demonstration still works. Add a clear
Order Board entry for the previous dashboard. Use short labels and descriptive button help.

Dashboard: dark ink header, teal accent, restrained amber/red exceptions, white cards on a
soft grey background. Header explains scope and freshness. Filter toolbar precedes KPIs.
Sections: production and WIP; stage distribution and order trend; shipment attention table;
quality and defects; inventory by item and unit; commercial totals by currency.

## Charts and interpretation
- Bar: ordered / produced / delivered pieces by selected grouping.
- Line: pieces ordered in each creation month (order intake, not daily production).
- Doughnut/pie: orders by current stage and quality inspection results.
- Histogram: open order delivery lateness (not due, 1–7, 8–14, 15–30, 31+ days).
- Scatter: order size versus production completion; Pearson r only for sufficient,
  nonconstant observations, with a note that correlation does not establish causation.
- Tables remain the accessible numerical alternative to every canvas chart.

## Filters
All dates, this month, last 30 days, custom range. Choose order-created or promised-delivery
basis; inclusive start/end. Customer, style, season, production manager, plan state and
current stage. Reset, manual refresh, optional 60-second refresh. Group comparisons by
stage/customer/style/season/manager. Native reporting provides additional custom filters,
favourites, multi-level groupings and day/week/month/quarter/year date grouping.

## Forms and reports
Scope styling to garment screens; retain all fields, permissions and business buttons.
Readable section titles, wrapped stage strip with individual stage labels, spaced notebook
pages, visible focus, useful button tooltips, sticky list headers. Status uses words plus
colour. Empty screens explain how records are created.

PDF: branded title band, printed date, scope, KPI summary, simple printable bar comparisons,
repeating table headers and clear totals. Do not rely on JavaScript/canvas for PDF charts.
