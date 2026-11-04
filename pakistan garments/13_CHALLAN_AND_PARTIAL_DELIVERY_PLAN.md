# 13 — Challan, partial deliveries and actual-versus-plan

Plan for the client's six update requirements (8 October 2026), raised after testing
GP/2026/0080–0082 on the Odoo.sh `testing` build.

**Status: D1 and D3 answered (9 October 2026). Phases A and B are built (19.0.3.29.0). D2 and the
challan-flow nuance D1a (§4) are still open; D1a was built on the stated assumption and is cheap to
reverse, D2 still blocks phases C–E.**

---

## 1. What the six requirements actually are

Read together, five of the six are one idea wearing different hats:

> **A delivery is a physical event with a paper number. Yarn arrives in several lots, goes to the
> knitter in several lots, and comes back as fabric in several lots. Every one of those events has a
> challan, and everything counted — bags, rolls, kilos — belongs to one of them.**

Today the module models the **plan** (what the order needs) and the **total** (what has arrived so
far). It does not model the **individual delivery** in between. That missing middle layer is what
requirements 3, 4, 5 and 6 are all asking for.

| Req | In the client's words | Underneath |
|---|---|---|
| 1 | Revision must recalculate the yarn requirement | Defect, independent of the rest |
| 2 | Actual Fabric Received should fill itself | Actuals must come from the receipt, not typing |
| 3 | Challan # on receipts, knitter deliveries, allocation, reports | **The missing delivery layer** |
| 4 | Register bags for what was *actually* received, tie to challan; issue bags to knitter | Same layer, yarn side |
| 5 | Yarn sent vs fabric received, roll-wise, balance per fabric | Same layer, fabric side |
| 6 | Everything partial, both directions, rolls come lot-wise | Same layer, stated generally |

So: **fix 1 on its own, then build the delivery layer once and let 3, 4, 5, 6 fall out of it.**

---

## 2. Current state — verified, not assumed

Checked in code and reproduced on `garment_demo`.

### Already works
- `garment.fabric.plan` computes **`qty_sent` / `qty_expected` / `qty_received` / `qty_balance`**
  from real stock moves (`_compute_tracking`). Requirement 5's headline figures exist — the client
  was looking at the **Allocation** screen, where they do not.
- `garment.yarn.bag` and `garment.fabric.roll` both already carry **`picking_id`**, `lot_id`,
  `vendor_id`, `receipt_date`. The hook for "which delivery did this come on" is in place, unused.
- `garment.yarn.bag.state` already has **received / issued / returned**. The vocabulary for issuing
  bags exists; nothing sets it.
- Roll register is already driven by `qty_received` (falling back to expected, then requirement).
- Partial receipts already work as stock: Odoo backorders each partial delivery.

### Missing
| # | Gap | Evidence |
|---|---|---|
| 1 | Revision does not recalculate | 1,000 → 1,100 pcs; fabric plan stayed at 83.33 dzn / 67.23 kg |
| 1 | `Recalculate from Yarn Composition` cannot fix it | skips any line with `purchase_line_ids` |
| 1 | `Generate Stage Plans` duplicates | produced a **second** fabric plan on the revision |
| 2 | `actual_output_kg` is hand-typed | plain `fields.Float`, nothing reads the receipt |
| 3 | No challan anywhere | no such field on `stock.picking`, bag, roll or allocation |
| 4 | Bags generated from the **plan** | `action_generate_bag_register` loops `line.bags` (planned count), not what arrived |
| 4 | Bags cannot be issued | no action, no link to the outgoing transfer |
| 5 | No per-fabric, per-delivery balance | balance is one cumulative figure on the plan |
| 6 | No per-delivery record | nothing between "the plan" and "the total" |

---

## 3. The design

### 3.1 Challan — a field on the transfer, not a new document

**Recommendation: `garment_challan_no` on `stock.picking`, plus a Challan Register screen and smart
buttons — not a separate `garment.challan` model.**

