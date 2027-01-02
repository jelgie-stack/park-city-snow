# Park City Pow

A one-page, phone-friendly snow outlook for Park City, Utah: **https://parkcitypow.com/**

- **Next 15 days:** chance of snow each day (days 11–15 marked low confidence) and storm timing at the Park City Mountain summit (9,715 ft) and in town (7,000 ft), from 154 ensemble forecasts (ECMWF, ECMWF AI, GFS ensemble, Canada GEM) via [Open-Meteo](https://open-meteo.com).
- **Where it will snow:** a map of the National Weather Service's 1.5-mile forecast squares for about the next week, with seven places from Jupiter to Kimball Junction ranked ([api.weather.gov](https://www.weather.gov/documentation/services-web-api)). It opens on estimated snow depth on the ground, with a switch to the forecast. The depth is from NOAA's daily [SNODAS](https://nsidc.org/data/g02158) model (about 0.6-mile squares). Roads, resort edges and the reservoir are © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors.
- **This season:** Thaynes Canyon SNOTEL snowpack vs the 1991–2020 normal, with a 10-day projection ([NRCS](https://wcc.sc.egov.usda.gov/nwcc/site?sitenum=814)).
- **Snow on the ground:** daily snow depth at the same station, and how much of the snowpack’s water each of the biggest storms brought.
- **Trends:** arrows show how the forecast has moved since about a day earlier, using past `data.json` commits.
- **Longer range:** GFS ensemble weeks 1–4 and NOAA [Climate Prediction Center](https://www.cpc.ncep.noaa.gov/) outlooks.

The Share button sends a link to the page. Messaging apps show `share.png`, a picture of the latest forecast, as its preview.

## How it works

- `index.html`: the page (vanilla JS, no dependencies). It reads `data.json`. Google Analytics (`GA_ID`) counts page views, Share and tip-link clicks, sections seen and opened (`section_view`, `section_open`), switches of the snow map (`map_view`) and clicks to the data pages (`data_link_click`) on parkcitypow.com only, with no analytics cookies in the EEA, UK or Switzerland.
- `count.js`: the same counts for the data pages, plus clicks back to the forecast (`forecast_link_click`). Each data page loads it. The details sent (`section`, `place`, `target`) need custom dimensions in Google Analytics to show in reports.
- `sw.js`: service worker that saves the page and the last `data.json`, so the app still opens offline and says so. Bump `VERSION` in it if you add static files.
- `fonts/`: Barlow and Barlow Condensed (SIL Open Font License, see `fonts/OFL.txt`), served from the site so they work offline.
- `build.py`: pulls the data and writes `data.json`.
- `model_log.json`: each day's 1–3 day summit forecast from every model this season. `build.py` adds to it and scores it against the Thaynes Canyon station for the model accuracy table.
- `forecastmodels.py`: writes the forecast models page in `snow-forecast-models/` from `data.json`: each model’s next 10 days and its misses this season. The home page links to it from Behind the forecast.
- `prerender.py`: writes the latest forecast into `index.html` as text, for search engines and visitors without JavaScript, and updates `sitemap.xml` and `robots.txt`. The site's address is set by the canonical link in `index.html`.
- `pages.json`: the list of data pages (`el-nino/`, `snow-totals/`, `deer-valley/`): title, topic, related pages, and which ones the home page features. `pages.py` turns it into the home page’s Plan your trip and Past winters groups, the index at `snow-data/`, and the links at the end of each data page. It also writes the tip jar into every page’s footer (`TIP_URL` in `pages.py`). `prerender.py` uses it for the sitemap. To add a page, see the top of `pages.py`, then add the page’s files to the `git add` line in `refresh.yml` if they update themselves.
- `utahsnowpack.py`: writes the Utah snowpack page in `utah-snowpack/` from the USDA's state and region averages. `data.json` holds this winter and the map's stations; each place's past winters are in its own folder and load when it is picked. Run it after `snowtotals.py`.
- `deervalley.py`: writes the Deer Valley forecast in `deer-valley/`. The 10-day range takes one extra Open-Meteo call per refresh; the slice through the mountain reuses the National Weather Service squares in `data.json`.
- `temps.py`: writes the temperature page in `park-city-vs-salt-lake-city-weather/` from NOAA’s daily highs and 30-year averages. The refresh runs it, but it downloads nothing until a new winter is over, in mid-March.
- `flights.py`: writes the flight delays page in `slc-flight-delays/` from federal flight records and NOAA’s snowfall at the airport. Run it by hand once a year, in June. It downloads about 1 GB and isn’t part of the refresh.
- `roadtraffic.py`: writes the traffic page in `park-city-traffic/` from the state’s hourly counts on SR-224. Run it by hand once a year, after adding UDOT’s new sheet to `SHEETS` in `besttime.py`. It isn’t part of the refresh.
- `snowmelt.py`: writes the snow melt page in `snow-melt/` from four USDA stations. It adds each spring on its own, in mid-August.
- `live/`: a small Cloudflare Worker that gives the home page live drive times and the FAA’s airport status. It is set up by hand; see `live/README.md`.
- `preview.py`: saves `share.png` by opening `index.html?card` in headless Chrome. If it fails, the refresh still goes ahead with the last picture.
- `.github/workflows/refresh.yml`: runs `build.py` several times a day (scheduled every 3 hours, though GitHub skips some runs) and commits the new `data.json`, `share.png`, `model_log.json`, page text and sitemap. GitHub Pages serves the result.

Run it locally:

```bash
pip install -r requirements.txt
python build.py .
python -m http.server   # then open http://localhost:8000
```

Forecasts 8–10 days out are uncertain; see the "How to read this" section on the page. Not an avalanche or travel forecast.
