# Video scripts, part 2 — five short videos for the points of 14 October

On 14 October the client sent two videos and a list of points. These five videos answer them, in the
same style as part 1: **one short video per point, each sent with one screenshot and a one-line
message.** They use a new order, so they do not depend on the part 1 database.

**How to read a step:** the bold line is what you **do**. The blue line under it is what you **say** while
you do it, in a relaxed tutorial voice. Use your own words if they feel more natural; the meaning is what
matters. Where a step answers one of their points, it is marked **(answers P…)**.

| | |
|---|---|
| Videos | 5, about 2 to 4 minutes each (about 16 minutes in all) |
| Address | `http://localhost:8172` · login `admin` / `admin` |
| Second login (video 10 only) | `garment.user` / `demo`, in a private browser window |
| Database | `garment_video2` — company **Crescent Knit Apparel Ltd** |
| Order used | **S00013** — Berlin Fashion GmbH — 400 Polo Shirts, Black (ref BF-PL-2060) |
| Version shown | 19.0.3.57.0 (pushed to their test server branch) |

---

## The five videos

Record them **in this order**. Each one starts where the one before stopped.

| Video | What it shows | Answers |
|---|---|---|
| **9** One yarn from two spinners | Add a line works; a yarn appears once per plan; **Buy from Several Vendors** splits it | P1, P7 |
| **10** A wrong challan after Validate | The store cannot change it; a Planning Manager can, and the chatter keeps the old number | P2 |
| **11** Extra fabric without changing the sales order | Extra Fabric on the plan, the dashboard turns to Partially Completed, the extra yarn from the spinner you choose, Knit Extra Fabric | P5, P1, P3 |
| **12** Allocate Yarn from the Garment Plan | Yarn goes to the knitter from the plan, then the extra yarn goes the same way | P6 |
| **13** The sales order goes up | Completed changes back to Partially Completed by itself | P3 |

**Their points of 14 October, numbered as in these scripts**

| P | Their point (their words, shortened) |
|---|---|
| 1 | Create a PO for the same yarn with a different vendor. Buy Extra Yarn always makes the PO for the previous vendor and does not let us choose |
| 2 | The challan should be locked, but an admin should be able to correct a wrong one |
| 3 | When the sales order quantity goes up, the dashboard should go from Completed to Partially Completed |
| 4 | "Tracking is not updating yarn and fabric on 2nd revision" |
| 5 | Buy yarn directly for a production problem and issue it to the knitter, without changing the sales order |
| 6 | Extra yarn has no option to be issued from the "Yarn Allotted to Knitter" tab |
| 7 | Adding a new yarn line gives an RPC error |

P4 is not in a video. We could not see which screen they meant, so we ask them for a screenshot (see
the message at the end).

---

## Read this first

**Prepared for you**

| Prepared | Why |
|---|---|
| Quotation **S00013** saved as a draft: Berlin Fashion GmbH, Polo Shirt Black, S 100 / M 200 / L 100 | Video 9 starts by confirming it |
| Vendor **Gul Ahmed Spinning** created | The second spinner |
| Setting **Create RFQs on Yarn Plan Approval** switched on | Their server has it on: the RFQ is made when the plan is approved, so the video looks like their screen |
| Incoming quality checks switched off | So Validate does not stop for a quality form |

**Important change in this version: a purchase order from a plan stays an RFQ.** Until now every
purchase order made by the module was also confirmed at once, so a quantity could not be changed
without a return. Now it waits as an RFQ until you press **Confirm Order**. (Only if the setting
*Confirm Yarn Purchase Orders* is ticked are they confirmed at approval. Leave it unticked if you split
yarn between spinners.)

**If a number on screen is one higher than the script**, something else was created first. Carry on
with the number on screen.

---

## Every number on one page