Reasoning:
- One challan accompanies one physical movement, and one physical movement is already one transfer.
  Partial deliveries already split into separate transfers (backorders), so each naturally gets its
  own challan with no extra work.
- A separate model would have to carry its own product/quantity/lot lines, duplicating what the
  transfer already holds. That breaks the project's first non-negotiable (*never store a quantity a
  standard document already holds*) and creates two numbers that can disagree about what arrived.
- The client's actual ask — *"we can see the challan numbers, what is connected to this challan,
  smart buttons"* — is fully satisfied by the transfer form carrying the number plus smart buttons
  to Bags, Rolls, Plan and Allocation, and a register listing every garment transfer by challan.

The one case this does **not** cover: a single challan spanning two separate transfers. If that
happens in their factory, a separate model becomes necessary — **decision D1 in §4**.

Where the number appears:
- Yarn receipt from the spinner (incoming) — the **vendor's** challan number
- Yarn delivery to the knitter (outgoing) — **our** challan number
- Fabric receipt from the knitter (incoming) — the **knitter's** challan number
- Shown on the Garment Plan, the Yarn & Fabric Plan, the Allocation, the bag and roll registers, and
  on the PDFs

### 3.2 Bags follow the delivery (req 4)
- `action_generate_bag_register` changes from "one row per planned bag" to **"one row per bag on
  this receipt"**, taking the received quantity of that specific transfer.
- Each bag stamps `picking_id` and the challan number.
- New **Issue Bags to Knitter**: pick bags in store, they move to `issued`, stamped with the
  outgoing transfer and its challan. The allocation then shows *which* bags went, not only kilos.
- The yarn line keeps its planned bag count as the expectation to compare against.

### 3.3 Fabric comes back the same way (req 5, 6)
- Roll register generated **per receipt**, not cumulatively: register only the rolls on that challan.
- Rolls stamp `picking_id`, challan and `lot_id` — the client's *"lot wise with a lot number on it"*.
- Per-fabric balance: `ordered − Σ received` per grey fabric, already computable from the existing
  `_compute_tracking`, surfaced per fabric rather than per plan when a plan has several fabrics.

### 3.4 Actual fabric fills itself (req 2)
`actual_output_kg` on the allocation line becomes **computed from the knitter's grey-fabric
receipts, with manual override** (`compute=…, store=True, readonly=False`), so:
- receiving fabric updates the allocation with no typing,
- a supervisor can still correct it, and the correction sticks.

Mapping receipts to allocations when a fabric plan has several allocations: **decision D2 in §4**.

### 3.5 Revision recalculation (req 1)
- On `action_replan`, carried-over stage plans **re-sync to the new quantity**: recompute
  `fabric_requirement_kg`, and `qty_dozen` / `kg_per_dozen` on every yarn line — including lines
  already tied to a purchase order, because the *requirement* changing is not the same as the
  *purchase* changing.
- Purchase orders are never touched. The extra to buy appears through `Check Stock` as it does now.
- `action_generate_stage_plans` updates the existing stage plan for a grey fabric instead of
  creating a second one.
- Correct point 8 of the answered questionnaire, which currently gives the wrong advice.

---

## 4. Decisions needed before coding

**D1 — Can one challan cover two transfers? — ANSWERED: no.**
Challan is a field on the transfer, as recommended. Entered **manually**, and **unique**.

**D1a — new, raised by the answer.** The client also said *"when sending to the knitter, that
challan number will be there"*. One challan per transfer and a unique number mean the outgoing
delivery cannot carry the receipt's number as its own, so the receipt's challan must appear on the
knitter delivery as a **reference to where the yarn came from**, beside that delivery's own number:

| Transfer | Its own challan | Source challan |
|---|---|---|
| Yarn receipt from spinner | spinner's number (manual) | — |
| Yarn delivery to knitter | our number (manual) | the yarn receipt's challan |
| Fabric receipt from knitter | knitter's number (manual) | the yarn delivery's challan |

