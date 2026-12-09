# DANDI Stats

Summary plots for the [DANDI Archive](https://dandiarchive.org), published at [stats.dandiarchive.org](https://stats.dandiarchive.org).

## Repository layout

| Path | Description |
| --- | --- |
| [`src/dandi_stats.py`](src/dandi_stats.py) | Fetches metadata for all non-empty Dandisets and aggregates it into summary CSVs in `data/` |
| [`src/index.html`](src/index.html) | Static page that loads the CSVs and renders the plots |
| [`.github/workflows/deploy-pages.yml`](.github/workflows/deploy-pages.yml) | Runs the Python script daily, commits CSVs, deploys the site to GitHub Pages |
| [`data/`](data/) | Generated summary CSVs, each split by access status (`OPEN` / `EMBARGOED`) |
| [`data/timeseries.csv`](data/timeseries.csv) | Number of Dandisets and bytes added per month |
| [`data/sizes.csv`](data/sizes.csv) | Histogram of the Dandiset sizes |
| [`data/subjects.csv`](data/subjects.csv) | Histogram of the number of subjects per Dandiset |
| [`data/species.csv`](data/species.csv) | Dandiset counts by species |
| [`data/modalities.csv`](data/modalities.csv) | Dandiset counts by data modality |


## Image sources and licenses

The globe in [`img/panel-a.svg`](img/panel-a.svg) is drawn from [Natural Earth](https://www.naturalearthdata.com/) land polygons, which are in the public domain.

| | |
| --- | --- |
| Data | [Natural Earth 1:110m Land](https://www.naturalearthdata.com/downloads/110m-physical-vectors/110m-land/), version 4.1.0 |
| License | Public domain: see the [Natural Earth terms of use](https://www.naturalearthdata.com/about/terms-of-use/) and the [`LICENSE.md`](https://github.com/nvkelso/natural-earth-vector/blob/master/LICENSE.md) in the Natural Earth repository |
| Permissions | "No permission is needed to use Natural Earth. Crediting the authors is unnecessary." Credit is optional; Natural Earth suggests "Made with Natural Earth." |
| Conversion | TopoJSON `land-110m.json` from [world-atlas](https://github.com/topojson/world-atlas) v2.0.2 ([ISC license](https://github.com/topojson/world-atlas/blob/master/LICENSE)), projected with the orthographic projection from [d3-geo](https://github.com/d3/d3-geo), `rotate([30, -15])` |