| What | Number |
|---|---|
| Order | S00013 → plan **GP/2026/0014** → fabric plan **GFP/2026/0012**, Grey Pique **166.30 kg** |
| Yarn | Cotton 30/1 Combed **165.43 kg, 7 bags** · Spandex 40D **8.71 kg, 2 bags**, vendor Premier Yarn Traders |
| RFQ made on Approve | **P00023**, Premier: Cotton **165.46 → 82.73**, Spandex **8.72** |
| From Buy from Several Vendors | **P00024**, Gul Ahmed Spinning: Cotton **82.73** |
| Receipts | **WH/IN/00027** (Premier, challan typed 75010, corrected to **75001**, 6 bags) · **WH/IN/00028** (Gul Ahmed, challan **88001**, 4 bags) |
| Knitting | **P00025**, Knit Line Mills, **166.32 kg** |
| Extra fabric | **20 kg**, reason *Rejected lot* → requirement **166.30 → 186.30 kg** |
| Extra yarn | Cotton **19.89 kg** → **P00026** Gul Ahmed · Spandex **1.05 kg** → **P00027** Premier · receipts **WH/IN/00030**, **WH/IN/00031** |
| Extra knitting | **P00028**, **19.99 kg** |
| Allotment 1 | **GYA/2026/0010**, **WH/RES/00014**, 10 bags, **174.18 kg**, challan **90001** |
| Allotment 2 | **GYA/2026/0011**, **WH/RES/00015**, 2 bags, **20.94 kg**, challan **90002** |
| Order increase | Black M **200 → 250** → revision **GP/2026/0015**, fabric **206.96 kg**, Cotton **20.54 kg** and Spandex **1.08 kg** still to buy |

---

## Before you press record

1. Start the server for part 2 (it can run next to the part 1 server):

```
bash /home/odoo-dbsl/Downloads/odoo/pg-start.sh
cd /home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-19.0+e.20260626
../venv/bin/python -m odoo -c ../odoo.conf -d garment_video2 --db_port=5433 --db-filter="^garment_video2$" \
  --addons-path="/home/odoo-dbsl/Downloads/odoo/pakistan garments/addons,./odoo/addons" \
  --data-dir=../data-dir --http-port=8172
```

2. Browser: `http://localhost:8172` → `admin` / `admin` → **Ctrl + Shift + R** once.
3. Zoom 110%, close other tabs.

---

## VIDEO 9 — One yarn from two spinners (4 minutes)

| | |
|---|---|
| Answers | **P1** same yarn from a different vendor, **P7** Add a line |
| Screenshot to send with it | The **Buy Yarn from Several Vendors** window with the cotton row set to Gul Ahmed Spinning, 82.73 kg |
| Message to send with it | *Video 9: one yarn from two spinners. Lower the kilos on the first RFQ, then Buy from Several Vendors and choose the second spinner. Add a line works again.* |

**Intro — home screen**

> "Assalamu alaikum. These five videos answer the points from your last two videos. I am using a new
> order so everything is clean. This is video nine: one yarn from two spinners, and Add a line."

**1 · Confirm the order** — **Sales** → **S00013** (Berlin Fashion GmbH) → **Confirm** → **Garment
Plan** button → **GP/2026/0014**.

> "This is a new order, 400 black polo shirts for Berlin Fashion. I confirm it, and the garment plan is
> created by itself, GP/2026/0014."

**2 · Make the stage plans** — **Generate Stage Plans** → tab **Yarn & Grey Fabric** → click the row
**GFP/2026/0012** (it opens in a window, like on your screen). Grey Pique **166.30 kg**.

> "I generate the stage plans and open the yarn and fabric plan. We need 166 kilos of grey fabric."

**3 · Choose the knitter** — tick **Subcontract Knitting** → **Knitter**: **Knit Line Mills** → **Save**.

> "Knitted outside, by Knit Line Mills."

**4 · The yarn lines** — tab **Yarn Lines** → **Recalculate from Yarn Composition**. Cotton **165.43 kg,
7 bags**, Spandex **8.71 kg, 2 bags**, vendor **Premier Yarn Traders** on both.

> "Here is the yarn: 165 kilos of cotton, 7 bags, and 8 kilos of spandex. Both lines say Premier Yarn
> Traders."

**5 · Add a line (answers P7)** — press **Add a line** under the yarn lines. An empty row opens with no
error. Press the **bin icon** at the end of the row to remove it.

> "You got an error when you pressed Add a line. Look, now an empty row opens. You can add a yarn here
> that the composition does not have.
>
> But one thing, because in your video you tried to add the same cotton a second time, with the other
> vendor and half the kilos. That will not save: each yarn can be on a plan only once, otherwise the
> bags, the allotments and the stock check would be counted twice. The split between spinners is done
> when you buy, and I will show you that now. So I remove this row."