That gives the full thread — spinner challan → our challan → knitter challan — without two documents
claiming one number. **Needs a yes from the client before phase B.**

**D2 — When one fabric plan has several yarn allocations, how is received fabric split between
them?** Options: (a) proportional to kilos issued, (b) oldest allocation first, (c) the user picks
the allocation on receipt. (c) is the most accurate and the most typing. **Still open.**

**D3 — How unique must a challan number be? — ANSWERED: unique.**
Taken as unique per company, as a hard block, across both directions, since the client said the
number is theirs to assign and will not repeat. Open point: a *spinner's* challan number is the
spinner's, not ours, so two spinners could legitimately send the same number — if that happens in
practice the scope narrows to company + partner.

Also still open from the earlier questionnaire, and blocking the shortage automation:
**top up the same plan, or open a new one?** (points 10, 11, 12, 14).

---

## 5. Build order

Each phase ends with the full suite green and a fresh-install check.

| Phase | Work | Models / files |
|---|---|---|
| **A** ✅ | Revision recalculation + no duplicate stage plan + correct the answer doc | `garment_plan.py`, `garment_fabric_plan.py`, `garment_cutting_plan.py`, `tools/build_questionnaire_answers.py` |
| **B** ✅ | Challan number on transfers, register screen, smart buttons | `standard_documents.py`, `garment_yarn.py`, views (PDFs still to do) |
| **C** ✅ | Bags per receipt + issue bags to knitter | `garment_yarn.py`, `garment_fabric_plan.py`, views |
| **D** ✅ | Rolls per receipt, lot-wise, per-fabric balance | `garment_roll.py`, `garment_fabric_plan.py` |
| **E** ✅ | Actual fabric computed from receipts (D2 applied) | `garment_yarn.py` |
| **F** ✅ | Partial-delivery review: sent vs received vs balance, both directions, on one screen | `garment_fabric_plan.py`, views, reports |

Phase A shipped in **19.0.3.28.0**, phase B in **19.0.3.29.0**. B is the spine for C, D and F.

### Phase A, as built
- `_garment_dyeing_line_values()` — one set of sizing rules, shared by first generation and re-sync,
  so a revision is sized exactly like a new order.
- `_garment_resync_stage_plans()` — re-sizes the dyeing lines, the fabric requirement, the yarn
  lines and the cutting lines to the revision's quantities. Called from `action_replan` and from a
  re-run of `action_generate_stage_plans`.
- `_garment_create_fabric_plans()` re-sizes an existing plan for a grey fabric instead of creating
  a second one.
- `action_generate_yarn_lines()` now **updates** a yarn line that is already on a purchase order
  instead of skipping it. The purchase order is untouched; the extra to buy surfaces through
  `Check Stock`.
- `garment.cutting.plan._garment_resync_lines()` re-points carried cutting lines at the revision's
  own order lines — without it `_garment_generate_lines` added a duplicate row per colour and size.
- Test: `test_a_revision_resizes_the_stage_plans_it_carries_over` — doubles the order after an RFQ
  exists, asserts the requirement doubles, one fabric plan and one set of cutting lines survive, the
  purchase order is unchanged, and a second Generate Stage Plans changes nothing.

### Tests to add
- Revision doubles the quantity → yarn requirement doubles; purchase orders untouched; one stage
  plan, not two.
- Two partial yarn receipts → two challans, bags split correctly between them, balance correct.
- Issue bags → state `issued`, linked to the outgoing transfer, allocation shows them.
- Two partial fabric returns → rolls registered per challan, per-fabric balance correct.
- Receiving fabric fills `actual_output_kg`; a manual correction survives the next receipt.
- Duplicate challan number behaves as D3 decides.

---

## 6. Risks

- **Challan on a transfer that Odoo splits.** Validating a partial transfer creates a backorder; the
  backorder must *not* inherit the challan number, or two deliveries claim one number. Must be
  covered by a test.
