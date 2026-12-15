"""The core: which baskets can be packed, which part stops the others, which truck frees them."""
from collections import defaultdict
from datetime import timedelta

from .lots import last_ship_day, shippable


class Shelf:
    """Stock that shrinks in two ways: baskets use it, and the 3-week rule retires it."""

    def __init__(self, lots):
        self.lots = defaultdict(list)
        for l in sorted(lots, key=lambda l: (l.expires, l.uid)):
            if l.qty > 0:
                self.lots[l.product].append([last_ship_day(l), l.qty, l.uid])
        self.fresh = defaultdict(float)   # received later; assumed shippable over the horizon

    def have(self, part, on):
        return self.fresh[part] + sum(q for last, q, _ in self.lots[part] if last >= on)

    def take(self, part, qty, on):
        picks = []
        for lot in self.lots[part]:
            if qty <= 0:
                break
            if lot[0] < on or lot[1] <= 0:
                continue
            n = min(lot[1], qty)
            lot[1] -= n
            qty -= n
            picks.append((lot[2], n))
        if qty > 0:
            self.fresh[part] -= qty
            picks.append(("new receipt", qty))
        return picks

    def pack(self, recipe, on):
        """Take one basket's parts, or return the parts that are missing."""
        missing = {p: n - self.have(p, on) for p, n in recipe.items() if self.have(p, on) < n}
        if missing:
            return None, missing
        return {p: self.take(p, n, on) for p, n in recipe.items()}, {}


def pack_today(w, on, lines=None):
    """Go through the order lines that should have left by `on`, earliest first.

    Earliest first is a rule Sam can explain to a store. Returns packed lines with their
    pick list, and blocked lines with the missing parts.
    """
    due = [s for s in w.sales_lines if s.ship_by <= on] if lines is None else lines
    shelf, packed, blocked = Shelf(w.lots), [], []
    for s in due:
        for _ in range(int(s.open_qty)):
            picks, missing = shelf.pack(w.bom[s.product], on)
            (packed if picks else blocked).append((s, picks or missing))
    return packed, blocked


