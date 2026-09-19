## 19.0.1.7.0 (2026-09-16) — purpose KPIs and charts

Asked for right after 1.6.0: the purpose split should be readable at a glance,
not only as a list of chips.

### Added — on the Employee Query page, in the "Withdrawals by purpose" card
- **Four KPI tiles**: the biggest purpose with its share of everything
  withdrawn, how much left the balance for something **other** than a plain
  commission payout (amount, count and share), how many purposes this agent has
  actually used out of those set up, and what is still waiting to be confirmed.
- **Share by purpose** — doughnut of the confirmed amount per purpose.
- **By purpose — last 12 months** — stacked bars per month, the top five
  purposes plus "Other purposes". A purpose with nothing in those months is
  left out, and an agent with no payout in a year gets a plain note instead of
  an empty chart.
- Both charts use the page's existing Chart.js setup, its palette and its
  light/dark tokens, and survive a breadcrumb round trip.

### Tests
`test_withdrawal_purpose.py` grows to 14 checks — the KPIs and both charts are
recomputed from the same withdrawals and must agree with the tiles and rows.
Browser walk on the test server: chips, tiles, both canvases painted, still
painted after coming back through the breadcrumb, two columns of tiles and no
sideways scroll at 390px, no console errors.

### Note
The withdrawal slip already named the purpose from 1.6.0 (employee copy and
internal copy); verified on production for WD00017 "Event Ticket".

