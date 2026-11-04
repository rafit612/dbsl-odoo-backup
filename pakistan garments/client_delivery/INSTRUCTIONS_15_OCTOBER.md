# Garment Planning — your points of 15 October

Version **19.0.3.59.0**. After it reaches your server, open **Apps → Garment Planning → Upgrade**. A push
alone does not apply the changes.

This guide answers the three points from your voice notes and screenshot of 15 October: what you saw,
why, what changed, and how to check it.

| # | Your point | In short |
|---|---|---|
| 1 | "I am admin, I updated the quantity but there is no revision button" | The button is for the **Planning Manager** role. Give your user that role |
| 2 | "With several vendors, the yarn line does not show it, only the Purchase Orders tab" | New column **Bought From** on the yarn lines |
| 3 | "Whatever additional yarn we add, the RFQ button comes on" | Yes. The kilos to order for an added yarn were wrong. **Fixed** |

---

## 1. Create New Revision is not shown

**What you saw.** After changing quantities on sales order S00002, the yellow bar said *"This order no
longer matches its garment plan. Press Create New Revision"*, but there was no such button.

**Why.** The yellow bar is shown to everyone. The **Create New Revision** button is shown only to users
with the role **Garments Planning: Planning Manager**, because a revision replaces the plan of a running
order. The user you were logged in with does not have that role.

**What to do**

1. **Settings → Users & Companies → Users** → open your user.
2. Find **Garments Planning** and choose **Planning Manager**.
3. **Save**, then go back to the sales order and press **F5** (refresh).
4. **Create New Revision** is now at the top, next to Create Invoice.

**What changed.** For a user without the role, the yellow bar now also says: *"Only a Garments
Planning: Planning Manager has this button: ask one, or ask your administrator to give you that role."*

Give the Planning Manager role only to people allowed to re-plan an order and to correct a challan.

---

## 2. Seeing every vendor of a yarn

**What you saw.** After buying one yarn from two spinners, the yarn line still showed one vendor. The
split was only visible in the **Purchase Orders** tab.

**How it works.** The **Vendor** column of a yarn line is the vendor for the *next* purchase of that
yarn. The quantities already include every vendor: **Ordered** adds them together and **Still to Order**
is what is left.

**What changed.** A new column, **Bought From**, lists every vendor the yarn is on order from, with its
kilos:

| Yarn | Vendor | Bought From | Ordered | Still to Order |
|---|---|---|---|---|
| Cotton 30/1 Combed | Premier Yarn Traders | Premier Yarn Traders 82.73 · Gul Ahmed Spinning 82.73 | 165.46 | 0.00 |

If you do not see the column, click the small icon at the right end of the column titles and tick
**Bought From**.

**Remember.** **Buy Extra Yarn** sends the extra to the vendor in the **Vendor** column. To give the extra
to another spinner, or split it, press **Buy from Several Vendors** instead.

---

## 3. Adding a yarn by hand

**What you saw.** When you add a yarn on the **Yarn Lines** (Add a line), **Create RFQs** comes on for
it. That is correct.

**What was wrong.** For a yarn that is not in the fabric's yarn composition, the system did not order the
kilos you typed. It worked them out from **Share (%)**, which starts at 100% on a new line, so it could
ask for about half of all the yarn of the plan. It also changed the other yarns' figures. And **Recalculate
from Yarn Composition** removed the added yarn if it had not been bought yet.

**What changed**

| | Before | Now |
|---|---|---|
| Kilos to order for an added yarn | From Share %, too much | Exactly the **Required KG** you type |
| Other yarns of the plan | Their share was reduced | Not touched |
| Recalculate from Yarn Composition | Removed the added yarn | Keeps it |
| How to tell it apart | — | Column **Added Yarn** is ticked |

**How to add a yarn**

1. Open the **Yarn & Fabric Plan** → tab **Yarn Lines** → **Add a line**.
2. Choose the **Yarn**, type **KG/DZN** and **Qty DZN** (Required KG = KG/DZN × Qty DZN). Leave Share as it
   is: it is not used for an added yarn.
3. Choose the **Vendor** and **Save**. **Still to Order** shows the kilos you typed.
4. Press **Create RFQs**, or **Buy from Several Vendors** to choose or split the vendor.

If the yarn should always be part of this fabric, add it to the fabric's **Yarn Composition** instead
(Inventory → Products → the grey fabric → Garments tab) and press **Recalculate**. Then it is planned by
share like the other yarns.

---

## Test checklist

| # | Test | Expected |
|---|---|---|
| 1 | As a user **without** Planning Manager, change a sales order quantity | Yellow bar, no button, and the sentence *"Only a Garments Planning: Planning Manager has this button…"* |
| 2 | Give the user **Planning Manager**, refresh the order | **Create New Revision** is shown |
| 3 | Buy one yarn from two spinners (Buy from Several Vendors) | **Bought From** lists both, with their kilos |
| 4 | Add a yarn by hand: KG/DZN 0.1, Qty DZN 50 | Required KG 5.00, Still to Order 5.00, **Added Yarn** ticked |
| 5 | Check the other yarn lines after test 4 | Their Required KG and Still to Order are unchanged |
| 6 | Press **Recalculate from Yarn Composition** | The added yarn is still there |
| 7 | Press **Create RFQs** | An RFQ for 5.00 kg of the added yarn |
