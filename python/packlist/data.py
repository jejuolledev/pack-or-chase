"""Read the CrunchCo tables into plain dataclasses.

Everything downstream works on these objects. `load_csv` fills them from the contest
CSV files; inside IRIS a second loader fills the same objects from SC_Data with SQL.
"""
import csv
import os
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime

CLOSED = "Closed"


def day(text):
    """Dates come as '2026-12-11' or '2026-12-11 09:00:00'. We plan in whole days."""
    text = (text or "").strip()
    return datetime.strptime(text[:10], "%Y-%m-%d").date() if text else None


@dataclass
class Lot:
    uid: str
    product: str
    qty: float
    expires: date


@dataclass
class SalesLine:
    uid: str
    order: str
    customer: str
    product: str
    open_qty: float      # ordered minus shipped
    unit_value: float
    ship_by: date        # RequestShipDate: when it has to leave the building
    wanted: date         # RequestedDeliveryDate: when the store asked for it


@dataclass
class Inbound:
    """One product on one purchase order line that has not been received yet."""
    uid: str             # supply shipment line, or purchase order line if not shipped
    kind: str            # 'on the road' or 'not shipped'
    shipment: str        # '' when not shipped
    po: str
    supplier: str
    product: str
    qty: float
    cost: float
    wanted: date         # RequestedDeliveryDate on the purchase order
    eta: date            # None when not shipped
    sent: date = None    # ShipDate, None when not shipped


@dataclass
class Receipt:
    """A supply shipment that has already been delivered."""
    uid: str
    supplier: str
    shipped: date
    eta: date
    delivered: date
    wanted: date
    committed: date


@dataclass
class Warehouse:
    names: dict = field(default_factory=dict)
    supplier_names: dict = field(default_factory=dict)
    customer_names: dict = field(default_factory=dict)
    bom: dict = field(default_factory=dict)          # basket -> {part: qty}
    lots: list = field(default_factory=list)
    reorder_at: dict = field(default_factory=dict)   # product -> LowerThreshold
    sales_lines: list = field(default_factory=list)  # only lines with something left to ship
    orders: dict = field(default_factory=dict)       # order uid -> (status, wanted date)
    revenue: dict = field(default_factory=dict)      # basket -> value of all order lines
    inbound: list = field(default_factory=list)
    receipts: list = field(default_factory=list)
    demand: list = field(default_factory=list)       # (basket, start, days, qty)


def _rows(folder, name):
    with open(os.path.join(folder, name), newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


class _CsvSource:
    def __init__(self, folder):
        self.folder = folder

    def rows(self, name):
        return _rows(self.folder, name + ".csv")


def load_csv(folder):
    return _load(_CsvSource(folder))


def _load(src):
    w = Warehouse()
    w.names = {r["ID"]: r["Name"] for r in src.rows("products")}
    w.supplier_names = {r["ID"]: r["Name"] for r in src.rows("suppliers")}
    w.customer_names = {r["ID"]: r["Name"] for r in src.rows("customers")}
    for r in src.rows("BOM"):
        w.bom.setdefault(r["ProductId"], {})[r["ItemId"]] = float(r["Quantity"])
    w.reorder_at = {r["ProductId"]: float(r["LowerThreshold"])
                    for r in src.rows("inventoryThresholds")}
    w.lots = [Lot(r["id"], r["ProductId"], float(r["Quantity"]), day(r["ExpirationDate"]))
              for r in src.rows("productInventory")]
    w.demand = [(r["Product"], day(r["StartDate"]), int(r["PeriodLength"]), float(r["Quantity"]))
                for r in src.rows("demandPlan")]

    # A partly shipped line also has shipment rows with quantity 0, so add up the
    # quantities. Counting rows would mark unshipped baskets as gone.
    shipped = defaultdict(float)
    for r in src.rows("salesShipmentLines"):
        shipped[r["OrderLineId"]] += float(r["Quantity"])
    orders = {r["ID"]: r for r in src.rows("salesOrders")}
    w.orders = {k: (r["Status"], day(r["RequestedDeliveryDate"])) for k, r in orders.items()}
    for r in src.rows("salesOrderLines"):
        qty, value = float(r["Quantity"]), float(r["Value"])
        w.revenue[r["ProductId"]] = w.revenue.get(r["ProductId"], 0.0) + value
        left = qty - shipped[r["ID"]]
        o = orders[r["OrderId"]]
        if left > 0 and o["Status"] != CLOSED:
            w.sales_lines.append(SalesLine(
                r["ID"], r["OrderId"], o["CustomerId"], r["ProductId"], left, value / qty,
                day(o["RequestShipDate"]), day(o["RequestedDeliveryDate"])))
    w.sales_lines.sort(key=lambda s: (s.ship_by, s.wanted, s.uid))

    pos = {r["ID"]: r for r in src.rows("purchaseOrders")}
    po_lines = {r["ID"]: r for r in src.rows("purchaseOrderLines")}
    ships = {r["ID"]: r for r in src.rows("supplyShipments")}
    sent = defaultdict(float)
    for r in src.rows("supplyShipmentLines"):
        sent[r["OrderLineId"]] += float(r["Quantity"])
        s = ships[r["ShipmentId"]]
        if not s["DeliveryDate"]:
            pl = po_lines[r["OrderLineId"]]
            qty = float(r["Quantity"])
            w.inbound.append(Inbound(
                r["ID"], "on the road", s["ID"], r["OrderId"], s["SupplierId"], r["ProductId"],
                qty, qty * float(pl["Value"]) / float(pl["Quantity"]),
                day(pos[r["OrderId"]]["RequestedDeliveryDate"]), day(s["ETA"]), day(s["ShipDate"])))
    for r in po_lines.values():
        po, left = pos[r["OrderId"]], float(r["Quantity"]) - sent[r["ID"]]
        if left > 0 and po["Status"] != CLOSED:
            w.inbound.append(Inbound(
                r["ID"], "not shipped", "", po["ID"], po["SupplierId"], r["ProductId"],
                left, left * float(r["Value"]) / float(r["Quantity"]),
                day(po["RequestedDeliveryDate"]), None))
    w.receipts = [Receipt(s["ID"], s["SupplierId"], day(s["ShipDate"]), day(s["ETA"]),
                          day(s["DeliveryDate"]), day(s["RequestedDeliveryDate"]),
                          day(s["CommittedDeliveryDate"]))
                  for s in ships.values() if s["DeliveryDate"]]
    return w


def _iris_rows(sql):
    """SC_Data rows as dicts keyed by the CSV header names, so load_csv's logic is reused."""
    import iris
    rs = iris.sql.exec(sql)
    return [list("" if v is None else str(v) for v in row) for row in rs]


def _table(table, cols):
    """Read `table` and return rows keyed by CSV header. cols: {csv header: SC_Data column}."""
    heads = list(cols)
    sql = f"SELECT {', '.join(cols[h] for h in heads)} FROM {table}"
    return [dict(zip(heads, r)) for r in _iris_rows(sql)]


def load_iris():
    """Same Warehouse as load_csv, read from the SC_Data tables inside IRIS."""
    from .sco_load import MAPS

    class _Source:
        def rows(self, name):
            table, cols, _ = MAPS[name]
            out = _table(table, cols)
            for r in out:   # numbers come back as '10' or '10.5'; dates as '2026-12-11 00:00:00'
                for k, v in r.items():
                    if v.endswith(".0") and v[:-2].lstrip("-").isdigit():
                        r[k] = v[:-2]
            return out
    return _load(_Source())
