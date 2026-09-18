# 08 — Quotation (internal notes)

**Sendable quotation:** [client_delivery/Partner_Quotation.md](client_delivery/Partner_Quotation.md) (v2.1, 2026-09-15;
prices, hours and payment unchanged from v2.0). `client_delivery/Garments_Planning_Partner_Quotation.docx` is built by
`build_proposal.py` and still shows **v2.0** content: update the generator before sending the docx.
Scope document (no prices): `Garments_Planning_Solution_Document.docx`.

> **Sender (2026-09-15):** Rafiur Rahman Rafit, freelance Odoo developer, remote, solo delivery (+8801558255612,
> rafiurrahmanrafit@gmail.com). The quotation no longer claims a team (section 6 "Who delivers").
> **Before sending:** partner company name (currently "Mr. Bilal Shaikh"), payment channel (currently "to be
> agreed"), USD 12/hour rate and licence term. PDF: `client_delivery/Garments_Planning_Partner_Quotation.pdf`.

## Pricing decision (v2.0, 2026-09-14) — why it is cheap

- Buyer is a **middleman software company** used to **South Asian offshore Odoo rates**; he needs room
  to add his own margin before quoting the end client.
- v1 was 524 h × USD 20 = **USD 10,480** — too high for that market.
- v2 is **306 h × USD 12 = USD 3,672 → Complete USD 3,600**, **Essential USD 3,200** (272 h).
- Working assumption, not researched: experienced offshore Odoo teams in South Asia quote roughly
  USD 10–25/hour; a partner marking up 40–70% could resell Complete at ~USD 5,000–6,000. Verify before relying on it.
- Floor check (original team basis): 306 h fitted two developers for 4 weeks. Delivery is now **solo**; this is
  realistic only because the module is already built — the remaining work is adaptation, deployment and support.
  If the workshop answers force large formula changes, the 4-week date is the first thing at risk.

## How hours dropped from 524 to 306

| Cut | v1 h | v2 h | Why it is safe |
|---|---|---|---|
| Discovery workshop | 24 | 0 | Partner runs requirement calls; open points answered in writing; covered in coordination |
| Configuration phase | 32 | 20 | Automated in the install hook + import templates; client loads data |
| Plan core & stages | 332 | 206 | Experienced team, standard apps do stock/subcontracting/projects; no gold-plating |
| Reports | 60 | 44 | On-screen analysis views first; PDFs only in Complete |
| Testing & QA | 24 | 20 | Core-flow tests + install test; full suite only in Complete |
| Handover & training | 24 | 8 | Train the partner's team once; partner trains end users |
| UAT support | 24 | 16 | Partner does first-line support |
| Project management | 48 | 12 | Weekly demo call with partner only |

## Complete package breakdown

Client references: section and page of the client's file `Garments Manufactring Planning Module.docx` (map in 01 §0).

| # | Work package | Client spec | Weeks | Hours | USD |
|---|---|---|---|---|---|
| 0 | Module setup: install automation, security, Settings, templates | §38 p.26–27, §41 p.28–29 | 1 | 20 | 240 |
| 1 | Sales order, Garment Plan, order hub, draft MOs | §3–§5 p.2–5, §35 p.23, §39 p.27–28, §42 p.29–33 | 1 | 32 | 384 |
| 2 | Stage 1 — Yarn & grey fabric | §6–§11 p.5–9 | 1–2 | 36 | 432 |
| 3 | Stage 2 — Time & Action | §12–§15 p.9–11 | 2 | 20 | 240 |
| 4 | Stage 3 — Dyeing | §16–§21 p.12–15 | 2 | 30 | 360 |
| 5 | Stage 4 — Cutting | §22–§26 p.15–18 | 3 | 28 | 336 |
| 6 | Stage 5 — Final BOM, release, delivery control | §27–§30 p.18–20, §32–§34 p.21–22 | 3 | 40 | 480 |
| 7 | Reports — 8 analysis views | §36 p.23–25 | 3–4 | 24 | 288 |
| 8 | PDF layouts & BOM cost report | §31 p.20–21, §36 p.23–25 | 4 | 20 | 240 |
| 9 | Testing & fixes | §37 p.25–26 | 4 | 20 | 240 |
| 10 | Deployment & handover | — | 4 | 8 | 96 |
| 11 | Acceptance-test support | — | 5–8 | 16 | 192 |
| – | Coordination | — | 1–4 | 12 | 144 |
| | **Total** |  | | **306** | **3,672 → package 3,600** |

Essential: minus package 8 (20 h), testing 20 → 14 h, support 16 → 8 h = 272 h → USD 3,200.

## Payment

40% signing · 40% week-4 handover · 20% acceptance sign-off or 15 days after handover.
(Lower price → larger advance; no week-2 milestone.)

## Optional items (USD 12/hour)

Data migration 16 h / 192 · Quality worksheets 10 h / 120 · Excel reports 16 h / 192 ·
Support pool 30 h (3 months) / 360 · Change requests per estimate.

## As built vs quoted (2026-09-15)

The module was built before signature (presales prototype turned into the full module). Status against the quote:

| Quoted package | As built | Evidence |
|---|---|---|
| 0 Setup, roles, Settings, import templates | done; setup re-applied on upgrade | `test_install`, `test_import_templates` |
| 1 SO, plan, hub, draft MOs | done; hand-made POs with the order project also join the plan | `test_so_confirm` |
| 2–6 Stages 1–5, release, delivery control | done | `test_stages`, `test_final_bom_delivery`, `test_two_fabrics` |
| 7 Analysis views | done: 10 screen reports | `test_reports`, `test_ui` |
| 8 PDF layouts & BOM cost | done: 11 PDF layouts, multi-level cost structure | `test_ui` real PDFs |
| 9 Testing | full suite, 76 tests green | fresh `-i` |
| 10 Handover material | User Guide, HOW_TO_USE, FEATURES, deployment guide (12), 123 screenshots | `screenshots/README.md` |
| 11 UAT support, coordination | not started (after signature) | — |

**Delivered beyond the quoted scope (no price change):** demo data wizard; Receipt Quality Control option (AD-25);
backward T&A scheduling and delay alerts; re-plan revisions; delivery-control switch; button notifications;
client-spec traceability (§ + page) in every document; guide walkthrough on new data with screenshots.

**Open commercial decisions (user):**
- Keep USD 3,600 / 3,200 (value story: low risk, already running) or re-price now that the build is largely done.
- Whether to shorten the 4-week build promise; v2.1 keeps 4 weeks and uses them for workshop answers, client data,
  formula changes, deployment and handover.
- Still to fill before sending: our company/contact, partner company, payment channel, team-experience claim, licence term.

## Scope risks at this price

- Answers G-01…G-19 change calculations → any formula beyond the gross-up/consumption model is a change request.
  The quotation (§12 item 1) now names the contradicting client sections §7, §17, §24, §25.
- Partner must really handle end-user training and first-line support, or the 8 + 16 h run out.
- Report layout rounds limited to one revision per PDF in Complete.
