# Garment Planning — your points of 14 October

Version **19.0.3.57.0**. After it reaches your server, open **Apps → Garment Planning → Upgrade**. A push
alone does not apply the changes.

This guide takes each point from your videos of 14 October: what changed and how to do it, step by step.
Videos 9 to 13 show the same steps on a sample order.

---

## Before you start: purchase orders from a plan stay RFQs

Until now every purchase order created from a plan was also confirmed at once, so changing a quantity
afterwards created a return. Now each one stays an **RFQ** until you press **Confirm Order**, unless the
setting *Confirm Yarn Purchase Orders* below is ticked. Check it,
change it if needed, then confirm. Receipts appear only after Confirm Order.

Two settings decide when the RFQ is made (Garments settings):

| Setting | On | Off |
|---|---|---|
| Create RFQs on Yarn Plan Approval | The RFQ is made when the Yarn & Fabric Plan is approved | You press Create RFQs (or Buy from Several Vendors) yourself |
| Confirm Yarn Purchase Orders | The RFQ is confirmed at approval too | It waits as an RFQ. **Keep this off if you split yarn between spinners** |

---

## 1. The same yarn from two or more spinners

A yarn can be on a Yarn & Fabric Plan **only once**. A second line for the same yarn will not save,
because bags, allotments and the stock check would count it twice. The split is made when you buy, with
the new button **Buy from Several Vendors**.

Example: 165 kg of cotton, half from Premier Yarn Traders and half from Gul Ahmed Spinning.

**If the RFQ was made at approval** (setting on):

1. Open the RFQ (**Purchases** button on the Yarn & Fabric Plan). On the cotton line change **Quantity**
   to the first spinner's part, e.g. **165.46 → 82.73**. **Save.** Do not confirm yet.
2. Back on the Yarn & Fabric Plan, **Still to Order** shows **82.73** in red, and the button **Buy from
   Several Vendors** appears.
3. Press it. One row per yarn still to order, with its vendor and kilos. On the cotton row choose
   **Gul Ahmed Spinning**. Press **Create RFQs**.
4. Open both RFQs and press **Confirm Order**.

**If no RFQ exists yet** (setting off): after Approve press **Buy from Several Vendors** straight away.
Lower the kilos on the cotton row, press **Add a line**, choose the same cotton with the second spinner
and type the rest. Each spinner gets one RFQ.

The window will not buy more than is still to order. To buy more, use Extra Fabric (section 4).

---

## 2. Correcting a wrong challan after Validate

| Who | Can change Challan No. / Date on a Done receipt or delivery? |
|---|---|
| Garments Planning **User** or **Planner** | No, read-only once Done |
| Garments Planning **Planning Manager** | Yes |

1. Log in as a Planning Manager and open the Done receipt or delivery.
2. Change **Challan No.** (or **Challan Date**) and **Save**.
3. The chatter records old number → new number, who, and when.
4. The yarn bags of that receipt take the new number by themselves.

To give someone this right: **Settings → Users** → the user → **Garments Planning: Planning Manager**.
If the challan was left **empty** on validate, any user can type it once; after that it locks.

---

## 3. Dashboard: Completed becomes Partially Completed

**Garments → Dashboard → Order status board**, and at the top of each **Garment Plan**, the **Yarn** and
**Grey Fabric** status reads:

| Status | Meaning |
|---|---|
| Completed | Everything the plan needs is bought and received |
| Partially Completed | The plan now needs more than was bought: the sales order went up (after Create New Revision), or Extra Fabric was added |

It returns to Completed by itself once the extra is bought and received.

---

## 4. Extra yarn for a production problem, without changing the sales order

Example: a lot was rejected and the knitter must make 20 kg more fabric. The sales order stays as it is.

1. Open the **Yarn & Fabric Plan** (Garments → Yarn → Yarn & Fabric Plans, or from the Garment Plan).
2. Type **Extra Fabric**: **20**, and **Reason for Extra Fabric**: e.g. *Rejected lot*. **Save.**
   The Fabric Requirement goes up by 20 kg. The plan works out every yarn in its share, so you do not
   calculate the yarn yourself. **Still to Order** shows the extra yarn in red.
3. Open the **Garment Plan**. A blue bar lists the extra yarn and the extra fabric to knit.
4. Buy the extra yarn:
   - **Buy Extra Yarn**: one click, to the vendor on each yarn line; or
   - **Buy from Several Vendors**: choose the spinner, or split between spinners.
   Confirm the RFQs.
5. On the Yarn & Fabric Plan press **Knit Extra Fabric**. A knitting order for the extra fabric only.
   Confirm it. This also makes the delivery that takes the extra yarn to the knitter.

The chatter of the Yarn & Fabric Plan keeps who added the extra fabric, when, and why.

---

## 5. Allocating yarn (including extra yarn) from the Garment Plan

1. **Garment Plan** → tab **Yarn Allotted to Knitter** → **Allocate Yarn**.
   (If the order has more than one fabric, choose the fabric first.)
2. The allotment opens with **Delivery to Knitter** filled in.
3. **Select Bags** → tick the bags going on this truck → **Issue to this Allocation**.
4. **Issue to Knitter**, open the delivery, type the challan and **Validate**.

For the extra yarn: first receive it, and confirm the extra knitting order (Knit Extra Fabric). Then press
**Allocate Yarn** again. The new allotment shows **Already Issued** and allots only the rest, on its own
delivery.

---

## 6. Adding a yarn line

**Add a line** on the yarn lines opens an empty row without an error, also when the plan is opened in a
window from the Garment Plan. Use it for a yarn the composition does not have. To buy the same yarn from
another spinner, use section 1, not a second line.

---

## 7. Tracking on the second revision

We could not see from the video which screen did not update. Please send a screenshot of it, with the
order number, and we will check that exact case.

---

## Test checklist

| # | Test | Expected |
|---|---|---|
| 1 | Approve a Yarn & Fabric Plan | RFQ made and still an **RFQ** (setting on), not a purchase order |
| 2 | Add a line on the yarn lines, from the Garment Plan window | Empty row, no error |
| 3 | Add the same yarn a second time and save | Refused: each yarn appears once per plan |
| 4 | Lower the cotton on the RFQ, then Buy from Several Vendors with another spinner | Second RFQ for the rest only, to the spinner chosen |
| 5 | As a store user, open a Done receipt | Challan No. and Date are read-only |
| 6 | As a Planning Manager, change the challan of a Done receipt | Saved; chatter shows old → new; bags show the new number |
| 7 | Type Extra Fabric 20 with a reason | Requirement +20 kg; Still to Order in red; sales order unchanged |
| 8 | Dashboard → Order status board after test 7 | Yarn **Partially Completed** |
| 9 | Buy from Several Vendors on the Garment Plan, extra cotton to another spinner | One RFQ per spinner, extra only; earlier POs unchanged |
| 10 | Knit Extra Fabric | Knitting order for the extra only |
| 11 | Garment Plan → Yarn Allotted to Knitter → Allocate Yarn | Allotment with Delivery to Knitter filled |
| 12 | Receive the extra yarn, confirm the extra knitting, Allocate Yarn again | Already Issued shows the first trip; only the extra is allotted |
| 13 | Raise a sales order line, Create New Revision | Dashboard Yarn **Partially Completed** until the extra is bought and received |
