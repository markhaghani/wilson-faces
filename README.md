# wilson-faces

3D map of 42 ski slopes on Teton Pass, Wyoming, with a powder score and a separate avalanche score for each slope. It is shown at [markhaghani.com/wilson-faces](https://markhaghani.com/wilson-faces).

**These scores do not tell you that a slope is safe.** Read the [official avalanche forecast](https://bridgertetonavalanchecenter.org/forecasts/#/tetons).

## How it works

- `tools/refresh.py` gets the weather, snow and avalanche feeds, scores each slope, and writes `site/conditions.json`. It needs only Python 3.12.
- `.github/workflows/update.yml` runs it every 3 hours, commits the data, and publishes `site/` to GitHub Pages.
- `tools/history.py` adds each update to `data/history.sqlite`, so old scores stay available.
- The website page shows the GitHub Pages copy, so new data does not need a website build.
- The page's "How the scores work" section explains both scores.

## Run it on your computer

```
python3 tools/refresh.py site -v
python3 -m http.server 8847 --directory site
```

## Read the history

`data/history.sqlite` has one row for each update, slope and day. `lead` 0 is the time of the update. `lead` 1 to 3 are forecasts for 10 am. The `stations` table holds measured snow depth.

```
sqlite3 data/history.sqlite "SELECT updated, powder, avalanche FROM history WHERE slope = 'Edelweiss Bowl' AND lead = 0"
```

## Change the scoring

The points and wind rules are in `part()` and `danger()` in `tools/refresh.py`. If you change them, also change the "How the two scores work" section in `site/index.html`.

## Rebuild the terrain

You need this only when slope shapes change. It needs `numpy` and `pillow`. Run `tiles.py`, `dem.py`, `slopes.py`, then `terrain.py`.

## Sources

Bridger-Teton Avalanche Center, Open-Meteo (CC BY 4.0), USDA SNOTEL, USGS imagery, AWS Terrain Tiles. Slope names and approximate positions come from a 2010 Avalanche Mapping path map. The shapes are drawn from terrain and are not copied from that map.
