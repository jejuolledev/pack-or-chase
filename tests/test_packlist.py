"""Run with: python3 -m unittest discover -s tests

Tests marked "recount" work the answer out again from the raw CSV files, without using
the package, so a mistake in the loader cannot hide.
"""
import csv
import itertools
import sys
import unittest
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
from packlist import actions, data, humidity, kpis, lots, plan, suppliers  # noqa: E402
from packlist.__main__ import replay  # noqa: E402

CSV = ROOT / "data" / "crunchco"
FRI, MON, END = date(2026, 12, 11), date(2026, 12, 14), date(2027, 1, 31)


def raw(name):
    with open(CSV / name, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def lot(uid, qty, expires, product="P"):
    return data.Lot(uid, product, qty, expires)


class LotRules(unittest.TestCase):
    def test_boundary_is_three_full_weeks(self):
        self.assertFalse(lots.shippable(lot("a", 1, MON + timedelta(21)), MON))
        self.assertTrue(lots.shippable(lot("a", 1, MON + timedelta(22)), MON))

    def test_next_lot_skips_empty_expired_and_too_soon(self):
        stock = [lot("ok", 5, MON + timedelta(40)), lot("later", 5, MON + timedelta(60)),
                 lot("soon", 5, MON + timedelta(3)), lot("old", 5, MON - timedelta(1)),
                 lot("empty", 0, MON + timedelta(30)), lot("other", 5, MON + timedelta(25), "Q")]
        picks, skipped = lots.next_lot(stock, "P", MON)
        self.assertEqual([p[0].uid for p in picks], ["ok"])
        self.assertEqual([(l.uid, why) for l, why in skipped],
                         [("old", "expired"), ("soon", "expires within 3 weeks"), ("empty", "empty")])

    def test_quantity_spills_into_the_next_lot(self):
        stock = [lot("a", 5, MON + timedelta(40)), lot("b", 5, MON + timedelta(60))]
        picks, _ = lots.next_lot(stock, "P", MON, need=8)
        self.assertEqual([(l.uid, n) for l, n in picks], [("a", 5), ("b", 3)])

    def test_unknown_product_returns_nothing(self):
        self.assertEqual(lots.next_lot([], "NOPE", MON), ([], []))


class Arrivals(unittest.TestCase):
    def setUp(self):
        base = date(2026, 11, 20)
        self.model = suppliers.ArrivalModel([
            data.Receipt(str(d), "S", base, base + timedelta(3), base + timedelta(3 + d), base + timedelta(5),
                         base + timedelta(5)) for d in (0, 0, 0, 0, 0, 1, 1, 2, 4, 6)])

    def road(self, eta):
        return data.Inbound("i", "on the road", "SH", "PO", "S", "P", 1, 1, FRI, eta)

    def test_plan_uses_the_delay_that_covered_eight_of_ten(self):
        self.assertEqual(self.model.plan(self.road(FRI + timedelta(2)), FRI), (FRI + timedelta(4), True))

    def test_overdue_goods_are_judged_by_equally_late_ones(self):
        day, known = self.model.plan(self.road(FRI - timedelta(3)), FRI)
        self.assertEqual((day, known), (FRI + timedelta(3), True))

    def test_longer_than_ever_has_no_precedent(self):
        self.assertFalse(self.model.plan(self.road(FRI - timedelta(6)), FRI)[1])

    def test_plan_is_never_in_the_past(self):
        w = data.load_csv(CSV)
        model = suppliers.ArrivalModel(w.receipts)
        self.assertTrue(all(model.plan(i, FRI)[0] > FRI for i in w.inbound))


class Humidity(unittest.TestCase):
    def test_formula_reproduces_the_recorded_humidity(self):
        # Held at the outdoor temperature, a "zone" must give back what the station measured.
        for _, temp, dew, rh in humidity.load_weather(ROOT / "data_ext/weather_kmdt_2025-12.csv"):
            self.assertAlmostEqual(humidity.zone_rh(dew, temp), rh, delta=1.0)

    def test_damp_cold_air_is_dry_once_warm(self):
        self.assertLess(humidity.zone_rh(29, 60), 35)   # 96% outside at 30 F

    def test_storm_of_december_18_is_found(self):
        hours = replay(humidity.load_weather(ROOT / "data_ext/weather_kmdt_2025-12.csv"))
        zones = humidity.load_zones(ROOT / "data_ext/storage_zones.csv")
        first = humidity.alerts(hours, zones)[0]
        self.assertEqual((first["zone"], first["starts"].date()), ("DOCK", date(2026, 12, 18)))

    def test_one_storm_is_one_action(self):
        hours = replay(humidity.load_weather(ROOT / "data_ext/weather_kmdt_2025-12.csv"))
        waves = actions.group(humidity.alerts(hours, humidity.load_zones(ROOT / "data_ext/storage_zones.csv")))
        self.assertEqual([len(w) for w in waves], [3, 1])

    def test_outdoor_rule_cries_wolf(self):
        hours = humidity.load_weather(ROOT / "data_ext/weather_kmdt_2025-12.csv")
        self.assertEqual(humidity.false_alarm_check(hours, 50), {"days": 31, "outdoor_rule": 30, "zone_rule": 3})


class CrunchCo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = data.load_csv(CSV)
        cls.model = suppliers.ArrivalModel(cls.w.receipts)

    def test_supplier_scorecard_recount(self):
        wanted = {r["ID"]: r["RequestedDeliveryDate"] for r in raw("purchaseOrders.csv")}
        order = {r["ShipmentId"]: r["OrderId"] for r in raw("supplyShipmentLines.csv")}
        n, late = defaultdict(int), defaultdict(int)
        for s in raw("supplyShipments.csv"):
            if s["DeliveryDate"]:
                n[s["SupplierId"]] += 1
                late[s["SupplierId"]] += s["DeliveryDate"][:10] > wanted[order[s["ID"]]][:10]
        card = suppliers.scorecard(self.w.receipts)
        self.assertEqual({k: (v["shipments"], v["late"]) for k, v in card.items()},
                         {k: (n[k], late[k]) for k in n})
        self.assertEqual((n["SUP-0005"], late["SUP-0005"]), (267, 108))

    def test_open_baskets_recount(self):
        sent = defaultdict(float)
        for r in raw("salesShipmentLines.csv"):
            sent[r["OrderLineId"]] += float(r["Quantity"])
        closed = {r["ID"] for r in raw("salesOrders.csv") if r["Status"] == "Closed"}
        left = sum(float(r["Quantity"]) - sent[r["ID"]] for r in raw("salesOrderLines.csv")
                   if r["OrderId"] not in closed)
        self.assertEqual(sum(s.open_qty for s in self.w.sales_lines), left)

    def test_lot_api_against_every_product_recount(self):
        for p in self.w.names:
            good = [r for r in raw("productInventory.csv") if r["ProductId"] == p and float(r["Quantity"]) > 0
                    and datetime.fromisoformat(r["ExpirationDate"]).date() > FRI + timedelta(21)]
            soonest = min((r["ExpirationDate"][:10] for r in good), default=None)
            want = {r["id"] for r in good if r["ExpirationDate"][:10] == soonest}   # two lots can tie
            picks, _ = lots.next_lot(self.w.lots, p, FRI)
            self.assertEqual(bool(picks), bool(want))
            if picks:
                self.assertIn(picks[0][0].uid, want)

    def test_revenue_adds_up_to_the_order_book(self):
        self.assertAlmostEqual(sum(self.w.revenue.values()),
                               sum(float(r["OrderValue"]) for r in raw("salesOrders.csv")), places=2)

    def test_packing_never_uses_more_than_the_shelf(self):
        packed, blocked = plan.pack_today(self.w, MON)
        used = defaultdict(float)
        for _, parts in packed:
            for taken in parts.values():
                for uid, n in taken:
                    used[uid] += n
        stock = {l.uid: l for l in self.w.lots}
        for uid, n in used.items():
            self.assertLessEqual(n, stock[uid].qty)
            self.assertTrue(lots.shippable(stock[uid], MON))
        due = sum(s.open_qty for s in self.w.sales_lines if s.ship_by <= MON)
        self.assertEqual(len(packed) + len(blocked), due)

    def test_a_blocked_basket_really_cannot_be_packed(self):
        packed, blocked = plan.pack_today(self.w, MON)
        shelf = plan.Shelf(self.w.lots)
        for s, _ in packed:
            shelf.pack(self.w.bom[s.product], MON)
        for s, _ in blocked:
            self.assertIsNone(shelf.pack(self.w.bom[s.product], MON)[0])

    def test_most_value_beats_every_mix_by_brute_force(self):
        best = plan.most_value(self.w, MON)
        self.assertEqual(best["scarce"], ["PART001"])
        due, value = defaultdict(int), {}
        for s in self.w.sales_lines:
            if s.ship_by <= MON:
                due[s.product] += int(s.open_qty)
                value[s.product] = s.unit_value
        canes = {b: int(self.w.bom[b].get("PART001", 0)) for b in due}
        users = [b for b in due if canes[b]]
        rest = sum(due[b] * value[b] for b in due if not canes[b])
        top = max(sum(n * value[b] for n, b in zip(mix, users))
                  for mix in itertools.product(*(range(due[b] + 1) for b in users))
                  if sum(n * canes[b] for n, b in zip(mix, users)) <= 70)
        self.assertAlmostEqual(best["value"], rest + top, places=2)

    def test_late_trucks_never_help(self):
        late = [r["late_baskets"] for r in plan.slip_table(self.w, self.model, FRI, MON, END)]
        self.assertEqual(late, sorted(late))

    def test_every_action_points_at_records(self):
        todo = actions.monday_list(self.w, FRI, MON, END)
        self.assertEqual([t["verb"] for t in todo], ["PACK", "CHASE", "CALL", "PULL", "BUY"])
        self.assertTrue(all(t["records"] and t["why"] for t in todo))

    def test_late_orders_split(self):
        k = kpis.dashboard(self.w, FRI, MON)
        self.assertEqual(k["late_orders"], k["late_orders_on_a_truck"] + k["late_orders_in_the_building"])
        status = [r["Status"] for r in raw("salesOrders.csv")
                  if r["Status"] != "Closed" and r["RequestedDeliveryDate"][:10] < "2026-12-11"]
        self.assertEqual((k["late_orders"], k["late_orders_on_a_truck"]), (len(status), status.count("FullShip")))


if __name__ == "__main__":
    unittest.main()
