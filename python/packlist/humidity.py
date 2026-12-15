"""Task 3: will damp outside air make the inside of the warehouse too humid?

Outdoor relative humidity is the wrong number to alert on in winter. Cold air holds
little water, so air at 95% outside can be dry once it warms up indoors. We take the
outdoor dew point, which measures the water itself, and work out the relative humidity
that same air has at the temperature of each zone.
"""
import csv
import math
from datetime import datetime

RH_LIMIT = 65.0   # "should at no time be higher than 65% RH": WFLO Commodity Storage Manual, Candy


def f_to_c(f):
    return (f - 32) * 5 / 9


def vapor_pressure(c):
    """Saturation vapor pressure in hPa (Magnus formula)."""
    return 6.112 * math.exp(17.62 * c / (243.12 + c))


def zone_rh(dew_point_f, zone_temp_f):
    """Relative humidity once outside air has filled a zone held at zone_temp_f.

    This is the draughty case, with no drying and no dilution, so it is an upper bound
    for moisture that comes from outside.
    """
    rh = 100 * vapor_pressure(f_to_c(dew_point_f)) / vapor_pressure(f_to_c(zone_temp_f))
    return min(100.0, rh)


def load_weather(path):
    """Hourly rows: time, temp_f, dew_point_f, outdoor_rh."""
    with open(path, newline="", encoding="utf-8") as f:
        return [(datetime.fromisoformat(r["time"]), float(r["temp_f"]), float(r["dew_point_f"]),
                 float(r["outdoor_rh"])) for r in csv.DictReader(f)]


def load_zones(path):
    with open(path, newline="", encoding="utf-8") as f:
        return [{"zone": r["zone"], "name": r["name"], "temp_f": float(r["temp_f"]),
                 "products": r["products"].split()} for r in csv.DictReader(f)]


def alerts(hours, zones, limit=RH_LIMIT, min_hours=2):
    """Runs of at least `min_hours` consecutive hours above the limit, per zone."""
    out = []
    for z in zones:
        run = []
        for h in list(hours) + [None]:
            rh = zone_rh(h[2], z["temp_f"]) if h else 0
            if rh > limit:
                run.append((h[0], rh))
                continue
            if len(run) >= min_hours:
                out.append({"zone": z["zone"], "name": z["name"], "products": z["products"],
                            "starts": run[0][0], "ends": run[-1][0], "hours": len(run),
                            "peak_rh": round(max(r for _, r in run))})
            run = []
    return sorted(out, key=lambda a: (a["starts"], a["zone"]))


def false_alarm_check(hours, zone_temp_f, limit=RH_LIMIT):
    """Days on which each rule would have fired, on the same weather."""
    outdoor = {h[0].date() for h in hours if h[3] > limit}
    indoor = {h[0].date() for h in hours if zone_rh(h[2], zone_temp_f) > limit}
    return {"days": len({h[0].date() for h in hours}), "outdoor_rule": len(outdoor),
            "zone_rule": len(indoor)}