**6 · Approve** — **Check Stock** → **Submit** → **Approve**. Message: *RFQs created: P00023.*

> "Check stock: nothing is free, so we buy everything. Submit and approve. And like on your server, the
> RFQ is made by itself when I approve."

**7 · The RFQ** — **Purchases** (top right) → **P00023**: status **RFQ**, Cotton **165.46**, Spandex
**8.72**.

> "Here is P00023 to Premier, all the cotton and the spandex. And it says RFQ. It is not confirmed yet,
> so I can still change it."

**8 · Give Premier half (answers P1)** — on the cotton line change **Quantity 165.46 → 82.73** → **Save**.
Do **not** press Confirm Order yet.

> "We want half the cotton from Premier and half from Gul Ahmed. So on this RFQ I make the cotton half,
> 82.73, and save."

**9 · The plan shows what is left** — back to **GFP/2026/0012** → tab **Yarn Lines**: Cotton **Ordered
82.73**, **Still to Order 82.73** (red). A new button appears at the top: **Buy from Several Vendors**.

> "Back on the plan: ordered 82, still to order 82, in red. And a new button, Buy from Several Vendors."

**10 · Choose the second spinner (answers P1)** — **Buy from Several Vendors**. A window opens with one
row: **Cotton 30/1 Combed (GFP/2026/0012)**, **Premier Yarn Traders**, **82.73**. Click the vendor →
**Gul Ahmed Spinning** → **Create RFQs**. Message: *P00024 created.*

> "This window shows what is still to order, with its vendor. I change the vendor to Gul Ahmed Spinning
> and press Create RFQs.
>
> If you want three spinners, lower the kilos on this row, press Add a line, choose the same cotton
> again with another vendor, and type the rest. Each spinner gets its own RFQ."

**11 · Confirm both** — **Purchases** → **P00024**: Gul Ahmed Spinning, Cotton **82.73** → **Confirm
Order**. Then **P00023** → **Confirm Order**. Back on the plan: Cotton **Still to Order 0.00**.

> "Here is P00024 to Gul Ahmed, only the cotton. I confirm both orders, and still to order is zero. One
> yarn, two spinners, and the plan knows both."

**Outro — stop the recording after this**

> "So: after approval, lower the kilos on the RFQ, then Buy from Several Vendors for the rest. Next video:
> a wrong challan number."

---

## VIDEO 10 — A wrong challan after Validate (3 minutes)

| | |
|---|---|
| Answers | **P2** an admin should be able to correct a wrong challan |
| Screenshot to send with it | Receipt **WH/IN/00027**, Challan No. **75001**, with the chatter line **75010 → 75001** |
| Message to send with it | *Video 10: wrong challan after Validate. The store cannot change it; a Planning Manager can, and the chatter keeps the old number.* |

**Intro**

> "Video ten. You said the challan should be locked, but if someone types it wrong an admin must be able
> to correct it. Let me show you how it works now."

**1 · Receive the yarn** — **Purchases** → **P00023** → **Receive** → **WH/IN/00027**. Quantities: Cotton
**82.73**, Spandex **8.72** (leave them).

> "The yarn from Premier arrives, all of it. I open the receipt."

**2 · Type the challan wrong on purpose** — **Challan No.** **75010** (the paper says 75001) → **Challan
Date** **16 Oct 2026**.

> "The challan paper says 75001. But the storekeeper is in a hurry and types 75010. One digit wrong, like
> in your video."

**3 · Validate and register bags** — **Validate** → **Register Yarn Bags**. Message: *6 bags added for
challan 75010.*

> "He validates and registers the bags. Six bags, and all of them now carry the wrong number."

**4 · The store cannot change it (answers P2)** — open a **private browser window** → `http://localhost:8172`
→ log in **garment.user** / **demo** → **Inventory** → **Receipts** → **WH/IN/00027** → **Challan No.** is
grey. Close the private window.

> "Now I log in as the storekeeper in a private window. This is a normal garment user. Same receipt, and
> the challan number is grey. He cannot change it. Once the goods are in, nobody on the floor can change
> the paper trail."

**5 · The manager corrects it (answers P2)** — back in the **admin** window, on **WH/IN/00027** →
**Ctrl + Shift + R** → **Challan No.** **75010 → 75001** → **Save**.

