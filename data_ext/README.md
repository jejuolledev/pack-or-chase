# Extra data

CrunchCo's files have one warehouse location and no humidity data, so this folder adds two files.

- `weather_kmdt_2025-12.csv`: hourly temperature, dew point and relative humidity recorded at Harrisburg International Airport (station MDT, about 8 km from the CrunchCo warehouse coordinates) from December 1 to 31, 2025, in local time. Downloaded on December 3, 2026 from the [Iowa Environmental Mesonet ASOS archive](https://mesonet.agron.iastate.edu/request/download.phtml). The replay mode shows these hours on the December 2026 calendar.
- `storage_zones.csv`: three storage zones with a temperature and the parts kept there. **We made these up.** CrunchCo's data does not say where each part is stored. Replace them with the real layout.

The 65% limit comes from the World Food Logistics Organization's *Commodity Storage Manual*, chapter [Candy](https://www.gcca.org/system/files/Candy_4_0.pdf) (revised 2008): candies "should at no time be higher than 65% RH". The manual covers candy. Using the same limit for cookies and popcorn is our choice.
