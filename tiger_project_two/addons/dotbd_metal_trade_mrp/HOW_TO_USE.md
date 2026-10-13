# Coil cutting on Manufacturing — how to use

Cutting is done with Odoo **Manufacturing**. A cutting order is a Manufacturing Order made easy: one coil in,
a table of what comes out. Work centres, work orders, time tracking and Shop Floor are Odoo's own.

## 1. Set up once (one click)

**Manufacturing → Configuration → Set Up Manufacturing for Cutting** (also **Metal Trade → Configuration**).
Optionally type the machine cost per hour, then **Set Up**. It prepares:

| What | Value |
|---|---|
| Settings | Work Orders, By-Products, Unlock Manufacturing Orders |
| Forms | Mother Coil, Leftover Coil, Coil, Piece, Length-wise Piece, Crate (missing ones are created) |
| Work centres | Slitting Line, Cut-to-Length Line, Packing / Crating |
| Kinds of cut | Mother Coil → Coils · Coil → Pieces · Coil → Length-wise Pieces · Pieces → Crate |
| Access | Manufacturing user for the people who cut coils in the old Factory |
| Menus | the old Factory menus are hidden (untick to keep them) |
| Shop Floor | installed when the database has Enterprise (untick to skip) |

Pressing it again only adds what is missing. Work centres (name, cost per hour) and kinds of cut
(**Configuration → Kinds of Cut**) can be changed afterwards.

## 2. Cut a coil

**Manufacturing → Operations → Cutting Orders → New** (also **Metal Trade → Inventory & Operations → Cutting Orders**).

1. **Kind of Cut** — e.g. *Mother Coil → Coils*. It sets the work centre and the usual forms.
2. **Input Lot** — scan or choose the coil's lot; the product, the store and the form come by themselves.
   The right side shows the free weight and how many coils / pieces that lot holds.
3. **What comes out** — one line per output: product (the same product is offered), form, number, weight.
   Typing the number offers the weight from the form's usual weight; type the real weight over it.
   Coils and pieces of the same product go on separate lines. Another product (a sheet size) is just another line.
4. **Wastage** — the kg lost, and where it goes: into the cost of the output, scrapped, or kept as a scrap product.
   **The whole coil is cut** makes everything the outputs do not weigh wastage.
5. **Cut Done.** Stock, lots, counts and cost are posted.

What you get: every output carries the **lot (Letter of Credit)** of the input coil; the cost of the coil plus the
machine time is shared **by weight**; the rest of the coil stays in stock and is counted as a **Leftover Coil**.
The **Cost** tab and the chatter show the figures.

## 3. When the floor works from Shop Floor or Work Orders

Press **Send to Machine** instead of Cut Done. The coil is reserved and the work order waits at its work centre
(**Shop Floor** on Enterprise, **Operations → Work Orders** otherwise). The worker starts and stops the timer there.
After the cut, correct the weights and numbers on the cutting order and press **Cut Done** — or close the production
from Shop Floor: the cutting order is posted from what is typed on it either way.

**Work Orders & Time** on the cutting order opens the standard Manufacturing Order.

## 4. Which Manufacturing settings to use

| Setting | Use | Why |
|---|---|---|
| Work Orders | yes (set by the setup) | work centres, Shop Floor |
| By-Products | yes (set by the setup) | one coil gives several products and scrap |
| Unlock Manufacturing Orders | yes (set by the setup) | the weight cut differs every time |
| Shop Floor, Timer | yes, on Enterprise | the workers' screen; time is costed |
| Barcode Scanner | later | coil labels already carry QR and Code128 |
| Quality | later | thickness / surface checks |
| Work Order Dependencies | no for now | only for several steps in one order |
| Subcontracting | no | unless cutting is sent outside |
| Allocation Report, Master Production Schedule | no | cutting is done to order |

## 5. Limits

- Bills of materials are not used for cutting: Odoo refuses a product made out of itself.
- Outputs tracked by serial number are not supported.
- The main product of an order (the input product when it is among the outputs) cannot be removed after
  *Send to Machine*: cancel and make a new order.