> "Back to my window. I am a Garments Planning Manager, and for me the field is open. I type 75001 and
> save. In your company, give the Planning Manager role only to the people allowed to correct a challan."

**6 · The chatter keeps the old number** — scroll to the chatter: **Challan No. 75010 → 75001**, with the
name and time.

> "And in the chatter: Challan Number changed from 75010 to 75001, who did it and when. The correction
> is allowed, but it is never hidden."

**7 · The bags follow** — **Garments → Yarn → Yarn Bag Register** → search **75001**: the six bags show
challan **75001**.

> "And the six bags follow by themselves. They show 75001 too. Nothing else to correct."

**8 · The second receipt** — **Purchases** → **P00024** → **Receive** → **WH/IN/00028** → **Challan No.**
**88001** → **Challan Date** **17 Oct 2026** → **Validate** → **Register Yarn Bags**: *4 bags added for
challan 88001.*

> "And the cotton from Gul Ahmed comes on its own challan, 88001. Four bags. This time typed right."

**Outro — stop the recording after this**

> "So: the store cannot change a validated challan, a Planning Manager can, and the chatter shows the
> old number. Next video: extra yarn without changing the sales order."

---

## VIDEO 11 — Extra yarn without changing the sales order (4 minutes)

| | |
|---|---|
| Answers | **P5** yarn for a production problem without touching the sales order, **P1** the extra from another spinner, **P3** the dashboard |
| Screenshot to send with it | Garment Plan **GP/2026/0014** with the blue bars (cotton 19.89, spandex 1.05, fabric 19.99 kg) and the **Buy Extra Yarn** and **Buy from Several Vendors** buttons |
| Message to send with it | *Video 11: extra yarn without changing the sales order. Type Extra Fabric and the reason on the fabric plan; the plan works out the yarn. Buy Extra Yarn, or Buy from Several Vendors to choose the spinner.* |

**Intro**

> "Video eleven, your main point. Something goes wrong in production, a lot is rejected, and we need more
> yarn. The buyer did not order more, so the sales order must not change. Let me show you."

**1 · Start knitting** — **GFP/2026/0012** → **Generate Fabric BOM** → **Start Knitting** → **Purchases**
→ **P00025** → **Confirm Order**. Grey Pique **166.32 kg**.

> "First the normal work. All the yarn is in, so I start knitting. The knitter gets P00025, 166 kilos,
> and I confirm it."

**2 · The dashboard says Completed** — **Garments → Dashboard** → scroll down to **Order status board** →
row **GP/2026/0014** → column **Yarn**: **Completed**.

> "On the dashboard, in the order status board, the yarn for this order says Completed."

**3 · Add the extra (answers P5)** — back to **GFP/2026/0012** → **Extra Fabric**: **20** → **Reason for
Extra Fabric**: **Rejected lot** → **Save**. **Fabric Requirement** changes **166.30 → 186.30**.

> "Now the problem. A lot was rejected and the knitter must make 20 kilos more. Here on the plan there is
> Extra Fabric. I type 20 and the reason, rejected lot, and save. The sales order is not touched, it is
> still 400 pieces.
>
> Why do I type fabric and not yarn? Because the knitter makes fabric. From the 20 kilos the plan works
> out every yarn in the right share, cotton and spandex, and the extra knitting order too. You do not
> calculate anything yourself."

**4 · The yarn follows** — tab **Yarn Lines**: Cotton **185.33 kg**, Still to Order **19.89**; Spandex
**9.75 kg**, Still to Order **1.05**.

> "The yarn recalculates: 19.89 kilos more cotton and 1.05 of spandex, in red under Still to Order."

**5 · The dashboard changes (answers P3)** — **Garments → Dashboard** → **Order status board** → row
**GP/2026/0014** → **Yarn**: **Partially Completed**.

> "And on the dashboard, Completed changed to Partially Completed by itself, because the order needs yarn
> we have not bought. When the extra yarn is in, it goes back to Completed."

**6 · The plan tells you what to buy** — open **GP/2026/0014**. Blue bar: *This plan needs more yarn than
was bought* — Cotton **19.89 kg**, Spandex **1.05 kg**. Second bar: Grey Pique **19.99 kg** to knit. At
the top, **Yarn** shows **Partially Completed** in red.

