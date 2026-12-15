"""Expiration: which lots can still go into a basket, and until when."""
from datetime import timedelta

MIN_DAYS_LEFT = 21   # contest rule: skip lots that expire within the next 3 weeks


def last_ship_day(lot):
    """The last day this lot can leave. One day later it has 21 days left and is skipped."""
    return lot.expires - timedelta(days=MIN_DAYS_LEFT + 1)


def shippable(lot, on):
    return lot.qty > 0 and last_ship_day(lot) >= on


def next_lot(lots, product, on, need=0):
    """Task 2: the in-stock lot of `product` that expires next and can still ship on `on`.

    Returns (lot, skipped) where skipped explains every earlier lot that was passed over.
    With `need`, lots keep being added until the quantity is covered (a pick list).
    """
    picks, skipped, left = [], [], need
    for lot in sorted((l for l in lots if l.product == product), key=lambda l: (l.expires, l.uid)):
        if lot.qty <= 0:
            reason = "empty"
        elif lot.expires < on:
            reason = "expired"
        elif not shippable(lot, on):
            reason = "expires within 3 weeks"
        else:
            take = min(lot.qty, left) if need else lot.qty
            picks.append((lot, take))
            left -= take
            if not need or left <= 0:
                break
            continue
        skipped.append((lot, reason))
    return picks, skipped


def stock_view(lots, on):
    """Units by state, per product: what the stock count says against what can ship."""
    out = {}
    for lot in lots:
        s = out.setdefault(lot.product, {"on_hand": 0.0, "expired": 0.0, "too_soon": 0.0, "can_ship": 0.0})
        s["on_hand"] += lot.qty
        key = "expired" if lot.expires < on else "can_ship" if shippable(lot, on) else "too_soon"
        s[key] += lot.qty
    return out


def crossed(lots, start, end):
    """Lots that could ship on `start` and can no longer ship on `end` (a weekend, say)."""
    return [l for l in lots if shippable(l, start) and not shippable(l, end)]