- **Computed `actual_output_kg` overwriting a correction.** `readonly=False` + `store=True` keeps a
  manual value until its dependencies change; the test above pins the behaviour.
- **Re-syncing a revision when yarn is already received.** Recomputing the requirement is safe;
  recomputing anything that would contradict a validated receipt is not. The re-sync touches the
  requirement only.
- **Bag renumbering.** Generating bags per receipt means bag numbers restart per challan or continue
  per plan — the register's unique constraint is `(fabric_plan, product, bag_no)`, so numbering must
  continue per plan, not per challan.

---

## 7. Phase B, as built (19.0.3.29.0)

Built on the **D1a assumption** — own challan per transfer, plus a reference back to the challan the
goods came in on. If the client wants one number literally repeated on two documents instead, the
uniqueness index is the only thing that has to change.

### On `stock.picking`
| Field | What it is |
|---|---|
| `garment_challan_no` | The number written on the paper this transfer travelled on. Manual. `copy=False`. |
| `garment_challan_date` | The date on the challan, which need not be the validation date. |
| `garment_source_picking_id` | The transfer these goods arrived on — set when sending yarn to a knitter. |
| `garment_source_challan_no` | That transfer's number, stored so it can be searched and printed. |

Uniqueness: `UniqueIndex(company_id, garment_challan_no) WHERE garment_challan_no IS NOT NULL AND
state != 'cancel'`. Cancelling a transfer frees its number again, so a typo does not burn a number
for good. Odoo turns the database refusal into the constraint's own wording at
`odoo/service/model.py:213`, so the storekeeper reads *"This challan number is already used on
another transfer"*, not a Postgres error — asserted in the test, not assumed.

**Backorders.** `_create_backorder_picking` copies the transfer
(`stock/models/stock_picking.py:1569`), so `copy=False` is what stops the second half of a partial
delivery claiming the first half's challan. This was listed as a risk in §6; it is now a test.

### Smart buttons — "what is connected to this challan"
On the transfer form, shown only when non-zero: **Yarn Bags**, **Fabric Rolls**, **Allocations**,
**Onward** (the transfers that draw on this challan). Counts come from one `_read_group` per model,
so the list view does not fire a query per row.

### Challan Register
*Garments → Planning → Challan Register* — every transfer that has a challan number. The search box
matches the transfer's own challan **or** its source challan, so one number finds both ends of the
thread. Challan columns are also added to the standard transfer list, optional so they can be hidden.

### On the allocation
`picking_id` (the delivery that physically carried the yarn), with `challan_no` and
`source_challan_no` related and stored. This is also the hook phase C needs for *Issue Bags to
Knitter*.

### Tests added
- a challan number is used once, and the storekeeper is told so in words
- a cancelled transfer frees its number
- a delivery carries its own challan and points back at the receipt; a transfer cannot be its own source
- a backorder does not inherit the challan number

### Still to do in B
PDF layouts: the challan number is not yet printed on the yarn, roll or allocation reports.

---

## 8. What the client's own workbook changed (9 October 2026)

`Ellesse JOB-24 Farhan (Autosaved).xlsx` — one live job, 191 rows, six registers. It settles D1a and
D3 and **contradicted two things I had already built**, both now corrected in 19.0.3.30.0.

### It settles D1a: the number repeats because it is the same delivery
The Knitting Status register's TRANSFER column reads **"Direct Knitting House"** on every row. The
yarn never reaches their own store — the spinner delivers straight to the knitter. So the spinner's
challan *is* the document that accompanies the yarn to the knitter, which is why the client said the
receive challan "will be there when sending to the knitter". It is one physical movement written into
two registers, not two movements.

Where they *did* issue their own gate pass the number is different and from their own series:
`466289`, `482`, `459012` against receive challans `1305209`, `1306322`, `1306824`. And every
**Dyed Lot Issue To CMT** challan is their own 8xxx series — `8428`, `8439`, `8446-48`, `8654`.