> "On the garment plan, the blue bar says exactly what is missing. And here at the top, yarn is Partially
> Completed, in red."

**7 · Choose the spinner (answers P1)** — press **Buy from Several Vendors** (next to Buy Extra Yarn).
Rows: Cotton **19.89** Premier, Spandex **1.05** Premier → on the cotton row choose **Gul Ahmed
Spinning** → **Create RFQs**. Message: *P00026, P00027 created.*

> "You said Buy Extra Yarn always went to the old vendor and you could not choose. Buy Extra Yarn is the
> one click: it uses the vendor on each yarn line. When you want someone else, press Buy from Several
> Vendors. Here I give the extra cotton to Gul Ahmed and leave the spandex with Premier. Create RFQs."

**8 · Confirm them** — **Purchases**: **P00026** Gul Ahmed, Cotton **19.89** → **Confirm Order**;
**P00027** Premier, Spandex **1.05** → **Confirm Order**.

> "Two RFQs, one for each spinner, only the extra. The first orders are not changed. I confirm both."

**9 · Knit Extra Fabric** — **GFP/2026/0012** → **Knit Extra Fabric**. Message: *P00028 for the extra
19.99 kg only.* → **Purchases** → **P00028** → **Confirm Order**.

> "And the knitter: Knit Extra Fabric. P00028, 20 kilos, only the extra. The first knitting order stays
> 166. I confirm it, and that also makes the delivery that will take the extra yarn to the knitter."

**10 · The history** — **GFP/2026/0012** chatter: **Extra Fabric 0.00 → 20.00**, **Reason: Rejected lot**.

> "And the chatter keeps who added the 20 kilos, when, and why."

**Outro — stop the recording after this**

> "So, for a production problem: Extra Fabric and the reason, then Buy Extra Yarn or Buy from Several
> Vendors, then Knit Extra Fabric. The sales order is never touched. Next video: this yarn to the
> knitter, from the garment plan."

---

## VIDEO 12 — Allocate Yarn from the Garment Plan (4 minutes)

| | |
|---|---|
| Answers | **P6** extra yarn could not be issued from the Yarn Allotted to Knitter tab |
| Screenshot to send with it | Allotment **GYA/2026/0011**, tab **Yarn**: Cotton Required 185.35, Already Issued 165.46, Allocated 19.89, Remaining 0.00 |
| Message to send with it | *Video 12: Allocate Yarn is now on the Garment Plan, tab Yarn Allotted to Knitter. The second allotment takes only the extra yarn and has its own delivery.* |

**Intro**

> "Video twelve. You said there was no option to issue the extra yarn from the Yarn Allotted to Knitter
> tab of the garment plan. Now there is a button there. Let me use it twice: first the yarn we have, then
> the extra."

**1 · The new button (answers P6)** — **GP/2026/0014** → tab **Yarn Allotted to Knitter** → **Allocate
Yarn**. **GYA/2026/0010** opens, **Delivery to Knitter: WH/RES/00014**.

> "Garment plan, tab Yarn Allotted to Knitter, and here is the new button, Allocate Yarn. The allotment
> opens with the delivery to the knitter already filled."

**2 · Tick the bags** — tab **Yarn** (Required Cotton **185.35**, Spandex **9.77**) → **Select Bags** →
tick the top box (all **10** bags) → **Issue to this Allocation**. Message: *10 bags attached, 174.18 kg.*

> "I select the bags in the store, all ten, from Premier and from Gul Ahmed, and attach them."

**3 · What is still to come** — tab **Yarn**: Cotton **Allocated 165.46**, **Remaining 19.89**; Spandex
**8.72**, **Remaining 1.05**.

> "Remaining: 19.89 of cotton and 1.05 of spandex. That is the extra yarn we ordered in the last video.
> It has not arrived yet."

**4 · Issue and send** — **Issue to Knitter** → open **WH/RES/00014** → Quantities Cotton **165.46**,
Spandex **8.72** (leave them) → **Challan No.** **90001** → **Challan Date** **18 Oct 2026** →
**Validate**.

> "Issue to Knitter, and I open the delivery. The quantities are filled. This truck carries yarn from two
> receipts, so I do not pick From Receipt. I type our own delivery challan, 90001, and validate."

