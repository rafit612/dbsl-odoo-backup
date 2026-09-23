"""Garment planning formulas. Pure Python, no ORM, so every edge case is unit-tested.

The client's own numbers are inconsistent (03_GAP_AUDIT G-01), so every loss percentage
comes from configuration (garment.loss.formula); nothing here hard-codes a garment value.
"""
import math

ROUNDING_DIGITS = 6


def required_kg(kg_per_dozen, qty_dozen, yield_pct=100.0):
    """Required KG = KG/DZN x Qty DZN / yield (spec section 7)."""
    if yield_pct <= 0:
        raise ValueError("Yield must be greater than 0%.")
    if kg_per_dozen < 0 or qty_dozen < 0:
        raise ValueError("KG per dozen and dozens cannot be negative.")
    return kg_per_dozen * qty_dozen / (yield_pct / 100.0)


def gross_up(need, loss_pct, method='gross_up'):
    """Quantity to put in so that `need` remains after a process loss.

    gross_up: need / (1 - loss)   (390 kg dyed at 8% loss needs 423.9 kg grey)
    markup:   need * (1 + loss)
    """
    if loss_pct < 0:
        raise ValueError("Loss cannot be negative.")
    loss = loss_pct / 100.0
    if method == 'markup':
        return need * (1 + loss)
    if loss >= 1:
        raise ValueError("Loss must be below 100%.")
    return need / (1 - loss)


def units_needed(qty, unit_size):
    """Bags, cones, cartons: always round up; 0 when no unit size is configured.

    Rounding before ceil stops 250 / 25 = 10.000000001 becoming 11 bags.
    """
    if not unit_size or unit_size <= 0 or qty <= 0:
        return 0
    return math.ceil(round(qty / unit_size, ROUNDING_DIGITS))


def to_dozen(qty_pcs):
    return qty_pcs / 12.0


def tna_days(required_qty, plan_per_day):
    """Working days an activity needs: ceil(required / plan per day), 0 without a daily plan."""
    if plan_per_day <= 0 or required_qty <= 0:
        return 0
    return math.ceil(round(required_qty / plan_per_day, ROUNDING_DIGITS))


def cutting_split(required, actual_cut, rejected):
    """Good, excess and short pieces for one colour x size (spec section 25)."""
    if actual_cut < 0 or rejected < 0:
        raise ValueError("Cut and rejected pieces cannot be negative.")
    if rejected > actual_cut:
        raise ValueError("Rejected pieces cannot exceed cut pieces.")
    good = actual_cut - rejected
    return {
        'good': good,
        'excess': max(good - required, 0),
        'short': max(required - good, 0),
    }


def accessory_qty(method, factor, qty_pcs, pack_size=0.0, rounding='none',
                  colour_count=1, size_count=1, consumption_qty=0.0):
    """Component quantity for one accessory rule over `qty_pcs` garments.

    per_piece   factor per garment
    per_dozen   factor per 12 garments
    percentage  factor % of the garment quantity (e.g. 2% spare labels)
    fixed       factor once, whatever the quantity
    per_colour  factor per colour in the order
    per_size    factor per size in the order
    per_order   factor once per order
    consumption qty_pcs x factor, then packed in `pack_size` (e.g. thread metres per cone)
    pack_size   when set, garments per pack (20 pcs per carton) -> ceil(qty / pack_size) x factor
    """
    if factor < 0 or qty_pcs < 0:
        raise ValueError("Factor and quantity cannot be negative.")
    if method == 'per_piece':
        if pack_size:
            qty = units_needed(qty_pcs, pack_size) * factor
        else:
            qty = qty_pcs * factor
    elif method == 'per_dozen':
        qty = to_dozen(qty_pcs) * factor
    elif method == 'percentage':
        qty = qty_pcs * factor / 100.0
    elif method in ('fixed', 'per_order'):
        qty = factor if qty_pcs else 0.0
    elif method == 'per_colour':
        qty = factor * colour_count if qty_pcs else 0.0
    elif method == 'per_size':
        qty = factor * size_count if qty_pcs else 0.0
    elif method == 'consumption':
        need = consumption_qty or qty_pcs * factor
        qty = units_needed(need, pack_size) if pack_size else need
    else:
        raise ValueError("Unknown calculation method: %s" % method)
    if rounding == 'up':
        qty = math.ceil(round(qty, ROUNDING_DIGITS))
    return qty


def delay_days(planned_end, actual_end=None, today=None):
    """Calendar days late: actual (or today while open) after planned end; never negative."""
    if not planned_end:
        return 0
    reference = actual_end or today
    if not reference:
        return 0
    return max((reference - planned_end).days, 0)
