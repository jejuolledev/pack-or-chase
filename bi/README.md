# Whom should Sam call? (Tableau report on live SCO data)

`PackOrChase_WhomToCall.twb` is a Tableau Desktop workbook that reads SCO directly over JDBC. It has one dashboard, **Whom to call**:

- **Late by supplier** (left): delivered shipments per supplier, split into late (blue, arrived after the requested time) and on time (orange). Golden Oven Bakery and Prairie Crunch Snacks have the most late shipments. Click a bar to filter the list.
- **Late shipments** (right): the late shipments for the chosen supplier, with requested and actual arrival and hours late. The Supplier dropdown does the same filtering.

Sam picks the supplier with the longest late bar, opens its late shipments, and calls about the worst ones first.

![Dashboard](whom_to_call_dashboard.png)

Data: `SC_Data.SupplyShipment` joined to `SC_Data.Supplier` (custom SQL inside the workbook). In the demo data 1,667 shipments have an actual arrival and 286 of them are late. The contact and phone columns are empty in the demo supplier data, so they show Null.

## Connect it

1. Start the stack with port 1972 published:
   `docker compose -f docker-compose.yml -f bi/docker-compose.bi.yml up -d`
2. Put the InterSystems JDBC driver (`intersystems-jdbc-3.10.3.jar` from Maven Central) in `~/Library/Tableau/Drivers` (macOS) or `C:\Program Files\Tableau\Drivers` (Windows).
3. Open `PackOrChase_WhomToCall.twb` in Tableau Desktop (Free Edition works). Accept the custom SQL warning.
4. Log in with an IRIS user that can read namespace `SC`. URL: `jdbc:IRIS://localhost:1972/SC`.
