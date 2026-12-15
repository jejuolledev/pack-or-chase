<!-- DRAFT, December 3, 2026. Lines marked [TODO] describe things that do not exist yet.
     Before publishing: remove every [TODO], re-run every number, paste the same TL;DR on Open Exchange. -->

# Monday Pack List

## TL;DR

Sam runs the CrunchCo warehouse. On Monday, December 14, 2026, 202 gift baskets had to leave by the end of the day. This app tells him that 166 can be packed now and gives him the lots to pick. The other 36 are waiting for candy canes, and it shows which suppliers to call.

It runs on InterSystems Supply Chain Orchestrator. Late suppliers, expiring stock and damp air each end up as a line on one to-do list, and every line is an SCO issue with the records behind it.

![First screen](docs/first_screen.png)

## For judges

| | |
|---|---|
| Online demo, no install | [TODO] |
| Video, 3 minutes | [TODO] |
| Install | `git clone ... && cd monday-pack-list && ./setup.sh` [TODO] |
| First screen | `http://localhost:52773/packlist/` [TODO] |
| Logic without Docker | `./scripts/fetch_dataset.sh && PYTHONPATH=python python3 -m packlist data/crunchco` |

## The four tasks

| Task | What Sam gets | SCO features |
|---|---|---|
| 1. Supplier on-time KPI | On-time rate per supplier, and an arrival date he can plan on for each truck | Analytics cube, Business KPI [TODO] |
| 2. Next expiring lot | `GET /packlist/api/lots/next?product=PART004` returns the lot to use next and says why each earlier lot was skipped | REST API [TODO] |
| 3. Humidity alerts | An issue when outside air would push a storage zone over 65% humidity | Data Integration, Business KPI, Issue Management [TODO] |
| 4. Dashboard | One screen with the to-do list on top and the KPIs below | Business KPI, Dashboard [TODO] |

## What we found in the data

**Stock that cannot ship.** The warehouse holds 122,783 units. On December 14 only 49,666 of them can go into a basket, because the rest has expired or expires within three weeks. Three parts sit above their reorder line when you count everything and below it when you count what can ship:

| Part | On hand | Reorder at | Can ship |
|---|---:|---:|---:|
| Gingerbread Cookies (10 ct) | 713 | 580 | 140 |
| Gingerbread House Kit | 1,596 | 950 | 480 |
| Dark Chocolate Santas | 970 | 620 | 380 |

**Stock changes over the weekend.** Between Friday and Monday, 3,457 more units came within three weeks of their date. A list printed on Friday afternoon is already wrong, so the app plans for the day Sam is working, not the day the data was saved.

**Two ways to count "late".** Measured against the date on the purchase order, Prairie Crunch Snacks delivers on time 59.6% of the time and Ribbon & Box Packaging 97.4%. Measured against the supplier's own promise on the shipment, all six fall between 55.6% and 67.0%, so that number does not help Sam choose whom to call. The KPI uses the purchase order date.

**Outdoor humidity is a poor alarm in winter.** We took the hourly weather recorded at Harrisburg International Airport in December 2025. Outdoor humidity went over 65% on 30 of 31 days. Cold air holds little water, and most of that air turns dry once it warms up inside. The app uses the dew point to work out the humidity the same air would have at each zone's temperature. For an aisle kept at 50 °F, that leaves 3 days.

## How it decides

There is no language model in the decisions. The rules are short enough to read in [`python/packlist`](python/packlist).

1. A lot can ship if it has more than 21 days left. Lots that expire first are used first.
2. Baskets that had to leave by today are packed in order of their requested ship date. Sam can also see the mix that would bring in the most money ($8,898 against $8,228) and choose that one.
3. A truck's arrival date is its ETA plus the delay that covered 8 of 10 past deliveries from that supplier. We checked this on 548 shipments sent from November 30 to December 4, using only earlier deliveries to set the delays. The planned date held for 397 of them, and the ETA alone held for 314.
4. If a truck is already as late as that supplier has ever been, the app stops guessing and puts it under CALL.
5. For each truck that carries a missing part, the app works out how many waiting baskets that truck alone would free. Sam calls the top of that list first.

## Architecture

```
contest CSVs --setup.sh--> SC_Data tables --SQL--> packlist (Embedded Python) --> /packlist/api --> first screen
weather.gov or recorded hours --> Business Service --> zone humidity table ---^         |
SC_Data cubes --> Business KPIs --> SCO issues <----------------------------------------+
                                        +--> analysis process --> scenarios (the options Sam picks from)
```

[TODO: redraw once the container version runs.]

## Extra dataset

CrunchCo's files have no humidity and no storage layout. [`data_ext`](data_ext/README.md) adds recorded weather, which is real, and three storage zones, which we made up.

## Assumptions

- Stock and orders are as of December 11, 2026, the date given by the contest. Nothing that arrived over the weekend is counted.
- New deliveries are treated as fresh, because inbound shipments carry no expiry date.
- The zone humidity is an upper bound: it assumes outside air fills the zone.

## Bonuses

| Bonus | Where to look | Status |
|---|---|---|
| Build Your Own Dataset | `data_ext/` | Files ready, loading [TODO] |
| Embedded Python | `python/packlist` called from ObjectScript | [TODO] |
| Docker | `docker-compose.yml` | [TODO] |
| IPM package | `module.xml` | [TODO] |
| Business Intelligence visualization | Supplier and stock cubes on the dashboard | [TODO] |
| Community idea [DPI-I-767](https://ideas.intersystems.com/ideas/DPI-I-767) | `/packlist/docs`, API documentation built from the REST routes | [TODO] |
| Online demo, video, articles | Links in "For judges" | [TODO] |

## Tests

`python3 -m unittest discover -s tests`. Several tests recount the answer from the raw CSV files without using the app's own code.

## How it was made

Claude Code wrote much of the code. [TODO: one sentence from Jungkil on what he decided and what he changed.]

## License

MIT [TODO: add the file]. The contest dataset is downloaded from its own repository and is not included here.