So: **their own outgoing numbers are a controlled unique series; incoming numbers are the
supplier's.** Both readings of D1a were half right, and the model needs no change for the direct
case — it is one receipt into the subcontractor's location.

### It broke my uniqueness rule — fixed
The yarn register has one spinner numbering challans **`2`, `CC 186`, `51`, `16`** (AA Grade) beside
another numbering them **`1356485`, `1369508`, `1373578`** (TATA) and a third on **`58312`, `58358`**
(Premium). A company-wide unique number would have **refused their real paperwork on day one.**

Uniqueness is now scoped to **(company, partner, challan no)**. It still catches the same supplier's
challan keyed in twice — the mistake that double-counts a delivery — without policing numbering that
is not ours. Two tests pin both halves.

### It broke `From Challan` being a single reference — fixed
Dyeing Status records the source as **`9938-39-40 / 13943`**: three knitter challans going to the dyer
as one lot. Also `9970-71-87 / 14120`, `10057-58-59 / 02694`, `9964-65-66 / 19719`. So the field is now
**Many2many** (`garment_source_picking_ids`), with the numbers concatenated into the stored
`garment_source_challan_no` so one search still finds either end of the thread.

Note `58312` also appears on two rows of the yarn register (20/S and 30/S P-12 H-Grey, same spinner,
same date). That is **one challan covering two yarn counts** — one transfer, two lines — so it needs
no change.

### D2 is answered, and differently from the three options I offered
The dyeing register does not allocate a receipt to an allocation at all. It reconciles
**per fabric type, per dyer**, in three blocks (M.R Industries, A.R, Al-Noor), each closing with
*Required W.T / Receive W.T / Balance W.T* across the columns **G.Fabric · 2X1 RIB · S/J · Dori**.
The unit of reconciliation is the **fabric**, not the allocation. Phase E should follow that: fill
`actual_output_kg` from receipts matched on **grey fabric and knitter**, splitting proportionally only
when one knitter has two open allocations for the same fabric.

### Things in the workbook the module does not have yet
| What | Evidence | Size |
|---|---|---|
| **Bags as a unit of account, fractional** | Required 717.85 *bags*; receipts of 30.7, 71.16, 19.83, 67.52 bags. Polyester is in kg instead. | Medium — the register is per physical bag today, not a bag *quantity* per challan |
| **Yarn moved between jobs** | "90 PLUS RECEIVE THIS BAGS USE IN FILA ORDER"; "12-BAGS USE IN DIESEL ORDER JOB-20 FOR COLLAR/CUFF"; "5 BAGS ISSUE RAYAN THREAD FOR DORI" | **This is the real answer to the open shortage question (points 10–14): surplus goes to another job.** Today it is a free-text remark |
| **Transfer mode** | TRANSFER = "Direct Knitting House" vs via store | Small, but it decides whether a second challan exists at all |
| **Reprocess lots** | *Reprocess Lot's Issue & Receive Status*: `8406 / 02670`, `5\9 / RP-61\26` — a failed lot re-dyed | Medium; today a rejection decision has no re-dye loop |
| **Dori as a fabric** | A fourth fabric column throughout, issued in **bundles** ("Issue 135-Bundle", "280-Bundel"), ~47-50% wastage | Small as a fabric, but the bundle unit is new |
| **Printing as a separate send-out** | Cutting/Print Status: *Issue Print / REC. Print / Balance* per colour | Covered by the embroidery/printing stage — worth confirming it matches |
| **Several styles per job** | JOB-24 = `SOP23628S / Sweat Shirt` **and** `SHB23240S / Jogger`, 3 colours each, 28,040 pcs per colour | Already supported |
| **Wastage % as the headline number** | Every dyeing row carries it; it sits at 4–6%, and the rows showing `1` (100%) are simply not yet received | Worth surfacing as a KPI, and worth not showing 100% for "not yet received" |

---

## 9. Phases C–F, as built (19.0.3.31.0)