**5 · The extra yarn arrives** — **Purchases** → **P00026** → **Receive** → **WH/IN/00030** → Challan
**88002**, date **20 Oct** → **Validate** → **Register Yarn Bags** (*1 bag*). Then **P00027** →
**Receive** → **WH/IN/00031** → Challan **75002**, date **20 Oct** → **Validate** → **Register Yarn Bags**
(*1 bag*).

> "A few days later the extra yarn comes: one bag of cotton from Gul Ahmed and one of spandex from
> Premier. I receive them like any yarn, with their challans, and register the bags."

**6 · Allocate Yarn again (answers P6)** — **GP/2026/0014** → tab **Yarn Allotted to Knitter** →
**Allocate Yarn**. **GYA/2026/0011**, **Delivery to Knitter: WH/RES/00015**.

> "And now your exact question: the extra yarn to the knitter. Same tab, same button. A new allotment, and
> a new delivery, WH/RES/00015. That delivery belongs to the extra knitting order, P00028."

**7 · Only the extra** — tab **Yarn**: Cotton Required **185.35**, Already Issued **165.46**, Allocated
**19.89**, Remaining **0.00**; Spandex **9.77 / 8.72 / 1.05 / 0.00**.

> "It knows what already went, 165 kilos of cotton, so it allots only the 19.89 extra."

**8 · Tick the two bags and send** — **Select Bags** → tick **Cotton 30/1 Combed · 009** and **Spandex 40D
· 003** → **Issue to this Allocation** (*2 bags, 20.94 kg*) → **Issue to Knitter** → open **WH/RES/00015**
→ Cotton **19.89**, Spandex **1.05** → **Challan No.** **90002**, date **20 Oct** → **Validate**.

> "I tick the two new bags, issue, open the delivery, type the challan and validate. The extra yarn is at
> the knitter, on its own allotment and its own challan."

**9 · Back to Completed** — **Garments → Dashboard** → **Order status board** → **GP/2026/0014**: **Yarn:
Completed**. Then **GP/2026/0014** → tab **Yarn Allotted to Knitter**: **GYA/2026/0010** and
**GYA/2026/0011**.

> "On the dashboard, yarn is back to Completed. And on the garment plan both allotments are listed, the
> first trip and the extra. The sales order still says 400 pieces."

**Outro — stop the recording after this**

> "One more short video: what happens when the buyer really increases the order."

---

## VIDEO 13 — The sales order goes up (2 minutes)

| | |
|---|---|
| Answers | **P3** Completed must change to Partially Completed when the order quantity goes up |
| Screenshot to send with it | **Garments → Dashboard → Order status board**, row **GP/2026/0015**, Yarn **Partially Completed** |
| Message to send with it | *Video 13: the order goes up → Create New Revision → the dashboard shows Partially Completed until the extra yarn is bought and received.* |

**Intro**

> "Last video, your dashboard point exactly as you wrote it. Right now the yarn of this order is
> Completed. The buyer now wants 50 more pieces."

**1 · Show Completed** — **Garments → Dashboard** → **Order status board** → **GP/2026/0014**: **Yarn:
Completed**.

> "Here it is, Completed."

**2 · Increase the order** — **Sales** → **S00013** → line **Polo Shirt PS-101 (Black, M)**: **200 → 250**
→ **Save**. Yellow bar: *Black, M: 200 → 250 pcs · Total: 400 → 450 pcs.*

> "On the sales order, black medium goes from 200 to 250 and I save. The yellow bar says the order no
> longer matches its plan."

**3 · Create the revision** — **Create New Revision** → **Garment Plan** → **GP/2026/0015**. Blue bar:
Cotton **20.54 kg**, Spandex **1.08 kg**. At the top **Yarn: Partially Completed** (red).

> "Create New Revision. The new plan needs 20.54 kilos more cotton and about 1 kilo of spandex. And yarn
> says Partially Completed. Notice the 20 kilos of extra fabric from the rejected lot are kept, they are
> not lost in the revision."

**4 · The dashboard (answers P3)** — **Garments → Dashboard** → **Order status board** → **GP/2026/0015**:
**Yarn: Partially Completed**.

