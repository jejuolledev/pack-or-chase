"""What the REST API calls. Runs inside IRIS (Embedded Python) and returns JSON strings.

ObjectScript only routes the request (PackList.REST); the work happens here.
"""
import json
import os
import urllib.request
from datetime import date, datetime, timedelta, timezone

from . import __main__ as app
from . import data, humidity, lots

AS_OF = date(2026, 12, 11)     # the contest snapshot date
ON = date(2026, 12, 14)        # the Monday Sam plans for
SOURCE = "PackList"            # SC_Data.Issue.source for every issue this app writes
USER_AGENT = "pack-or-chase-demo (InterSystems contest entry)"


def _day(text, default):
    return date.fromisoformat(text) if text else default


def _dump(obj):
    return json.dumps(obj, default=str)


# ---------------------------------------------------------------- weather (task 3)

def _c_to_f(c):
    return c * 9 / 5 + 32


def parse_nws(doc):
    """Hourly rows (time, temp_f, dew_point_f, outdoor_rh) from a weather.gov hourly forecast.

    The mock weather container answers in the same format, so one parser serves both.
    """
    out = []
    for p in doc["properties"]["periods"]:
        t = datetime.fromisoformat(p["startTime"]).replace(tzinfo=None)   # local wall-clock time
        temp = float(p["temperature"]) if p.get("temperatureUnit", "F") == "F" else _c_to_f(float(p["temperature"]))
        dew = p["dewpoint"]["value"]
        dew = _c_to_f(float(dew)) if "degC" in p["dewpoint"].get("unitCode", "degC") else float(dew)
        out.append((t, temp, dew, float(p["relativeHumidity"]["value"])))
    return out


def _get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/geo+json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())


def weather(on=ON):
    """Return (hours, source). Source is 'mock', 'live' or 'recorded'.

    WEATHER_URL set (docker compose sets it to the mock container): read that.
    WEATHER_URL=nws: ask weather.gov for the warehouse coordinates (no key needed).
    Anything fails: replay the hours recorded at Harrisburg airport in December 2025.
    """
    url = os.environ.get("WEATHER_URL", "")
    try:
        if url == "nws":
            point = _get_json("https://api.weather.gov/points/40.2641,-76.7954")
            return parse_nws(_get_json(point["properties"]["forecastHourly"])), "live"
        if url:
            return parse_nws(_get_json(f"{url.rstrip('/')}/hourly?start={on.isoformat()}")), "mock"
    except Exception:   # no network or the mock is down: the recorded hours still work
        pass
    return app.replay(humidity.load_weather(app.EXT / "weather_kmdt_2025-12.csv")), "recorded"


def save_weather(hours, source):
    """Keep the hours that were read in PackList_Data.WeatherHour (Data Integration step)."""
    import iris
    iris.sql.exec("DELETE FROM PackList_Data.WeatherHour WHERE source = ?", source) \
        if next(iris.sql.exec("SELECT COUNT(*) FROM PackList_Data.WeatherHour WHERE source = ?", source))[0] else None
    stmt = iris.sql.prepare("INSERT INTO PackList_Data.WeatherHour (hourStart, tempF, dewPointF, outdoorRH, source) "
                            "VALUES (?, ?, ?, ?, ?)")
    for t, temp, dew, rh in hours:
        stmt.execute(t.strftime("%Y-%m-%d %H:%M:%S"), round(temp, 2), round(dew, 2), round(rh, 2), source)


def zones(on_text=""):
    on = _day(on_text, ON)
    hours, source = weather(on)
    week = [h for h in hours if on <= h[0].date() < on + timedelta(days=7)]
    zs = humidity.load_zones(app.EXT / "storage_zones.csv")
    return _dump({"on": on, "weather": source, "limit_rh": humidity.RH_LIMIT,
                  "hours": len(week), "alerts": humidity.alerts(week, zs),
                  "rule_check": {z["zone"]: humidity.false_alarm_check(hours, z["temp_f"]) for z in zs}})


# ---------------------------------------------------------------- the first screen (task 4)

def _plan(on):
    hours, source = weather(on)
    out = app.build(data.load_iris(), AS_OF, on, hours=hours)
    out["weather"] = source
    return out, hours, source


def today(on_text=""):
    on = _day(on_text, ON)
    out, _, source = _plan(on)
    if _synced_source(on) != source:
        # The image is built without the weather service; the first visit re-syncs with the live feed.
        sync_issues(str(on))
    state = issue_states()
    for t in out["todo"]:
        t["issue"] = issue_uid(on, t["verb"])
        t["issue_status"] = state.get(t["issue"], "not synced")
    out["supplier_kpi"] = supplier_kpi()
    return _dump(out)


# ---------------------------------------------------------------- lots (task 2)