### C — bags for what actually arrived (requirement 4)
`stock.picking.action_garment_register_bags()` — a button on a validated receipt, which is where the
storekeeper already is. It reads the **done moves** of that transfer, so it registers that delivery
and nothing else; the backorder registers the rest under its own challan. Each bag is stamped with
the challan, the challan date, the spinner and the stock lot.

Bag numbers come from `_garment_next_bag_number()`, which continues per plan and yarn rather than
restarting per challan — the register's key is (plan, yarn, bag no), and a bag number has to mean one
physical bag for the life of the order. This was listed as a risk in §6; it is now a test.

The plan's original **Bag Register** button is kept for the case where the paperwork arrives before
the goods, but it is no longer the only way in.

**Issue to knitter:** `garment.yarn.bag.allocation_id`, plus **Select Bags** on the allocation. The
storekeeper ticks real bags instead of retyping kilos; issuing the allocation sends them out with it.
A bag cannot go out on two allocations, and **Take Back** undoes a mis-tick.

### D — rolls per receipt, lot-wise (requirements 5, 6)
`garment.fabric.roll._garment_register_receipt()` and
`stock.picking.action_garment_register_rolls()`. One set of rolls per challan, sized from that
transfer's quantity, each carrying its lot. `_garment_receipt_stage_record()` finds whether the fabric
belongs to a yarn & fabric plan (grey) or a dyeing plan (dyed). Roll numbers continue per order, like
bag numbers.

### E — actual fabric fills itself (requirement 2)
`garment.yarn.allocation.line.actual_output_kg` is now
`compute=… store=True readonly=False`, worked out as **the fabric that knitter sent back, shared over
the yarns in proportion to the kilos issued** — which is what D2 turned out to be.

Two details worth recording:
- **The dependencies are deliberately on stored fields** (`qty_received` on the purchase line, the
  finished moves of an in-house knitting order). `qty_received` on the plan and `qty_produced` on the
  manufacturing order are **not** stored, so depending on them would have left the field quietly never
  recomputing — the exact fault that requirement 1 was.
- **A test caught a real defect here.** The first version credited any allocation on the plan with the
  receipt, so a second knitter's allocation claimed the whole delivery. Fabric is now attributed only
  to the plan's own knitter.

### F — both directions on one screen (requirement 6)
`garment.fabric.plan.challan_picking_ids` gathers every transfer of the plan — yarn in, yarn to the
knitter, fabric back — into a **Challans** tab, under the sent / expected / received / balance
figures. A part-delivered plan shows every part.

### Requirement-by-requirement
| # | What the client asked | Where it is |
|---|---|---|
| 1 | Revision must recalculate the yarn requirement | Create New Revision, automatic (phase A) |
| 2 | Actual Fabric Received should fill itself | Allocation line, computed from the knitter's receipts |
| 3 | Challan # on receipts, knitter deliveries, allocation, reports | `stock.picking`, Challan Register, 3 PDFs |
| 4 | Register bags for what was actually received, tie to challan; issue bags to knitter | Register Yarn Bags on the receipt; Select Bags on the allocation |
| 5 | Yarn sent vs fabric received, roll-wise, balance per fabric | Register Fabric Rolls; Challans tab |
| 6 | Everything partial, both directions, rolls lot-wise | Backorders each carry their own challan; registers follow the delivery |

---

## 10. The workbook items, also built (19.0.3.33.0)

Asked for on 9 October 2026 ("client ja chay, ta sob"). These came from §8, not from the six
requirements.

