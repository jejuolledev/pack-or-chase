# Pack or Chase

## TL;DR

Sam runs the CrunchCo warehouse. On Monday, December 14, 2026, 202 gift baskets had to leave by the end of the day. Pack or Chase tells him that 166 can be packed now and which lots to pick. The other 36 are waiting for candy canes, so it lists the trucks that carry them and the day each one is likely to arrive, based on that supplier's past deliveries.

It runs inside InterSystems Supply Chain Orchestrator (SCO). The contest data is loaded into `SC_Data`, supplier lateness is a KPI on SCO's `SupplyShipmentCube`, and every line of the to-do list is an SCO issue that Sam closes from the first screen with a note.

![First screen](docs/first_screen.png)

## For judges

| | |
|---|---|
| Install | `git clone https://github.com/jejuolledev/pack-or-chase && cd pack-or-chase && ./setup.sh` |
| First screen | http://localhost:52773/packlist/index.html |
| API documentation, generated from the routes | http://localhost:52773/packlist/docs.html |
| Video | https://youtu.be/1WoFFWchWTs |
| Windows without `sh` | `docker compose up -d --build`, then open the first screen after about a minute |
| Logic without Docker | `./scripts/fetch_dataset.sh && PYTHONPATH=python python3 -m packlist data/crunchco` |

`setup.sh` builds one image on top of `intersystems/supplychainorchestrator-community:2026.1-1.7.3`, starts SCO, the web gateway and a small mock weather service, and waits until the API answers. On an Apple M-series laptop with the SCO image already pulled, a clean clone took about 2 minutes from `./setup.sh` to the first screen. No `sudo` is needed on macOS. The build needs outbound access to containers.intersystems.com, GitHub (IPM release) and raw.githubusercontent.com (the contest CSV files at a fixed commit, so the CSVs are not stored here). Only port 52773 is published; if a local IRIS already uses it, change the left side of `"52773:80"` in `docker-compose.yml`. In the code, `PackList` and `/packlist` are this app's package and URL names.

## What Sam does on Monday morning

1. He opens the first screen. The top line says **PACK: 166 baskets can be packed now**, with a pick list that takes the oldest lot that can still ship.
2. **CHASE** says 36 baskets are short of 63 candy canes. Going by each supplier's record, 7 trucks carrying candy canes should be on the dock by Monday; the 3 most overdue are 6 days past their ETA, and any one of them frees all 36. It also offers two ways to share the stock that is left: earliest order first (166 baskets, $8,228) or the most valuable mix (170 baskets, $8,898).
3. **CALL** lists 8 deliveries that are already as late as that supplier has ever been. Past data can no longer predict them, so someone has to phone.
4. **PULL** shows 7,691 expired units still counted as stock, and 3,457 more that crossed the 3-week line over the weekend.
5. **COVER** warns that damp air arrives on Friday evening, December 18, and lists each storage zone with the parts and units stored there. In the Docker demo the weather comes from a mock service that replays the hours recorded in December 2025 in weather.gov's forecast format; set `WEATHER_URL=nws` for the live forecast.
6. **BUY** lists the parts that run out before January 31 even if every open order arrives.
7. When a line is handled, Sam types what he did and presses **Mark done in SCO**. The issue is closed in SCO with his note. Running the sync again keeps it closed.

## The four tasks

| Task | Where | SCO features used |
|---|---|---|
| 1. Supplier on-time KPI | `SupplierLateDeliveries` KPI defined through SCO's KPI service on `SupplyShipmentCube` (delivered shipments, late = arrived after the delivery date requested on the purchase order, which is the cube's own `Late` status; broken down by supplier). The first screen shows the per-supplier table, computed from `SC_Data`, and the total read from the cube; the two agree. `GET /packlist/api/suppliers` also returns the same split against the supplier's own promise date. | Analytics cube, Business KPI |
| 2. Next expiring lot | `GET /packlist/api/lots/next?product=PART004&qty=500&on=2026-12-14` returns the next lot, a pick list across lots when `qty` is given, and every skipped lot with its reason (`expired`, `expires within 3 weeks`, `empty`). Unknown product: 404. Bad date: 400. | REST API on SC_Data |
| 3. Humidity alerts | The weather is read from a mock service in weather.gov's format (or live weather.gov with `WEATHER_URL=nws`), stored in `PackList_Data.WeatherHour`, turned into zone humidity from the dew point, and written as a `Humidity` issue. | Data integration, Issue management |
| 4. Dashboard | `/packlist/index.html`: to-do list on top, then stock that can ship, % of stock expiring within 3 weeks, late sales orders, revenue by product, supplier on-time table and the lot lookup. | Issues, KPI, REST |

## What we found in the data

**Stock that cannot ship.** The warehouse holds 122,783 units. On December 14 only 49,666 can go into a basket; the rest has expired or expires within three weeks. Three parts look fine against their reorder line until you count only what can ship:

| Part | On hand | Reorder at | Can ship |
|---|---:|---:|---:|
| Gingerbread Cookies (10 ct) | 713 | 580 | 140 |
| Gingerbread House Kit | 1,596 | 950 | 480 |
| Dark Chocolate Santas | 970 | 620 | 380 |

**Two ways to count "late".** Against the delivery date requested on the purchase order, Prairie Crunch Snacks was on time 59.6% of the time and Ribbon & Box Packaging 97.4%. Against the supplier's own promise date, all six fall between 55.6% and 67.0%, which does not help Sam decide whom to call. The KPI uses the requested delivery date on the purchase order.