> "And on the dashboard, the order shows Partially Completed. It goes back to Completed once the extra
> yarn is bought and received, with Buy Extra Yarn or Buy from Several Vendors, like before."

**Outro — stop the recording after this**

> "That is every point from your videos. One point I could not see clearly, tracking on the second
> revision, so I will send you a message about it. Thank you."

---

## Questions and answers

| P | Their point | Answer | Video |
|---|---|---|---|
| 1 | Same yarn from a different vendor; Buy Extra Yarn always went to the previous vendor | **Buy from Several Vendors** (Yarn & Fabric Plan or Garment Plan): one row per yarn and vendor, one RFQ per vendor. If the RFQ was already made at approval, first lower its kilos. A yarn cannot be on a plan twice, so a second line for the same yarn is not the way. | 9, 11 |
| 2 | An admin should correct a wrong challan | A **Garments Planning: Planning Manager** can change Challan No. and Date on a done transfer; other users cannot. The chatter keeps the old value; the bags follow. | 10 |
| 3 | Dashboard Completed → Partially Completed | Yes, by itself, after a revision or after Extra Fabric, until the extra is bought and received. Dashboard → Order status board, and at the top of the Garment Plan. | 11, 13 |
| 4 | Tracking does not update on the 2nd revision | Not seen in the video. Ask for a screenshot and the order number. | — |
| 5 | Yarn for a production problem without changing the sales order | **Extra Fabric** + **Reason** on the Yarn & Fabric Plan; the plan works out the yarn. Then Buy Extra Yarn (or Buy from Several Vendors) and **Knit Extra Fabric**. | 11 |
| 6 | No option to issue extra yarn from the Yarn Allotted to Knitter tab | **Allocate Yarn** button on that tab. A second allotment takes only what has not been issued, on the extra knitting order's delivery. | 12 |
| 7 | Add a line gave an RPC error | Works in this version (checked from the pop-up window too). | 9 |

**Other questions they may ask**

| Question | Answer |
|---|---|
| Why are purchase orders RFQs now? | That is standard Odoo, and it is what lets you change kilos or split them before confirming. Press **Confirm Order** when the vendor agrees. |
| Can we split before any RFQ exists? | Yes: switch off *Create RFQs on Yarn Plan Approval* (Garments settings). After Approve, press **Buy from Several Vendors** and split there directly. |
| Can we buy more than the plan needs in Buy from Several Vendors? | No, it stops at what is still to order. To buy more, type Extra Fabric first, so the plan, the allotments and the knitter all know about it. |
| Who is a Planning Manager? | **Settings → Users** → the user → **Garments Planning: Planning Manager**. Give it only to people allowed to correct challans. |
| Cotton needs 8 bags but 9 cotton bags came in. Why? | Each spinner sends its own last part-bag. The kilos match; only the number of part-bags goes up. |
| Can Extra Fabric be lowered? | Yes. Yarn already bought is not cancelled; the plan shows less still to order. |
| We pushed the update but nothing changed. | Upgrade the module on the server too (Apps → the module → Upgrade). |

---

## If something goes wrong

| You see | Do |
|---|---|
| A number one higher than the script | Carry on with the number on screen. |
| No RFQ after Approve | The setting *Create RFQs on Yarn Plan Approval* is off. Press **Create RFQs**; the rest is the same. |
| **P00023** already says Purchase Order | *Confirm Yarn Purchase Orders* is ticked in the settings. Untick it and tell me. |
| **Buy from Several Vendors** not shown | Nothing is still to order. Lower the kilos on the RFQ first and save. |
| The Challan No. is still grey for admin | Press **Ctrl + Shift + R**. Admin must have **Garments Planning: Planning Manager**. |
| **Allocate Yarn** missing on the Garment Plan | The fabric plan is not approved yet. |
| **Delivery to Knitter** empty on the second allotment | **P00028** was not confirmed. Confirm it, then Allocate Yarn again. |
| **Knit Extra Fabric** not shown | Start Knitting was not pressed, or Extra Fabric was not saved. |
| "Quality checks" asked before Validate | Tell me, they were switched off for this database. |

---

## The message about P4

Send this after video 13:

> *About "tracking not updating yarn and fabric on 2nd revision": I could not see which screen you meant
> in the video. Can you send a screenshot of it, with the order number? Then I will check that exact
> one.*
