#!/bin/sh
# Download the CrunchCo CSV files from the contest repository at a fixed commit.
set -e
COMMIT=90f15b90705043aab2cd79092db925acc3604a62
OUT="$(cd "$(dirname "$0")/.." && pwd)/data/crunchco"
mkdir -p "$OUT"
for f in BOM carriers customers demandPlan inventoryThresholds locations productInventory products \
  purchaseOrderLines purchaseOrders salesOrderLines salesOrders salesShipmentLines salesShipments \
  suppliers supplyShipmentLines supplyShipments; do
  curl -fsSL "https://raw.githubusercontent.com/isc-chlangle/sc-developer-contest-setup/$COMMIT/dataset/$f.csv" -o "$OUT/$f.csv"
done
echo "Saved 17 files to $OUT"