**Planning on ETA alone misses.** For each truck, the app plans on its ETA plus the delay that covered 8 of 10 past deliveries from that supplier. We checked this on the 548 shipments sent from November 30 to December 4, learning only from deliveries received before November 30. 397 arrived by the planned day; 314 arrived by their ETA.

**Outdoor humidity is a poor winter alarm.** With the hourly weather recorded at Harrisburg International Airport in December 2025, outdoor humidity went over 65% on 30 of 31 days. Cold air holds little water and dries out as it warms indoors, so the app uses the dew point to compute the humidity the same air would have at each zone's temperature. For an aisle kept at 50 °F, that leaves 3 days.

## How it decides

No language model is involved in the decisions. The rules are short and live in [`python/packlist`](python/packlist).

1. A lot can ship if it has more than 21 days left. Lots that expire first are used first.
2. Baskets due by today are packed in order of requested ship date, then requested delivery date, then order line ID. Sam can pick the most valuable mix instead.
3. A truck's planned arrival is its ETA plus the supplier's 80th-percentile delay. If the truck is already as late as that supplier has ever been, it goes under CALL.
4. A storage zone is at risk when outside air, warmed to the zone's temperature, would be above 65% relative humidity for 2 hours or more.

## Architecture

```
contest CSVs --(Embedded Python loader)--> SC_Data tables --> SupplyShipmentCube --> SCO KPIs
weather mock / weather.gov --> PackList_Data.WeatherHour --+
SC_Data --(packlist, Embedded Python)-----------------------+--> to-do list --> SCO issues (SC_Data.Issue)
                                                                      |
              /packlist/api (PackList.REST) <-------------------------+--> /packlist/index.html
              /packlist/api/openapi.json, generated from the route table --> /packlist/docs.html
```

`PackList.REST` only routes requests. The work is done in Python inside IRIS (`packlist.service`), which reads `SC_Data` with SQL and calls SCO's issue and KPI classes through `PackList.Setup`.

## Extra dataset

CrunchCo's files have no humidity and no storage layout. [`data_ext`](data_ext/README.md) adds recorded hourly weather for December 2025 (real, from the Iowa Environmental Mesonet ASOS archive) and three storage zones with their temperatures (made up; replace them with the real layout).

## Assumptions

- Stock and orders are as of December 11, 2026, the date given by the contest. Sam plans for Monday, December 14.
- New deliveries are treated as fresh, because inbound shipments carry no expiry date.
- The zone humidity is an upper bound: it assumes outside air fills the zone.
- The demo web application allows unauthenticated access so judges can click through without a password. Do not deploy it this way with real data.
- SCO keeps 128 characters of issue description and 512 of issue data, so each issue holds the summary and points back to `/packlist/api/today` for the full records.

## Bonuses

| Bonus Title | Proof | Added |
|---|---|---|
| Build Your Own Dataset | [`data_ext/`](data_ext/README.md): recorded weather and storage zones, used for task 3 | + |
| Business Intelligence Visualization | [`bi/`](bi/README.md): Tableau workbook on live SCO data over JDBC. Dashboard "Whom to call": late vs on-time shipments per supplier, click a supplier to list its late shipments with hours late | + |
| Embedded Python | [`python/packlist`](python/packlist) runs inside IRIS: CSV to `SC_Data` loader, planning, lots, issues (`PackList.Setup.Py`) | + |
| Docker Container Usage | [`Dockerfile`](Dockerfile), [`docker-compose.yml`](docker-compose.yml), [`setup.sh`](setup.sh) | + |
| IPM Package Deployment | [`module.xml`](module.xml). In an SCO instance with IPM: `zpm "load /path/to/pack-or-chase"`. Check: `zpm "list"` shows `pack-or-chase`, and `/packlist/api/openapi.json` answers. After the Open Exchange release: `zpm "install pack-or-chase"` | + |
| Implement an InterSystems Community Idea | [DPI-I-767 Automatically Expose Interactive API Documentation](https://ideas.intersystems.com/ideas/DPI-I-767): `/packlist/api/openapi.json` is built from the `UrlMap` and method comments at request time, and `/packlist/docs.html` lets Sam's IT person try each call | + |
| Find a bug in Supply Chain Orchestrator | 1. [#116](https://github.com/intersystems-community/sco-bug-reports/issues/116) Data API PATCH refuses `lineItems` on purchase orders, sales orders and supply shipments. 2. [#117](https://github.com/intersystems-community/sco-bug-reports/issues/117) `IssueApiImpl` create/update/sync return a JSON string instead of `%DynamicObject` | + |
| Complete the Survey | Submitted on December 19, 2026 | + |
| First Article on Developer Community | https://community.intersystems.com/post/outdoor-humidity-flagged-30-31-december-days-damp-dew-point-flagged-3 | + |
| Second Article on Developer Community | https://community.intersystems.com/post/6-sco-issues-and-2-kpis-created-install-time-embedded-python-what-broke-and-how-i-fixed-it | + |
| Video | https://youtu.be/1WoFFWchWTs | + |

## Tests

```
python3 -m unittest discover -s tests
```

Several tests recount the answer from the raw CSV files without using the app's own code. Inside the container, the plan built from `SC_Data` was compared field by field with the plan built from the CSV files, and they matched.

## How it was made

Jungkil Bae decided what to build and checked the results. Claude Code wrote much of the code.

## License

MIT, see [LICENSE](LICENSE). The contest dataset is downloaded from its own repository and is not included here.
