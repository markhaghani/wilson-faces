# wilson-faces

3D ski maps with a snow quality score for each slope or run. Shown at [markhaghani.com/ski](https://markhaghani.com/ski).

| Mountain | What it has |
|---|---|
| [Wilson Faces](https://markhaghani.com/ski/wilson-faces) | 42 backcountry slopes on Teton Pass |
| [Jackson Hole](https://markhaghani.com/ski/jackson-hole) | Resort runs, and terrain outside the ropes |
| [Palisades](https://markhaghani.com/ski/palisades) | Resort runs, and terrain outside the ropes |
| [Alpine](https://markhaghani.com/ski/alpine) | Resort runs, and terrain outside the ropes |

**These scores do not tell you that a slope is safe.** Read the official avalanche forecast for [the Tetons](https://bridgertetonavalanchecenter.org/forecasts/#/tetons) or [Tahoe](https://www.sierraavalanchecenter.org/forecasts/avalanche/central-sierra-nevada).

## How it works

- `mountains.json` lists the mountains, with their area, avalanche center and snow stations.
- `tools/refresh.py` gets the weather, snow and avalanche feeds for one mountain, scores each slope with `tools/score.py`, and writes `site/m/<mountain>/conditions.json`. It needs only Python 3.12.
- `tools/history.py` adds the scores to `data/history.sqlite`. Wilson Faces saves every update. A resort saves one update a day.
- `.github/workflows/update.yml` runs both every 3 hours, commits the data, and publishes `site/` to GitHub Pages.
- The website pages show the GitHub Pages copy, so new data does not need a website build.
- [How the scores work](https://markhaghani.com/ski/how-it-works) explains the scoring.

## Run it on your computer

```
python3 tools/refresh.py jackson-hole
python3 -m http.server 8847 --directory site
```

Then open `http://localhost:8847/?m=jackson-hole`.

## Read the history

`history` has one row for each update, slope and day. `lead` 0 is the day of the update. `lead` 1 to 3 are forecasts. `surface` is the kind of snow. `best_hour` is the local hour of the score, and it is empty when the score is for the time of the update. Both start on December 24, 2026. Before that, the score measured only powder. The `stations` table holds measured snow depth.

```
sqlite3 data/history.sqlite "SELECT updated, score, avalanche FROM history WHERE mountain = 'wilson-faces' AND slope = 'Edelweiss Bowl' AND lead = 0"
```

## Change the scoring

Snow quality is in `tools/score.py`. The avalanche score is `danger()` in `tools/refresh.py`. After a change, run `python3 tools/check.py`. The interactive guide in `site/index.html` has its own copy of the rules (`week()` and `av()`), so change it too.

## Rebuild the terrain

You need this only when shapes change. It needs `numpy` and `pillow`. For a resort, run `tools/mountain.py` with an Overpass export. For Wilson Faces, run `tiles.py`, `dem.py`, `slopes.py`, then `terrain.py`.

## Sources

Bridger-Teton and Sierra Avalanche Centers, © OpenStreetMap contributors (ODbL) for resort runs and lifts, Open-Meteo (CC BY 4.0), USDA SNOTEL, USGS imagery, AWS Terrain Tiles. Wilson Faces slope names and approximate positions come from a 2010 Avalanche Mapping path map. The shapes are drawn from terrain and are not copied from that map.
