"""python -m packlist <dataset folder> [--as-of 2026-12-11] [--on 2026-12-14] [--json]"""
import argparse
import json
from datetime import date, timedelta
from pathlib import Path

from . import actions, data, humidity, kpis, suppliers

EXT = Path(__file__).resolve().parents[2] / "data_ext"


def replay(hours, years=1):
    """Show last December's recorded weather on this December's calendar."""
    return [(h[0].replace(year=h[0].year + years),) + h[1:] for h in hours]


def build(w, as_of=date(2026, 12, 11), on=date(2026, 12, 14), end=date(2027, 1, 31), hours=None):
    """Everything the first screen shows, as one dict. `hours` defaults to the recorded weather."""
    week = on + timedelta(days=7)
    if hours is None:
        hours = replay(humidity.load_weather(EXT / "weather_kmdt_2025-12.csv"))
    hours = [h for h in hours if on <= h[0].date() < week]
    zones = humidity.load_zones(EXT / "storage_zones.csv")
    return {
        "as_of": as_of, "on": on, "todo": actions.monday_list(w, as_of, on, end, hours, zones),
        "kpis": kpis.dashboard(w, as_of, on), "suppliers": suppliers.scorecard(w.receipts),
        "blind_spots": kpis.reorder_blind_spots(w, on), "names": {**w.names, **w.supplier_names}}


def main():
    ap = argparse.ArgumentParser(prog="packlist")
    ap.add_argument("dataset")
    ap.add_argument("--as-of", type=date.fromisoformat, default=date(2026, 12, 11))
    ap.add_argument("--on", type=date.fromisoformat, default=date(2026, 12, 14))
    ap.add_argument("--end", type=date.fromisoformat, default=date(2027, 1, 31))
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    w = data.load_csv(a.dataset)
    week = a.on + timedelta(days=7)
    hours = [h for h in replay(humidity.load_weather(EXT / "weather_kmdt_2025-12.csv"))
             if a.on <= h[0].date() < week]
    todo = actions.monday_list(w, a.as_of, a.on, a.end, hours, humidity.load_zones(EXT / "storage_zones.csv"))
    board = kpis.dashboard(w, a.as_of, a.on)
    if a.json:
        print(json.dumps({
            "as_of": a.as_of, "on": a.on, "weather": "recorded", "todo": todo, "kpis": board,
            "suppliers": suppliers.scorecard(w.receipts), "blind_spots": kpis.reorder_blind_spots(w, a.on),
            "names": {**w.names, **w.supplier_names}}, default=str, indent=1))
        return
    print(f"Monday Pack List for {a.on:%A, %B %d, %Y} (data up to {a.as_of:%B %d})\n")
    for t in todo:
        print(f"{t['verb']:<6}{t['title']}\n      {t['why']}")
        if "value" in t:
            print(f"      Order value: ${t['value']:,.2f}")
        for c in t.get("calls", [])[:3]:
            load = ", ".join(f"{q:.0f} {w.names[p]}" for p, q in c["carries"].items())
            state = f"{c['days_overdue']} days overdue" if c["days_overdue"] else f"due {c['eta']:%b %d}"
            print(f"      - {w.supplier_names[c['supplier']]}: {load}, {state}. Frees {c['frees']} baskets.")
        for p, g in t.get("parts", {}).items():
            print(f"      - {w.names[p]}: from {g['first_gap']:%b %d}, short {g['short']:,}")
        print()
    print("Dashboard")
    for k, v in board.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