def next_lot(product, qty_text="", on_text=""):
    """Body and HTTP status for GET /lots/next."""
    try:
        on = _day(on_text, ON)
        need = float(qty_text) if qty_text else 0
    except ValueError:
        return _dump({"error": "on must be YYYY-MM-DD and qty a number"}), 400
    w = data.load_iris()
    if product not in w.names:
        return _dump({"error": f"unknown product {product}"}), 404
    picks, skipped = lots.next_lot(w.lots, product, on, need)
    lot_row = lambda l: {"lot": l.uid, "qty": l.qty, "expires": l.expires,
                         "last_ship_day": lots.last_ship_day(l)}
    body = {"product": product, "name": w.names[product], "on": on,
            "rule": f"a lot ships only while it has more than {lots.MIN_DAYS_LEFT} days left",
            "lot": lot_row(picks[0][0]) if picks else None,
            "skipped": [dict(lot_row(l), reason=r) for l, r in skipped]}
    if need:
        body["pick"] = [dict(lot_row(l), take=q) for l, q in picks]
        body["short"] = max(0.0, need - sum(q for _, q in picks))
    if not picks:
        body["reason"] = "no lot of this product can ship on that day"
    return _dump(body), 200


# ---------------------------------------------------------------- suppliers (task 1)

def supplier_kpi():
    """Late share per supplier, read from SCO's SupplyShipmentCube with MDX.

    Same rule as the scorecard: delivered shipments, late = delivered after the
    date on the purchase order (the cube's actualVsRequestedDelivery dimension).
    """
    import iris
    mdx = ("SELECT [actualVsRequestedDelivery].[status].Members ON 0, [supplier].[name].Members ON 1 "
           "FROM [SupplyShipmentCube] WHERE [actualTimeOfArrival].[value].&[Delivered]")
    raw = iris.cls("PackList.Setup").MDX(mdx)
    return json.loads(raw)


def suppliers():
    w = data.load_iris()
    from . import suppliers as sup
    return _dump({"on_time_by_po_date": sup.scorecard(w.receipts),
                  "on_time_by_supplier_promise": sup.scorecard(w.receipts, "committed"),
                  "cube": supplier_kpi(), "names": w.supplier_names})


# ---------------------------------------------------------------- SCO issues

def issue_uid(on, verb):
    return f"PL-{on:%Y%m%d}-{verb}"


SEVERITY = {"CHASE": 1, "CALL": 1, "PULL": 2, "COVER": 2, "BUY": 3, "PACK": 3}
CATEGORY = {"PACK": "Fulfillment", "CHASE": "Supply shortage", "CALL": "Late supplier",
            "PULL": "Expired stock", "COVER": "Humidity", "BUY": "Forecast shortage"}


def issue_states():
    import iris
    rs = iris.sql.exec("SELECT uid, status FROM SC_Data.Issue WHERE source = ?", SOURCE)
    return {u: s for u, s in rs}


def _issue_data(t, source):
    """Short JSON for the issue: the reason, how many records, the options Sam can pick."""
    d = {"why": t["why"], "records": len(t["records"]), "weather": source,
         "options": [o["name"] for o in t.get("options", [])], "see": f"/packlist/api/today#{t['verb']}"}
    while len(json.dumps(d)) > 512:
        d["why"] = d["why"][:max(0, len(d["why"]) - (len(json.dumps(d)) - 512) - 1)] + "…"
    return json.dumps(d)


def sync_issues(on_text=""):
    """One SCO issue per line on the first screen. Re-running updates the same issues."""
    import iris
    on = _day(on_text, ON)
    out, hours, source = _plan(on)
    save_weather([h for h in hours if on <= h[0].date() < on + timedelta(days=7)], source)
    done = []
    for t in out["todo"]:
        body = {
            # SC_Data.Issue keeps 128 characters of description and 512 of issueData.
            "uid": issue_uid(on, t["verb"]), "description": f"{t['verb']}: {t['title']}"[:128],
            "issueCategory": CATEGORY[t["verb"]], "severity": SEVERITY[t["verb"]], "urgency": SEVERITY[t["verb"]],
            "triggerType": "API", "source": SOURCE, "processName": "PackList.Setup",
            "impactedObjectType": "Location", "impactedObjectId": "LOC-WARE-001",
            "triggerObjectId": (t["records"][0] if t["records"] else "")[:64],
            "issueData": _issue_data(t, source)}
        res = json.loads(iris.cls("PackList.Setup").UpsertIssue(json.dumps(body)))
        done.append({"issue": body["uid"], "status": res.get("status", res.get("Status")), **({"message": res["Message"]} if "Message" in res else {})})
    import iris as _iris
    _iris.gref("^PackList").set(["synced", str(on)], source)
    return _dump({"on": on, "weather": source, "issues": done})


def _synced_source(on):
    try:
        import iris
        return iris.gref("^PackList").get(["synced", str(on)])
    except Exception:
        return None


def close_issue(uid, note=""):
    import iris
    if not uid.startswith("PL-"):
        return _dump({"error": "only Pack or Chase issues can be closed here"}), 400
    res = json.loads(iris.cls("PackList.Setup").CloseIssue(uid, note or "Done by Sam from the first screen"))
    return _dump(res), (404 if res.get("Status") == "Error" else 200)