| From the workbook | Built as |
|---|---|
| Required / received / balance in **bags and kilos** (`717.85` bags; receipts of `30.7`, `71.16`) | `basis`, `received_bags`, `balance_bags`, `balance_kg` on the yarn line. Bags are fractional on purpose: rounding a part-bag up hides a shortfall. Received bags come from the register when entered, else from kilos. |
| **Surplus yarn to another job** — *"90 PLUS RECEIVE THIS BAGS USE IN FILA ORDER"*, *"12-BAGS USE IN DIESEL ORDER JOB-20"* | `garment.yarn.reassignment` (GYX): source plan, target order, reason, kilos and bags, optional bags. Posts to both orders' chatters. **Refuses to give away yarn the order still needs** — otherwise the shortage surfaces later as a stalled knitter rather than as a decision. This is the long-open answer to points 10–14. |
| **Transfer mode** — TRANSFER = *"Direct Knitting House"* on every row | `yarn_transfer_mode` on the fabric plan. *Direct* records that the spinner's challan travels to the knitter and no challan of ours exists, so nobody hunts for a gate pass that was never raised. |
| **Reprocess lots** — *Reprocess Lot's Issue & Receive Status*, `8406 / 02670`, `5\9 / RP-61\26` | Fields on `garment.rejection` under the existing `rework` decision: partner, challan, weight sent, **new lot ref**, weight returned, loss in kg and %. Constrained so more cannot come back than went out. |
| **Dori in bundles** — *"Issue 135-Bundle"*, *"280-Bundel"* | `garment_bundle_weight_kg` on the product; `bundles_sent` / `bundles_received` on the dyeing line. |
| **Wastage % read as a KPI**, with `1` (100%) against lots still out | `wastage_pct` on the dyeing line, and `reprocess_loss_pct` on a rework, both **blank until goods are received** — so the number only ever means what it says. |

7 further tests, all green.

### Still not built, and why
- **The workbook's own arithmetic** is not reproduced where it disagrees with itself (its 10/S summary
  reads REC 600 against delivery rows totalling 700). The module computes from documents, so it will
  not match a hand-typed summary line.
- **Printing as a separate send-out** (Cutting/Print Status' *Issue Print / REC. Print*) is already the
  embroidery/printing stage; worth walking through with the client rather than building twice.

---

## 11. Corrections after the client walked the demo (10 October 2026, 19.0.3.36.0 – 19.0.3.41.0)

**The challan rule, restated by the client and now built as stated.** *"Eikhane challan number ek thakbe,
no new challan number … ekta challan number to … asole challan number trace er jonno."* Yarn sent on to
the knitter carries **the same challan number it arrived on**. D1a in §4 guessed the opposite (own
number plus a reference) and §8 widened that to a list; both are withdrawn.

- `garment_source_picking_id` (Many2one, "From Receipt") replaces the Many2many. Picking it sets
  `garment_challan_no` to the receipt's number (stored compute, still typed by hand where there is no
  source). A correction on the receipt follows to the transfers sent on.
- Uniqueness stays per supplier but **skips transfers that carry a receipt onward** — they repeat the
  number on purpose, and one receipt may go to the knitter in several trips.
- The allotment's challan is the challan of the bags issued. `source_challan_no` is gone.
- 19.0.3.40.0 migration turns the old list into the single receipt and copies its number.

**Found while preparing the video — each one would have been met by the client:**

| Version | Defect | Fix |
|---|---|---|
| 3.36 | A revision said only "created"; nothing recorded what changed | chatter note: order lines, total, fabric, every yarn with bags |
| 3.37 | Cotton/spandex not visible on the Garment Plan, only total yarn | *Yarn needed for these fabrics* list on the plan tab |
| 3.38 | Each revision's chatter started empty — an increase looked overwritten by the next decrease | notes carried forward to every later revision, and posted on the sales order |
| 3.38 | No way to revise from the sales order, where the change is made | banner + **Create New Revision** on the order, shown only when order and plan differ |
| 3.39 | Every part-delivery after the first lost its garment plan (`copy=False` + backorder by copy) | backorder keeps the plan; migration repaired existing ones |
| 3.41 | **Standard Odoo drops the pending yarn transfer when fabric is part-received** and never orders the yarn for the still-open part of the subcontract order | `_garment_restore_subcontract_resupply`: procure what the open order still lacks, put the transfer on the plan |

The last one is the substantive one for requirement 6: yarn going out in parts while fabric is already
coming back is the normal case, and without it the storekeeper has yarn to send and no transfer.
