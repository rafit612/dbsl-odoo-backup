# 04 — Project Plan: Garments Planning & Production (Odoo 19)

## Goal

Deliver **one module, `dotbd_garment_planning`** (international version) so that one confirmed
export Sales Order drives yarn buying, knitting, T&A, dyeing, cutting, final BOM, production and
delivery in standard Odoo documents — all linked through the order project — with stage
approvals, 8 reports and order profitability.

## Commercial context

- Our client **Bilal Shaikh** is a middleman who owns a software company; the end client is a garment manufacturer.
- End client was promised **2 months**. We commit **4 weeks build + 4 weeks acceptance-test support**.
- Communication with the end client goes through the partner.
- Edition: **Odoo 19 Enterprise** (confirmed).

## Principles

1. **Planning layer, not a second ERP** ([06_ARCHITECTURE.md](06_ARCHITECTURE.md) AD-1).
2. **Configure before customise, customise before create** ([02_MODULE_MAPPING.md](02_MODULE_MAPPING.md), [09_ODOO_MODULE_INVENTORY.md](09_ODOO_MODULE_INVENTORY.md)).
3. **Every document linked to the order project and plan** ([10_ERP_INTEGRATION_MAP.md](10_ERP_INTEGRATION_MAP.md)).
4. **Answers G-01…G-19 before building calculations**; scope frozen end of week 1.
5. **Weekly partner demo on the worked scenario** (SO/2026/0058, 1,000 polo shirts).
6. **Fresh install + tests every week**, not only upgrades.

## Team (4-week build, lean offshore pricing)

| Role | Allocation | Owns |
|---|---|---|
| Technical lead | review 25% weeks 1–4 | design, code review, weekly partner demo |
| Senior Odoo developer A | 100% weeks 1–4, on call weeks 5–8 | setup & install automation, plan core, order hub, Final BOM & release, delivery control |
| Senior Odoo developer B | 100% weeks 1–4, on call weeks 5–8 | Stage 1 yarn/grey fabric, Stage 2 T&A, Stage 3 dyeing, Stage 4 cutting, reports |
| QA | 50% weeks 3–4 | tests, install test, regression |

