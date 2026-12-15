"""Task 4: the numbers on the dashboard. Each one is also defined as an SCO Business KPI."""
from .lots import stock_view


def dashboard(w, as_of, on):
    stock = stock_view(w.lots, on)
    total = {k: sum(s[k] for s in stock.values()) for k in ("on_hand", "expired", "too_soon", "can_ship")}
    open_orders = {k: v for k, v in w.orders.items() if v[0] != "Closed"}
    late = [k for k, (_, wanted) in open_orders.items() if wanted < as_of]
    in_building = {s.order for s in w.sales_lines}
    return {
        "units_on_hand": total["on_hand"],
        "units_that_can_ship": total["can_ship"],
        "expiring_within_3_weeks_pct": round(100 * total["too_soon"] / total["on_hand"], 1),
        "expired_pct": round(100 * total["expired"] / total["on_hand"], 1),
        "orders_not_closed": len(open_orders),
        "late_orders": len(late),
        "late_orders_on_a_truck": sum(k not in in_building for k in late),
        "late_orders_in_the_building": sum(k in in_building for k in late),
        "revenue_by_product": {k: round(v, 2) for k, v in
                               sorted(w.revenue.items(), key=lambda t: -t[1])},
    }


def reorder_blind_spots(w, on):
    """Parts above their reorder line on paper, but below it once unshippable lots are gone."""
    rows = []
    for p, s in stock_view(w.lots, on).items():
        line = w.reorder_at.get(p)
        if line and s["on_hand"] >= line > s["can_ship"]:
            rows.append({"product": p, "reorder_at": line, **s})
    return sorted(rows, key=lambda r: r["can_ship"] / r["reorder_at"])
