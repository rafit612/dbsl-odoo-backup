# New demo — Crescent Knit Apparel Ltd

A fresh database with a new company, demo master data and five worked orders. Each order shows one
situation from start to finish, with real challan numbers, bags, rolls and lots.

| | |
|---|---|
| Address | `http://localhost:8170` |
| Database | `garment_video` |
| Company | Crescent Knit Apparel Ltd |
| Module version | 19.0.3.48.0 |
| Admin login | `admin` / `admin` |
| Role logins (password `demo`) | `garment.user`, `garment.planner`, `garment.manager`, `garment.costing`, `garment.override` |

## Who is who

| Role | Name |
|---|---|
| Buyers | Nordic Apparel AB, Berlin Fashion GmbH, Tokyo Street Co, ABC USA |
| Yarn vendors (spinners) | Premier Yarn Traders, Al-Noor Spinning Mills |
| Knitters | Knit Line Mills, Prime Knitwear |
| Dye mills | ABC Dyeing, Coastal Dye House |

Four sample orders (S00001–S00004, references DEMO-PO-7000 to 7003) fill the dashboard at different
stages. The five scenarios below are separate.

**Open any of them:** Garments → Planning → Garment Plans → click the plan number. From the plan, the
**Transfers** and **Purchases** buttons and the **Yarn & Grey Fabric** tab lead to everything else.

---

## Scenario 1 — Complete flow: yarn in 2 parts, fabric back in 2 lots

**Nordic Apparel AB · S00005 · ref NA-PO-1001 · GP/2026/0005** · 600 Polo PS-101 Navy (S 150, M 300, L 150)

| Step | Record | Challan / lot | What happened |
|---|---|---|---|
| Yarn purchase | P00011 (Premier Yarn Traders) | — | Cotton 247.68 kg + Spandex 12.58 kg |
| Yarn delivery 1 | WH/IN/00011 | **71001** | 125 kg cotton + all spandex → 8 bags |
| Yarn to knitter 1 | WH/RES/00007 | **71001** (same number) | Allotment GYA/2026/0005, 8 bags |
| Yarn delivery 2 | WH/IN/00012 | **71002** | The rest of the cotton → bags 006–010 |
| Yarn to knitter 2 | WH/RES/00008, WH/RES/00009 | **71002** | Allotment GYA/2026/0006, 5 bags |
| Knitting order | P00012 (Knit Line Mills) | — | Grey Pique 249.47 kg |
| Fabric back 1 | WH/IN/00013 | **20501**, lot **KLM-2001** | 120 kg → rolls 001–006 |
| Fabric back 2 | WH/IN/00014 | **20502**, lot **KLM-2002** | 129.47 kg → rolls 007–013 |

**Result:** yarn sent 261.26 kg, fabric received 249.47 kg, **balance 0**. 13 bags, 13 rolls.
T&A: Yarn Procurement 13–16 Oct, Knitting 17–30 Oct (taken from the dates typed on GFP/2026/0005).

**Show:** GFP/2026/0005 → **Challans** tab; GP/2026/0005 → **Yarn Allotted to Knitter**;
Garments → Knitting → Fabric Roll Register.

---

## Scenario 2 — Order increased after everything was done: only the extra

**Berlin Fashion GmbH · S00006 · ref BF-TS-552 · GP/2026/0007 (revision 1)** · T-shirt TS-202, Black M 200,
White M **200 → 350**

| Step | Record | Challan |
|---|---|---|
| First yarn purchase | P00013 — 91.06 kg | 71101 (WH/IN/00015) |
| First knitting order | P00014 — 86.96 kg | fabric back 20601 (WH/IN/00016) |
| Buyer raises White M to 350 → **Create New Revision** | GP/2026/0007 | |
| **Buy Extra Yarn** | P00015 — **34.15 kg only** | 71102 (WH/IN/00017) |
| **Knit Extra Fabric** | P00016 — **32.61 kg only** | fabric back 20602 (WH/IN/00018) |
| Extra yarn to the knitter | WH/RES/00011 | **71102** |

**Result:** P00013 and P00014 were never changed. Two allotments (GYA/2026/0007 and 0008) both show on
the revised plan. Balance 0.

**Show:** GP/2026/0007 chatter (what changed); **Purchases** button (4 orders); GFP/2026/0006 → Yarn
Lines → *Ordered* and *Still to Order*.

---

## Scenario 3 — Colour added and another cut, after yarn arrived (second spinner and knitter)

**Tokyo Street Co · S00007 · ref TS-PL-77 · GP/2026/0009 (revision 1)** · Polo: Navy M 200, Black L
**150 → 100**, **White M 200 added**

| Step | Record |
|---|---|
| First yarn purchase | P00017 (Al-Noor Spinning Mills) — received on challan **AN-3301** (WH/IN/00019), 8 bags |
| Revision (one colour cut, one added) | Fabric need now 210.87 kg |
| **Buy Extra Yarn** | P00018 (Al-Noor) — 61.64 kg, still to arrive (WH/IN/00020) |
| Knitter | Prime Knitwear (knitting not started yet) |

**Show:** the revision note in the chatter; the extra PO; WH/IN/00020 waiting with a blank challan.

---

## Scenario 4 — In progress (good for a live demo)

**ABC USA · S00011 · ref ABC-TS-9001 · GP/2026/0013** · T-shirt TS-202: Navy L 200, Red L 150

| Done so far | Record | Challan / lot |
|---|---|---|
| Half the yarn arrived | WH/IN/00022 — 43.83 kg cotton, 2 bags | **71201** |
| Sent to the knitter | WH/RES/00012, allotment GYA/2026/0009 | **71201** |
| First fabric back | WH/IN/00024 — 40 kg, 2 rolls | **20701**, lot **KLM-2201** |

| Still open — do it live | Record |
|---|---|
| Rest of the yarn (43.83 kg) | **WH/IN/00023** — type the quantity, Challan No. (e.g. 71202), Validate, Register Yarn Bags |
| Send it to the knitter | Allocate Yarn on GFP/2026/0011 → the allotment fills *Delivery to Knitter* with **WH/RES/00013**; shows Required / Already Issued / Remaining |
| Rest of the fabric (43.71 kg) | **WH/IN/00025** — Challan No. (e.g. 20702), **Lot No.** (e.g. KLM-2202), Validate, Register Fabric Rolls (numbers carry on from 003) |

---

## Scenario 5 — Ready to start live from the first delivery

**Berlin Fashion GmbH · S00009 · ref BF-PL-610 · GP/2026/0011** · 480 Polo Black (S 120, M 240, L 120)

| | |
|---|---|
| Yarn purchase | **P00022** — Cotton 198.55 kg, Spandex 10.46 kg (P00019 is cancelled; ignore it) |
| Waiting receipt | **WH/IN/00026** |
| Dates on GFP/2026/0009 | Yarn 14–17 Oct, Knitting 18–31 Oct, already in the yarn lines and T&A |

**Start live:** open WH/IN/00026 → type part of the cotton → Challan No. → Validate → **Create Backorder**
→ Register Yarn Bags. Then follow the steps in the video script.

---

## What the scenarios checked

- Bags and rolls only for what arrived, numbers carrying on across challans and across revisions.
- The same challan number following the yarn from the spinner to the knitter.
- Challan No. and Date locked once a transfer is Done.
- A revision buys only the extra yarn and knits only the extra fabric; earlier orders untouched.
- Yarn allotments and rolls stay visible on the revised plan.
- Yarn and knitting dates flow to the yarn lines and to T&A, and stay after a revision.
- Yarn bought for one order is not counted as free stock for another.
