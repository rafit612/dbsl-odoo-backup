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
| Work centres | Crane & Weighing Scale, Slitting Line, Piece Cutting Machine, Packing / Crating |
| Running costs | on every work centre: Labour, Machine, Electricity, Generator, Fuel, Water, Gas (type the per-hour amounts in the setup, or later) |
| Kinds of cut | see the table below — each with its steps |
| Standard sizes | three example sizes for the pieces; change them under **Configuration → Standard Sizes** |
| Access | Manufacturing user for the people who cut coils in the old Factory |
| Menus | the old Factory menus are hidden (untick to keep them) |
| Shop Floor | installed when the database has Enterprise (untick to skip) |

| Kind of cut | Steps (each is a work order at its work centre) | Special |
|---|---|---|
| Mother Coil → Pieces | Weigh the mother coil (crane scale) · Cut the pieces (piece cutting machine) | asks the scale weight; standard sizes |
| Mother Coil → Coils | Weigh the mother coil · Slit into coils (slitting line) · Weigh the coils and the leftover | asks the scale weight; the rest becomes a Leftover Coil |
| Coil → Pieces | Cut the pieces | standard sizes |
| Pieces → Crate | Pack the crates · Weigh the crates | 12 pieces per crate |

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
   **Size**: the standard length the pieces are cut to (the list comes from the kind of cut).
   **Crates**: one line per crate with the weight read on the scale; the pieces used are worked out
   (crates × 12, the number is on the kind of cut).
   **Coil Weight on the Scale**: what the crane scale showed before the cut; the order shows the difference with
   what the stock says and keeps the figure in its history.
4. **Wastage** — the kg lost, and where it goes: into the cost of the output, scrapped, or kept as a scrap product.
   **The whole coil is cut** makes everything the outputs do not weigh wastage.
5. **Cut Done.** Stock, lots, counts and cost are posted.

What you get: every output carries the **lot (Letter of Credit)** of the input coil; the cost of the coil plus the
machine time is shared **by weight**; the rest of the coil stays in stock and is counted as a **Leftover Coil**.
The **Cost** tab and the chatter show the figures.

## 2b. Where the coils and pieces go

On the cutting order, **Where it goes**:

| Case | What to fill | What happens at Cut Done |
|---|---|---|
| Into the factory's stock | nothing (or **Put Outputs In** = a shelf of the factory) | the outputs are in that store |
| Into the store warehouse | **Put Outputs In** = the store warehouse's stock | the outputs are there at once, with their lot and counts; no transfer to make |
| Different places per output | the **Put In** column of the line | each line goes to its own place |
| For one customer, from the factory | **Cut for Customer Order** = the sales order | see below |

**Cut for Customer Order.** Choosing the order fills the outputs with what the customer still waits for (product, form,
number, kg). At *Cut Done* the cut goods are kept for that order:

- the order's delivery is in the same warehouse → that delivery reserves the cut lot and is **Ready**;
- the order belongs to another warehouse (sold by the store, cut in the factory) → a delivery is made **from the factory
  to the customer** for these goods, reserved and Ready; what the store no longer has to send is taken off its own
  delivery.

The sales order and the cutting order both say so in their chatter, with a link to the delivery. The store then
validates it as usual (Quick Inventory Delivery shows it) and the invoice follows.

## 3. Working from Shop Floor (Enterprise)

`dotbd_metal_trade_shop_floor` installs by itself when Shop Floor is installed.

1. The supervisor makes the cutting order (kind of cut, coil lot, what is expected to come out) and presses
   **Send to Machine**. The coil is reserved; nobody is asked for a lot later — the outputs take the coil's own.
2. On the tablet: **Shop Floor**. The first time a device is used, press **Activate your Work Centers** and tick
   the machines that tablet serves (Slitting Line, Cut-to-Length Line, Packing / Crating).
3. The cutting order's card shows the **kind of cut**, the **lot**, the coil and **Out: 4 Coil · 330 kg**.
   The worker taps the work order to **start** the timer and taps again to pause; time is costed at the work
   centre's hourly cost.
4. After the cut: **What came out** on the card → a short form: number and real weight of each output (add a line for
   pieces or another product), wastage, *The whole coil is cut*. **Save**.
5. **Close Production.** Stock, lots, coil / piece counts and cost are posted from what was typed, exactly as
   *Cut Done* does on the cutting order.

Without Enterprise the same order is worked from **Manufacturing → Operations → Work Orders**, and the numbers are
typed on the cutting order. **Work Orders & Time** on the cutting order opens the standard Manufacturing Order.

## 3b. What cutting costs

Every work centre has **Running Costs** (its form → *Running Costs* tab): one line per cost — Labour, Machine,
Electricity, Generator, Fuel, Water, Gas, or any other you add — counted **per hour** or **per kg cut**.

- The per-hour lines add up to the work centre's standard **Cost per hour**, so Odoo's own costing uses them:
  a work order that ran 45 minutes takes three quarters of each line.
- The per-kg lines are counted on the kg the order consumed.
- The cost of the coil plus all of these is shared over the good kilos. The **Cost** tab of the cutting order shows
  the table: the coil, each cost, the total and the cost per kg.

On Enterprise, operators who clock in with a costed employee add their own time as *Operators (time clock)*; then
leave the *Labour* line at 0 so labour is not counted twice.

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