def most_value(w, on):
    """The other way to share scarce parts: the mix of due baskets worth the most money.

    Exact, by dynamic programming over what is left of the parts that run short.
    Returns {basket: count}. Shown to Sam as an option next to 'earliest first'.
    """
    due = defaultdict(int)
    value = {}
    for s in w.sales_lines:
        if s.ship_by <= on:
            due[s.product] += int(s.open_qty)
            value[s.product] = s.unit_value
    need = defaultdict(float)
    for b, n in due.items():
        for p, q in w.bom[b].items():
            need[p] += n * q
    shelf = Shelf(w.lots)
    scarce = sorted(p for p in need if shelf.have(p, on) < need[p])
    states = {tuple(int(shelf.have(p, on)) for p in scarce): (0.0, {})}
    for b in sorted(due):
        use = [int(w.bom[b].get(p, 0)) for p in scarce]
        nxt = {}
        for left, (v, mix) in states.items():
            top = min([due[b]] + [l // u for l, u in zip(left, use) if u])
            for n in (range(top + 1) if any(use) else (due[b],)):
                key = tuple(l - n * u for l, u in zip(left, use))
                cand = v + n * value[b]
                if key not in nxt or cand > nxt[key][0]:
                    nxt[key] = (cand, {**mix, b: n})
        states = nxt
    best = max(states.values(), key=lambda t: t[0])
    return {"value": round(best[0], 2), "mix": best[1], "scarce": scarce}


def arrivals(w, model, as_of, slip=0):
    """day -> {part: qty}. `slip` pushes every delivery back, to test a bad week."""
    out = defaultdict(lambda: defaultdict(float))
    for i in w.inbound:
        out[model.plan(i, as_of)[0] + timedelta(days=slip)][i.product] += i.qty
    return out


def run_forward(w, start, end, incoming):
    """Pack every day from `start` to `end`, earliest order first.

    Returns {sales line uid: day it ships, or None}. New goods are usable the day after
    they arrive. Only the order book is used here, not the forecast.
    """
    shelf, out = Shelf(w.lots), {}
    for d, parts in incoming.items():
        if d < start:
            for p, q in parts.items():
                shelf.fresh[p] += q
    waiting, on = list(w.sales_lines), start
    while on <= end and waiting:
        still = []
        for s in waiting:
            # Do not spend scarce parts on an order that is not due yet.
            if s.ship_by > on:
                still.append(s)
                continue
            picks, _ = shelf.pack({p: q * s.open_qty for p, q in w.bom[s.product].items()}, on)
            if picks:
                out[s.uid] = on
            else:
                still.append(s)
        waiting = still
        for p, q in incoming.get(on, {}).items():
            shelf.fresh[p] += q
        on += timedelta(days=1)
    for s in waiting:
        out[s.uid] = None
    return out


def slip_table(w, model, as_of, start, end, max_slip=7):
    """If every delivery runs N days later than planned, how many baskets leave late?"""
    rows = []
    for slip in range(max_slip + 1):
        ships = run_forward(w, start, end, arrivals(w, model, as_of, slip))
        late = [s for s in w.sales_lines
                if ships[s.uid] is None or ships[s.uid] > max(s.ship_by, start)]
        rows.append({"days_later": slip, "late_baskets": int(sum(s.open_qty for s in late)),
                     "value": round(sum(s.open_qty * s.unit_value for s in late), 2)})
    return rows


def chase_list(w, model, as_of, on):
    """Deliveries on the road that carry a part today's blocked baskets are waiting for.

    Each one is tried alone: if only this delivery were on the dock, how many blocked
    baskets could be packed? Overdue deliveries come first among equals, because a call
    can change something there.
    """
    packed, blocked = pack_today(w, on)
    parts = {p for _, missing in blocked for p in missing}
    groups = defaultdict(list)
    for i in w.inbound:
        if i.kind == "on the road":
            groups[i.shipment].append(i)
    rows = []
    for key, items in groups.items():
        if not any(i.product in parts for i in items):
            continue
        shelf = Shelf(w.lots)
        for s, _ in packed:
            shelf.pack(w.bom[s.product], on)
        for i in items:
            shelf.fresh[i.product] += i.qty
        freed = [s for s, _ in blocked if shelf.pack(w.bom[s.product], on)[0]]
        planned, known = model.plan(items[0], as_of)
        rows.append({
            "shipment": key, "po": items[0].po, "supplier": items[0].supplier,
            "carries": {i.product: i.qty for i in items if i.product in parts},
            "eta": items[0].eta, "days_overdue": max(0, (as_of - items[0].eta).days),
            "plan_on": planned, "has_precedent": known, "frees": len(freed),
            "value": round(sum(s.unit_value for s in freed), 2)})
    rows.sort(key=lambda r: (-r["frees"], -min(r["days_overdue"], 1),
                             -sum(r["carries"].values()), r["shipment"]))
    return rows


def silent_shipments(w, model, as_of):
    """Overdue by at least the longest delay on that supplier's record, and still not here."""
    out = {}
    for i in w.inbound:
        if i.kind == "on the road" and not model.plan(i, as_of)[1]:
            row = out.setdefault(i.shipment, {
                "shipment": i.shipment, "po": i.po, "supplier": i.supplier, "eta": i.eta,
                "days_overdue": (as_of - i.eta).days, "carries": {}})
            row["carries"][i.product] = row["carries"].get(i.product, 0) + i.qty
    return sorted(out.values(), key=lambda r: (-r["days_overdue"], r["shipment"]))


def run_out(w, model, as_of, start, end):
    """First day the forecast cannot be met for a part even if every open order arrives.

    Uses the forecast only (not the open orders on top), so it errs on the quiet side.
    """
    need = defaultdict(lambda: defaultdict(float))
    for basket, first, days, qty in w.demand:
        for n in range(days):
            for p, q in w.bom[basket].items():
                need[first + timedelta(days=n)][p] += qty * q / days
    shelf, incoming, first_gap, short = Shelf(w.lots), arrivals(w, model, as_of), {}, defaultdict(float)
    for d, parts in incoming.items():
        if d < start:
            for p, q in parts.items():
                shelf.fresh[p] += q
    on = start
    while on <= end:
        for p, q in need.get(on, {}).items():
            got = min(q, shelf.have(p, on))
            if got:
                shelf.take(p, got, on)
            if q - got > 0.5:
                first_gap.setdefault(p, on)
                short[p] += q - got
        for p, q in incoming.get(on, {}).items():
            shelf.fresh[p] += q
        on += timedelta(days=1)
    return {p: {"first_gap": d, "short": round(short[p])} for p, d in sorted(first_gap.items(), key=lambda t: t[1])}
