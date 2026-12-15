"""Load the CrunchCo CSV files into the SC_Data tables of Supply Chain Orchestrator.

Runs inside IRIS (Embedded Python). The contest CSV headers do not match the SC_Data
column names, so each file gets a small map: CSV header -> SC_Data column.
Loading is idempotent: the tables are emptied first, then filled.
"""
import csv
import os

# file -> (table, {csv header: column}, {column: kind}); kinds: ts, num, bit
MAPS = {
    "locations": ("SC_Data.Location", {
        "ID": "uid", "Name": "name", "Type": "type", "Status": "status", "Street": "street",
        "City": "city", "State": "stateProvince", "Country": "country", "Zip": "postalCode",
        "Coordinates": "coordinates"}, {}),
    "products": ("SC_Data.Product", {
        "ID": "uid", "Name": "name", "Type": "type", "Brand": "productBrand",
        "Category": "productCategory", "Family": "productFamily"}, {}),
    "suppliers": ("SC_Data.Supplier", {
        "ID": "uid", "Name": "name", "Type": "type", "Status": "status",
        "PrimaryLocation": "primaryLocationId"}, {}),
    "customers": ("SC_Data.Customer", {
        "ID": "uid", "Name": "name", "Type": "type", "Status": "status",
        "PrimaryLocation": "primaryLocationId"}, {}),
    "carriers": ("SC_Data.Carrier", {
        "ID": "uid", "Name": "name", "Type": "type", "Status": "status"}, {}),
    "BOM": ("SC_Data.BOM", {
        "bomid": "uid", "ProductId": "productId", "ItemId": "itemId",
        "Parent Item Id": "parentItemId", "Quantity": "quantity",
        "Unit of Measure": "unitOfMeasure", "Is Alternate": "isAlternate",
        "SubstituteFor": "substituteFor"}, {"quantity": "num", "isAlternate": "bit"}),
    "inventoryThresholds": ("SC_Data.InventoryThreshold", {
        "id": "uid", "LocationId": "siteLocationId", "ProductId": "productId",
        "UpperThreshold": "quantityUpperThreshold", "LowerThreshold": "quantityLowerThreshold"},
        {"quantityUpperThreshold": "num", "quantityLowerThreshold": "num"}),
    "productInventory": ("SC_Data.ProductInventory", {
        "id": "uid", "LocationId": "siteLocationId", "ProductId": "productId",
        "Quantity": "quantity", "UoM": "quantityUom", "ExpirationDate": "expirationDate"},
        {"quantity": "num", "expirationDate": "ts"}),
    "demandPlan": ("SC_Data.DemandPlan", {
        "ID": "uid", "Product": "productId", "Location": "locationId", "StartDate": "startDate",
        "PeriodLength": "timeFrameDays", "Quantity": "quantity", "QuantityUOM": "quantityUom"},
        {"startDate": "ts", "timeFrameDays": "num", "quantity": "num"}),
    "purchaseOrders": ("SC_Data.PurchaseOrder", {
        "ID": "uid", "SupplierId": "supplierId", "Status": "orderStatus",
        "PlacedDate": "orderPlacedDate", "ShipTo": "shipToLocationId", "OrderValue": "orderValue",
        "ValueCurrency": "orderCurrency", "RequestShipDate": "requestedShipDate",
        "RequestedDeliveryDate": "requestedDeliveryDate"},
        {"orderPlacedDate": "ts", "orderValue": "num", "requestedShipDate": "ts",
         "requestedDeliveryDate": "ts"}),
    "purchaseOrderLines": ("SC_Data.PurchaseOrderLine", {
        "ID": "uid", "OrderId": "purchaseOrderId", "lineNumber": "lineNumber",
        "ProductId": "productId", "Quantity": "quantity", "UoM": "unitOfMeasure",
        "Status": "status", "Value": "value", "Currency": "valueCurrency"},
        {"quantity": "num", "value": "num"}),
    "salesOrders": ("SC_Data.SalesOrder", {
        "ID": "uid", "CustomerId": "customerId", "Status": "orderStatus",
        "PlacedDate": "orderPlacedDate", "ShipTo": "shipToLocationId", "OrderValue": "orderValue",
        "ValueCurrency": "orderCurrency", "RequestShipDate": "requestedShipDate",
        "RequestedDeliveryDate": "requestedDeliveryDate", "CommittedShipDate": "committedShipDate",
        "CommittedDeliveryDate": "committedDeliveryDate"},
        {"orderPlacedDate": "ts", "orderValue": "num", "requestedShipDate": "ts",
         "requestedDeliveryDate": "ts", "committedShipDate": "ts", "committedDeliveryDate": "ts"}),
    "salesOrderLines": ("SC_Data.SalesOrderLine", {
        "ID": "uid", "OrderId": "salesOrderId", "lineNumber": "lineNumber",
        "ProductId": "productId", "Quantity": "quantity", "UoM": "unitOfMeasure",
        "Status": "status", "Value": "value", "Currency": "valueCurrency"},
        {"quantity": "num", "value": "num"}),
    "supplyShipments": ("SC_Data.SupplyShipment", {
        "ID": "uid", "SupplierId": "supplierId", "Status": "status", "CarrierID": "carrierId",
        "OriginId": "originLocationId", "DestinationId": "destinationLocationId",
        "ShipDate": "actualShipDate", "ETA": "estimatedTimeOfArrival",
        "DeliveryDate": "actualTimeOfArrival", "RequestedDeliveryDate": "requestedTimeOfArrival",
        "CommittedDeliveryDate": "committedTimeOfArrival", "TransportMode": "transportMode",
        "LatestCoordinate": "latestCoordinate"},
        {"actualShipDate": "ts", "estimatedTimeOfArrival": "ts", "actualTimeOfArrival": "ts",
         "requestedTimeOfArrival": "ts", "committedTimeOfArrival": "ts"}),
    "supplyShipmentLines": ("SC_Data.SupplyShipmentLine", {
        "ID": "uid", "ShipmentId": "supplyShipmentId", "lineNumber": "lineNumber",
        "OrderLineId": "purchaseOrderLineId", "OrderId": "purchaseOrderId",
        "OrderLineNumber": "purchaseOrderLineNumber", "ProductId": "productId",
        "Quantity": "quantityShipped", "UoM": "unitOfMeasure"}, {"quantityShipped": "num"}),
    "salesShipments": ("SC_Data.SalesShipment", {
        "ID": "uid", "CustomerId": "customerId", "Status": "status", "CarrierID": "carrierId",
        "OriginId": "originLocationId", "DestinationId": "destinationLocationId",
        "ShipDate": "actualShipDate", "ETA": "estimatedTimeOfArrival",
        "DeliveryDate": "actualTimeOfArrival", "RequestedDeliveryDate": "requestedTimeOfArrival",
        "CommittedDeliveryDate": "committedTimeOfArrival", "TransportMode": "transportMode",
        "LatestCoordinate": "latestCoordinate"},
        {"actualShipDate": "ts", "estimatedTimeOfArrival": "ts", "actualTimeOfArrival": "ts",
         "requestedTimeOfArrival": "ts", "committedTimeOfArrival": "ts"}),
    "salesShipmentLines": ("SC_Data.SalesShipmentLine", {
        "ID": "uid", "ShipmentId": "salesShipmentId", "lineNumber": "lineNumber",
        "OrderLineId": "salesOrderLineId", "OrderId": "salesOrderId",
        "OrderLineNumber": "salesOrderLineNumber", "ProductId": "productId",
        "Quantity": "quantityShipped", "UoM": "unitOfMeasure"}, {"quantityShipped": "num"}),
}


