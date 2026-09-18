# Where the module stands — 18 September 2026

Module: `addons/dotbd_garment_planning` · version **19.0.3.19.0**

---

## 1. What I finished in this session

### v19.0.3.17.0 — Estimate Weights on the packing plan
Your screen had **Net KG 120.000 on every carton** (shipment total typed 12 times).
Net KG is the weight of the garments **inside one carton**: a polo of 0.20 kg × 50 pieces = **10.0 kg**,
gross 10.8 (net + 0.8 kg empty carton). 120 kg belongs in the footer only.

- New field **Weight per Garment (kg)** on the packing plan + header button **Estimate Weights**.
  Type 0.20 once, press the button, all 12 cartons fill.
- A carton you already weighed on the scale is never overwritten.
- Odoo keeps `weight` per **variant** (Black S, Black M …) — that is why one number on the plan is quicker
  than editing 6 products.

### v19.0.3.18.0 — purchases now cover what the BOMs ask
Your red **Not Available** lines on WH/RES/00019 and WH/RES/00020 were our bug, reproduced on a clean database:

| | before | now |
|---|---|---|
| Yarn ordered | 123.57 / 13.73 kg | **123.58 / 13.74 kg** |
| Grey fabric ordered | 130.43 kg | **130.44 kg** |
| Resupply reservation | −0.01 kg, *Not Available* | **fully available** |

Cause: a BOM stores component quantities at the unit's two decimals (94.7368 → 94.74 per 100 kg) and Odoo
rounds every exploded demand **up**; we bought the raw planning figure. The two BOM generators and the two
buyers now share one formula, so they cannot drift apart again.

**Verified:** 146 tests, 0 failed (including the new `test_purchases_cover_what_the_boms_ask`), and a full
from-scratch rebuild on an empty database — every resupply line reserves to `free 0.0`, tracking report done
at every stage, invoice 3,900.00.

**Docs regenerated:** Demonstration Guide (Step 25 + the changed figures), Live Build sheet, TODO,
version history, CLAUDE.md, Guide PDF + DOCX, Complete Documentation PDF.

---

## 2. What to do on your own build (GP/2026/0012)

That plan was built with the old code, so it still carries the 0.01 kg shortfall.

1. **WH/RES/00019** and **WH/RES/00020** → **Validate** → choose **No Backorder**.
   (These send yarn / grey fabric to the subcontractor; you never validated them, which is why the
   Subcontracting location was short.)
2. **WH/OUT/00027** → **Check Availability** → **Validate**.
3. Note: **Pieces 600 but Produced 1,200** — production was launched twice on this plan. For the client
   demonstration use a fresh plan, or that line will invite questions.

After you deploy 19.0.3.18.0, new plans will not show *Not Available* on a resupply again.

---

## 3. The dashboard work (ChatGPT) — **not finished**

Its own checklist `CHATGPT_TODO.md` has **3 of 10** items ticked. It stopped at the usage limit during the
last step it announced (checking the wider module after the restyle, and desktop/mobile widths).

**On disk already:**
- `models/garment_dashboard.py` + OWL client action `static/src/dashboard/` (js / xml / scss), in the manifest assets
- `report/garment_dashboard_report.py|.xml` (management PDF) + `reports.scss` print styling
- `tests/test_dashboard.py`, edits to `test_ui.py` and `test_reports.py`
- Restyling of **15 view files** and the menus
- Planning docs: `CHATGPT_PLAN.md`, `CHATGPT_UI_PLANNING.md`, `CHATGPT_TODO.md`, `CHATGPT_SKILLS.md`,
  `chatgpt/skills/garment-ui/SKILL.md`, `client_delivery/Management_Dashboard_Guide.md`

**Still open:** the six dashboard checks passed, but the **full suite and a from-scratch install were never
run against the restyled views** — and the restyle touched every stage screen, which is where a regression
would land. I am running the full suite now and will report the result.
