"""The first screen: a short list of things to do, each with a reason and record ids.

One entry here becomes one SCO issue. `options` becomes the scenarios of its analysis.
"""
from collections import Counter, defaultdict

from . import humidity, lots, plan, suppliers


def group(alerts):
    """Zones that go over the limit in the same weather become one action, not one each."""
    waves = []
    for a in alerts:
        if waves and a["starts"] <= max(x["ends"] for x in waves[-1]):
            waves[-1].append(a)
        else:
            waves.append([a])
    return waves


def monday_list(w, as_of, on, end, weather=None, zones=None):
    """`as_of` is the last day the data knows about, `on` is the day Sam is planning."""
    model = suppliers.ArrivalModel(w.receipts)
    packed, blocked = plan.pack_today(w, on)
    out = []

    picks = defaultdict(float)
    for _, parts in packed:
        for part, taken in parts.items():
            for lot, q in taken:
                picks[(part, lot)] += q
    out.append({
        "verb": "PACK", "title": f"{len(packed)} baskets can be packed now",
        "why": f"{len(packed) + len(blocked)} baskets had to leave by today. "
               f"Every part for these {len(packed)} is on the shelf and passes the 3-week rule.",
        "baskets": len(packed), "value": round(sum(s.unit_value for s, _ in packed), 2),
        "by_product": dict(Counter(s.product for s, _ in packed)),
        "pick_list": [{"product": p, "lot": l, "qty": q} for (p, l), q in sorted(picks.items())],
        "records": sorted({s.order for s, _ in packed})})

    if blocked:
        missing = Counter()
        for s, _ in blocked:
            missing.update(w.bom[s.product])
        stock = plan.Shelf(w.lots)
        for s, _ in packed:
            stock.pack(w.bom[s.product], on)
        short = {p: q - stock.have(p, on) for p, q in missing.items() if q > stock.have(p, on)}
        calls = plan.chase_list(w, model, as_of, on)
        alt = plan.most_value(w, on)
        value = round(sum(s.unit_value for s, _ in packed), 2)
        out.append({
            "verb": "CHASE", "title": f"{len(blocked)} baskets are waiting for "
                                      + ", ".join(w.names[p] for p in sorted(short)),
            "why": "Short by " + ", ".join(f"{q:.0f} {w.names[p]}" for p, q in sorted(short.items()))
                   + f". {sum(c['plan_on'] <= on for c in calls)} deliveries that carry them should be on the dock "
                     "by today, going by each supplier's record. Call the most overdue first.",
            "baskets": len(blocked), "value": round(sum(s.unit_value for s, _ in blocked), 2),
            "short": short, "calls": calls, "records": sorted({s.order for s, _ in blocked}),
            "options": [
                {"name": "Earliest order first", "baskets": len(packed), "value": value, "recommended": True},
                {"name": "Most valuable mix first", "baskets": sum(alt["mix"].values()),
                 "value": alt["value"], "mix": alt["mix"], "recommended": False}]})

    silent = plan.silent_shipments(w, model, as_of)
    if silent:
        out.append({
            "verb": "CALL", "title": f"{len(silent)} overdue deliveries need a new date from the supplier",
            "why": f"On {as_of:%A} each one was already as late as that supplier's latest delivery ever "
                   "was, or later. Past deliveries can no longer tell us when it will come.",
            "deliveries": silent, "records": [r["shipment"] for r in silent]})

    expired = [l for l in w.lots if l.qty > 0 and l.expires < on]
    crossed = [l for l in lots.crossed(w.lots, as_of, on) if l.expires >= on]
    out.append({
        "verb": "PULL", "title": f"{sum(l.qty for l in expired):,.0f} expired units are still in stock",
        "why": f"{len(expired)} lots. They count as stock on paper. Since {as_of:%A} another "
               f"{sum(l.qty for l in crossed):,.0f} units in {len(crossed)} lots came within 3 weeks "
               "of their date, so they can no longer ship.",
        "records": [l.uid for l in expired], "crossed": [l.uid for l in crossed]})

    if weather and zones:
        for wave in group(humidity.alerts(weather, zones)):
            hit = [l for a in wave for l in w.lots if l.product in a["products"] and lots.shippable(l, on)]
            first = wave[0]
            out.append({
                "verb": "COVER",
                "title": f"Damp air is coming {first['starts']:%A, %b %d}: {len(wave)} storage zones at risk",
                "why": f"Outside air would take the zones below over {humidity.RH_LIMIT:.0f}% humidity. "
                       "Cover or move the parts listed for each zone, and keep the dock doors shut.",
                "zones": [dict({k: a[k] for k in ("zone", "name", "starts", "ends", "hours", "peak_rh")},
                               units=sum(l.qty for l in hit if l.product in a["products"]),
                               parts=sorted(a["products"])) for a in wave],
                "units_at_risk": sum(l.qty for l in hit), "records": [l.uid for l in hit]})

    gaps = plan.run_out(w, model, as_of, on, end)
    if gaps:
        out.append({
            "verb": "BUY", "title": f"{len(gaps)} parts run out before {end:%b %d} even if every order arrives",
            "why": "Forecast against shippable stock and everything already ordered.",
            "parts": gaps, "records": list(gaps)})
    return out
