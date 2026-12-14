# IndiaMonsoonWater — 125-Year Monsoon Whiplash & Decentralized Storage Atlas (641 Districts)

**IndiaMonsoonWater** is a reproducible empirical hydrology pipeline, interactive 641-district observatory, browser-based daily water-balance simulator, and machine-synced research monograph examining **monsoon whiplash** (simultaneous extreme-burst intensification and intra-monsoon dry-spell lengthening under rising evaporative demand) across India from **1901 to 2025**.

## Core Questions & Scope

1. **Empirical Climate Baseline (1901–2025 / 1951–2025):** Across 641 Census 2011 districts, where are extreme rainfall bursts (`R95p`, `Rx1day`, `SDII`) intensifying at the same time as consecutive dry days (`CDD_JJAS`) and Hargreaves-Samani potential evapotranspiration (`PET`)? Which shifts survive tie-corrected Mann-Kendall testing and Benjamini-Hochberg FDR correction (`q < 0.10`)?
2. **Social & Groundwater Exposure:** How does hydro-climatic whiplash intersect with Census 2011 household drinking-water reliance (borewells/handpumps, uncovered wells, surface water, and distant-water collection)?
3. **Decentralized Solutions Physics & Economics:** Using 10,957 daily time steps (`1996–2025`), what reliability days, levelized cost of harvested water (`LCOH`), and tanker-offset payback years do **rooftop rainwater harvesting (RWH)**, **village check-dam managed aquifer recharge (MAR)**, and **solar micro-irrigation drip** achieve in each district?

## Repository Layout

```text
monsoon-water/
  pipeline.py                  Checkpoint-resumable orchestrator (Stages 01–04)
  scripts/
    01_fetch_sources.py        DataMeet 641 districts, Terrarium z7 DEM, Census 2011 join
    02_district_climate.py     IMD 0.25° rain (1901–2025) & 1.0° temp/PET (1951–2025) + MK/FDR
    03_solutions_sim.py        10,957-day RWH, check-dam MAR, and solar drip mass-balance
    04_build_paper.py          Machine-synced paper tables (JSON) + Markdown/LaTeX monograph
  tests/
    test_engine.py             Mass-conservation, Mann-Kendall/Theil-Sen, PET & JSON audits
  paper/
    monsoon_whiplash_india.md  Publishable Markdown monograph (generated from results)
    monsoon_whiplash_india.tex LaTeX manuscript (generated from results)
  cf/
    wrangler.jsonc             Cloudflare Workers Static Assets config
  web/ (or docs/ for GitHub Pages)
    index.html                 641-District Atlas, Whiplash Quadrant & Scorecard
    sim.html                   Interactive 365-Day Water-Balance & Payback Simulator
    paper.html                 Printable Research Monograph with dynamic D3 figures
```

## Quickstart

Set `HYDRODATA_DIR` to your local directory containing IMD gridded binaries and DataMeet shapefiles (defaults to `~/hydrodata`), then run:

```bash
python3 pipeline.py --resume
python3 tests/test_engine.py
```

To preview the static web observatory locally:

```bash
python3 -m http.server 8780 --directory web
```

## Primary Data Provenance

- **Rainfall:** IMD 0.25° × 0.25° daily gridded rainfall (`1901–2025`, 125 years).
- **Temperature & PET:** IMD 1.0° × 1.0° daily `Tmax`/`Tmin` (`1951–2025`, 75 years) using FAO-56 extraterrestrial radiation and Hargreaves-Samani PET.
- **District Boundaries & Demographics:** DataMeet Census 2011 641-district shapefile + Census 2011 household drinking-water attributes.
- **Topography:** AWS Terrarium z7 elevation tiles for district mean/p90 elevation and slope-adjusted check-dam runoff coefficients.

## License

MIT — see [LICENSE](LICENSE).
