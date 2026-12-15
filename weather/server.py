"""Mock weather service in weather.gov's hourly-forecast format.

Serves the hours recorded at Harrisburg airport (station MDT) in December 2025,
moved one year forward, so the demo has the same damp evening every time.
GET /hourly?start=2026-12-14  ->  seven days of hourly periods from that date.
"""
import csv
import json
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROWS = []
with open("/data/weather_kmdt_2025-12.csv", newline="") as f:
    for r in csv.DictReader(f):
        t = datetime.fromisoformat(r["time"])
        ROWS.append((t.replace(year=t.year + 1), float(r["temp_f"]), float(r["dew_point_f"]), float(r["outdoor_rh"])))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        u = urlparse(self.path)
        if u.path not in ("/hourly", "/health"):
            self.send_error(404)
            return
        start = date.fromisoformat(parse_qs(u.query).get("start", ["2026-12-14"])[0])
        end = start + timedelta(days=7)
        periods = [{"startTime": t.isoformat(), "temperature": round(tf), "temperatureUnit": "F",
                    "dewpoint": {"unitCode": "wmoUnit:degC", "value": (dp - 32) * 5 / 9},
                    "relativeHumidity": {"unitCode": "wmoUnit:percent", "value": round(rh)}}
                   for t, tf, dp, rh in ROWS if start <= t.date() < end]
        body = json.dumps({"properties": {"source": "recorded MDT December 2025, replayed", "periods": periods}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/geo+json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
