"""Task 1: on-time delivery by supplier, and what it says about goods still on the way."""
import math
from collections import defaultdict
from datetime import timedelta

PLAN_SHARE = 0.8     # plan on the day by which 8 of 10 past shipments had arrived


def scorecard(receipts, basis="wanted"):
    """On time = delivered on or before the date on the purchase order (`wanted`).

    basis='committed' uses the supplier's own promise date on the shipment instead.
    """
    out = defaultdict(lambda: {"shipments": 0, "late": 0, "late_days": 0})
    for r in receipts:
        days = (r.delivered - getattr(r, basis)).days
        s = out[r.supplier]
        s["shipments"] += 1
        if days > 0:
            s["late"] += 1
            s["late_days"] += days
    for s in out.values():
        s["on_time_pct"] = round(100 * (1 - s["late"] / s["shipments"]), 1)
        s["avg_days_late"] = round(s["late_days"] / s["late"], 1) if s["late"] else 0.0
    return dict(out)


def quantile(values, share):
    """Smallest observed value that covers at least `share` of the sample."""
    values = sorted(values)
    return values[max(0, math.ceil(share * len(values)) - 1)]


class ArrivalModel:
    """Turn each supplier's record into a date Sam can plan on. No machine learning.

    On the road: ETA plus the delay that covered 8 of 10 of that supplier's shipments.
    If that day has already passed, look only at shipments that were at least this
    overdue and still came. If there were none, the shipment has no precedent: plan on
    the fallback and tell Sam to call.
    """
    FALLBACK_DAYS = 7

    def __init__(self, receipts, share=PLAN_SHARE):
        self.share = share
        self.vs_eta, self.vs_wanted, self.transit = (defaultdict(list) for _ in range(3))
        for r in receipts:
            self.vs_eta[r.supplier].append((r.delivered - r.eta).days)
            self.vs_wanted[r.supplier].append((r.delivered - r.wanted).days)
            self.transit[r.supplier].append((r.delivered - r.shipped).days)

    def plan(self, item, as_of):
        """Returns (day to plan on, has precedent)."""
        tomorrow = as_of + timedelta(days=1)
        if item.eta is None:
            due = item.wanted + timedelta(days=quantile(self.vs_wanted[item.supplier], self.share))
            soonest = as_of + timedelta(days=quantile(self.transit[item.supplier], self.share))
            return max(due, soonest, tomorrow), True
        due = item.eta + timedelta(days=quantile(self.vs_eta[item.supplier], self.share))
        if due >= tomorrow:
            return due, True
        waited = (as_of - item.eta).days
        still_came = [d for d in self.vs_eta[item.supplier] if d > waited]
        if still_came:
            return item.eta + timedelta(days=quantile(still_came, self.share)), True
        return as_of + timedelta(days=self.FALLBACK_DAYS), False


def backtest(receipts, inbound, start, end, share=PLAN_SHARE):
    """Was the planned day right? Learn from goods received before `start`, then check
    every shipment sent from `start` to `end`. Shipments still on the road count as misses.
    """
    model = ArrivalModel([r for r in receipts if r.delivered < start], share)
    sent = [(r.supplier, r.eta, r.delivered) for r in receipts if start <= r.shipped <= end]
    sent += list({i.shipment: (i.supplier, i.eta, None) for i in inbound
                  if i.sent and start <= i.sent <= end}.values())

    def hit(supplier, eta, came, extra):
        return came is not None and came <= eta + timedelta(days=extra)

    return {"shipments": len(sent),
            "by_plan": sum(hit(*s, quantile(model.vs_eta[s[0]], share)) for s in sent),
            "by_eta": sum(hit(*s, 0) for s in sent)}