def convert(value, kind):
    value = (value or "").strip()
    if value == "":
        return ""   # an empty string is SQL NULL in IRIS; Python None breaks %DateTime fields
    if kind == "num":
        return float(value)
    if kind == "bit":
        return 1 if value.upper() in ("YES", "Y", "TRUE", "1") else 0
    if kind == "ts":
        return value if len(value) > 10 else value + " 00:00:00"
    return value


def rows(folder, name):
    with open(os.path.join(folder, name + ".csv"), newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def load(folder):
    """Fill SC_Data from the CSV folder. Returns {table: rows loaded}."""
    import iris
    counts = {}
    # Foreign keys link the tables, so empty them children first.
    for table, _, _ in reversed(list(MAPS.values())):
        if next(iris.sql.exec(f"SELECT COUNT(*) FROM {table}"))[0]:
            iris.sql.exec(f"DELETE FROM {table}")
    for name, (table, cols, kinds) in MAPS.items():
        data = rows(folder, name)
        heads = list(cols)
        sql = f"INSERT INTO {table} ({', '.join(cols[h] for h in heads)}) VALUES ({', '.join('?' * len(heads))})"
        try:
            stmt = iris.sql.prepare(sql)
        except Exception as e:
            raise RuntimeError(f"{table}: {e} ({getattr(e, 'sqlcode', '')} {getattr(e, 'message', '')})") from e
        for r in data:
            try:
                stmt.execute(*[convert(r.get(h), kinds.get(cols[h])) for h in heads])
            except Exception as e:
                raise RuntimeError(f"{name}.csv row {r.get(heads[0])} -> {table}: {e} "
                                   f"({getattr(e, 'sqlcode', '')} {getattr(e, 'message', '')})") from e
        counts[table] = len(data)
    return counts


FILES = list(MAPS)


def fetch(folder, commit):
    """Download the contest CSV files (fixed commit) unless they are already there."""
    import urllib.request
    os.makedirs(folder, exist_ok=True)
    base = f"https://raw.githubusercontent.com/isc-chlangle/sc-developer-contest-setup/{commit}/dataset/"
    for name in FILES:
        path = os.path.join(folder, name + ".csv")
        if not os.path.exists(path) or os.path.getsize(path) == 0:
            urllib.request.urlretrieve(base + name + ".csv", path)


def load_from(root, commit):
    folder = os.path.join(root, "data", "crunchco")
    fetch(folder, commit)
    import json
    return json.dumps(load(folder))