Partner (Bilal's company) owns: requirement calls with the end client, end-user training, first-line support, master data loading.

## Work packages (Complete package, 306 h × USD 12 = USD 3,672 → USD 3,600; Essential 272 h → USD 3,200)

Client references: section and page of the client's file `Garments Manufactring Planning Module.docx` (map in 01 §0).

| # | Work package | Client spec | Weeks | Hours | Deliverables | Exit criteria |
|---|---|---|---|---|---|---|
| 0 | Module setup & install automation | §38 p.26–27, §41 p.28–29 | 1 | 20 | Full `depends`, `post_init_hook`, starting data, 5 role groups, Settings → Garments, import templates | Fresh Enterprise DB: `-i` gives working setup (11 §8) |
| 1 | Sales order, Garment Plan, order hub | §3–§5 p.2–5, §35 p.23, §39 p.27–28, §42 p.29–33 | 1 | 32 | Export fields, dozens, analytic naming, plan + lines, draft MOs held, duplicate control, project on every PO/transfer/MO, status view | Confirm SO → plan + 6 draft MOs + project + analytic |
| 2 | Stage 1 Yarn & Grey Fabric | §6–§11 p.5–9 | 1–2 | 36 | Yarn calc, stock check, RFQ, fabric BOM, knitting MO/subcontract, tracking, approvals | 437 kg yarn → RFQ; grey fabric received |
| 3 | Stage 2 Time & Action | §12–§15 p.9–11 | 2 | 20 | T&A fields on template tasks, working-day dates, actuals, delay, task + plan Gantt | T&A generated; delay shows |
| 4 | Stage 3 Dyeing | §16–§21 p.12–15 | 2 | 30 | Lab dips, per-colour lines, dye-mill subcontract, shortage/rejection/wastage | Grey sent, dyed received per colour |
| 5 | Stage 4 Cutting | §22–§26 p.15–18 | 3 | 28 | Colour×size cutting, size consumption, excess/reject, posting, reconciliation | Reconciliation balances to 0 |
| 6 | Stage 5 Final BOM, release, delivery | §27–§30 p.18–20, §32–§34 p.21–22 | 3 | 40 | Accessory rules (8 methods), variant BOMs, approval, MO release, delivery guard | 6 MOs done, delivery reserved, guard works |
| 7 | Reports — analysis views | §36 p.23–25 | 3–4 | 24 | RPT-1…RPT-8 list/pivot/graph, Excel export | Reports match scenario numbers |
| 8 | PDF layouts & BOM cost report (Complete only) | §31 p.20–21, §36 p.23–25 | 4 | 20 | PDF layouts, BOM cost hierarchy with MO cost analysis | PDF matches screen |
| 9 | Testing & fixes | §37 p.25–26 (controls) | 4 | 20 | Core-flow + install tests (full suite in Complete) | 0 failing tests on fresh install |
| 10 | Deployment & handover | — | 4 | 8 | Deployment, source, user guide, one training for partner team | Partner sign-off |
| 11 | Acceptance-test support | — | 5–8 | 16 | Fixes during end-client UAT (Essential: 2 weeks / 8 h) | UAT sign-off |
| – | Coordination | — | 1–4 | 12 | Weekly demo call with partner | — |
| | **Total** |  | **4 + 4 weeks** | **306** | | |

Payment: 40% signing · 40% week-4 handover · 20% acceptance sign-off or 15 days after handover.

## Week plan

| Week | Senior dev A | Senior dev B | Lead / QA |
|---|---|---|---|
| 1 | Skeleton, install hook, security, settings; SO integration, draft-hold hook, hub helper, plan core | Yarn/fabric models & calcs; RFQ | Design review; demo 1 |
| 2 | Plan status, revisions; Final BOM generator start | Fabric BOM, knitting subcontract; T&A dates; dyeing | Demo 2 |
| 3 | Accessory rules, release, delivery guard | Cutting posting & reconciliation; report views | QA starts; demo 3 |
| 4 | PDF & BOM cost report; tests; deployment | Remaining reports; tests | Regression, handover, training |
| 5–8 | Fixes (on call) | Fixes (on call) | UAT coordination with partner |

## Dependencies

```mermaid
flowchart LR
    P0[P0 Discovery] --> P1[P1 Config]
    P1 --> P2[P2 Plan core + hub]
    P2 --> P3[P3 Yarn/Grey]
    P2 --> P4[P4 T&A]
    P3 --> P5[P5 Dyeing]
    P5 --> P6[P6 Cutting]
    P6 --> P7[P7 Final BOM/MO/Delivery]
    P3 --> P8[P8 Reports]
    P7 --> P8
    P8 --> P9[P9 Tests]
    P9 --> P10[P10 Handover]
    P10 --> P11[P11 UAT support]
```

## Risk register

| # | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R1 | Loss/yield formulas unclear (G-01/G-02) | High | High | Formula sheet signed day 3; formulas are configuration |
| R2 | End client puts Enterprise on Odoo Online (no custom modules) | Medium | Blocker | Confirm hosting on day 1; Odoo.sh or server |
| R3 | Later request for a Community copy of the module | Low | Medium | Enterprise dependencies limited (AD-12); removal estimated on request |
| R4 | Holding MTO MOs in draft interacts with reservation/scheduler | Medium | Medium | Prototype days 1–3 on clean DB; fallback AD-4b |
| R5 | Scope creep: CMT subcontracting, bundles, export docs | High | High | Change-request process; scope frozen end of week 1 |
| R6 | Buyer amendments mid-production | High | Medium | Plan revisions (AD-9) |
| R7 | Master data late/poor | Medium | High | Templates on day 1; delays move date day-for-day (partner terms) |
| R8 | Report layout expectations | Medium | Medium | Layouts approved at week-3 demo |
| R9 | A plan-created document misses the order project → cost missing from profitability | Medium | Medium | Single `_garment_link_document` helper + test per document type |
| R10 | **4-week compression with 2 developers** and a lean budget: little slack | High | High | Plan core + hub helper first (week 1); stages split across both developers; daily fresh-DB integration; weekly partner demo; weeks 5–8 buffer; strict change requests |
| R11 | Slow answers through the middleman | Medium | High | 2-working-day answer rule in quotation; joint calls hosted by partner |

## Change control

Anything not traceable to an ID in 01 is a change request: written estimate, partner approval,
then scheduled. Hourly rate as in [08_QUOTATION.md](08_QUOTATION.md).

## Challenges discovered

- **Guide wording vs real screens (walkthrough 2026-09-15):** the quality-check window for instruction checks has
  *Validate / Next / Discard*, not *Pass*; wide one2many tables (yarn lines) scroll sideways; users read T&A
  statuses as system progress although they come from typed actual dates. Rule: check every guide step on a fresh
  database with screenshots before handing a guide over.
- **Buttons without visible result** (Generate Stage Plans, Check Stock, Create Dye-Mill Order…) made users think the
  module was broken: every action button now returns a notification and hides once its job is done.
- **Client document inconsistencies** (G-01 KG/DZN basis, G-19 cutting example) remain open for the workshop; the
  module follows the interpretation listed in FEATURES §16.
- **A second, deeper client document** (*Detail Garmnets Development Project.docx*, 84 points, 16 September 2026)
  arrived after the first build was finished. It repeated the original scope and added roll and bag level tracking,
  an embroidery / printing stage, packing and export documents, rejected-goods decisions, analysis screens and more
  masters and roles. It was audited point by point (`CLIENT_83_POINTS_STATUS.md`) and then implemented in full
  (module 19.0.3.0.0, Phase 12 in 05_TODO.md). Lesson: audit a new client document against the built module before
  quoting or promising anything, and keep the audit as the delivery document.
- **Odoo.sh testing build is the real reviewer:** it logged ORM warnings a local run hides in the noise —
  a single compute method feeding both stored and screen-only fields, and two fields sharing a label on one model.
  Fixed in 19.0.3.2.0, and a registry scan (mixed store / compute_sudo, duplicate labels) is now part of the check
  before a deploy.
- **Odoo 19 traps met while building it:** `uom.uom` has no `category_id` any more (units hang in one tree, compare
  the root), `stock.move` has no `name` field, and SQL-view reports read the database, so a test must flush before
  it queries them.
