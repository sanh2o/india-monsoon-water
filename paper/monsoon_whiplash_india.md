# Monsoon Whiplash and Decentralized Water-Storage Economics Across 641 Districts of India (1901–2025)

*Generated automatically from `results/paper_metrics.json` on 2026-12-06 01:08 UTC.*

## Abstract

Evaluating 125 years of IMD 0.25-degree daily rainfall (1901–2025) and 75 years of 1.0-degree temperature and Hargreaves-Samani potential evapotranspiration (1951–2025) across all 641 Census 2011 districts of India, we quantify simultaneous extreme-burst intensification and intra-monsoon dry-spell stress ('monsoon whiplash'). Comparing 1996–2025 against 1951–1980, national district mean annual rainfall stands at 1271.4 mm (mean shift -0.77%), while extreme-burst rainfall share (R95p) rose by +1.66 pp, JJAS consecutive dry days shifted by -0.77 days, and PET rose +0.86% to 1650.1 mm/yr (P-PET = -378.7 mm/yr). Under tie-corrected Mann-Kendall testing (1951–2025), 130 districts show nominal (p<0.05) and 91 retain Benjamini-Hochberg FDR (q<0.10) increases in R95p share, 275 show FDR-significant PET increases, and 65 districts exhibit dual-significant monsoon whiplash. Over 10958 daily steps (1996–2025), a 100 m^2 roof with a 20 kL cistern supplies a 5-person household at 55 LPCD for a district mean of 217.1 days/yr (484 districts >=180 days/yr; LCOH 194.6 INR/kL; median tanker payback 12.6 years at 150 INR/kL), while 10-ha village check-dams recharge a mean of 8.7 ML/yr capturing 92.8% of >25 mm storms.

## Headline Verified Metrics

| Metric | Value |
|---|---|
| Total Census 2011 Districts (Complete Rain / Temp) | 641 (635 rain complete / 638 temp) |
| Dual-Significant Whiplash Districts | 65 |
| 1951–2025 R95p Share Pos. Trends (FDR q<0.10 / Nom p<0.05) | 91 / 130 |
| 1951–2025 PET Pos. Trends (FDR q<0.10) | 275 |
| Mean ΔR95p Share / ΔCDD_JJAS (1996–2025 vs 1951–1980) | +1.66 pp / -0.77 days |
| Mean Modern Rain / PET / P − PET | 1271.4 / 1650.1 / -378.7 mm/yr |
| Mean Census 2011 Non-Tap Exposure | 58.0% (640 matched, 1 unmatched) |
| Mean RWH 20 kL Reliability (55 LPCD / 135 LPCD) | 217.1 / 115.7 days/yr (484 >= 180 d) |
| Mean RWH LCOH / Median Tanker Payback (@ ₹150/kL) | ₹194.6/kL / 12.6 years |
| Mean Village Check-Dam MAR / Storm Capture | 8.7 ML/yr / 92.8% |
| Mean Solar Drip Water Saving | 3685 kL/ha/yr |
| Mass-Balance Max Error (RWH / MAR) | 7.15e-10 kL / 5.59e-09 m3 |

## 1. Data & Provenance

| Layer | Dataset | Temporal Span | Audit Note |
|---|---|---|---|
| Daily Rainfall | IMD 0.25° x 0.25° Gridded Binary (129 x 135) | 1901–2025 (125 yrs) | 637/641 districts covered; 635 complete (2 Mizoram pre-2006 zero-fill districts & 4 island districts flagged). |
| Temperature & PET | IMD 1.0° x 1.0° Tmax/Tmin + FAO-56 Hargreaves-Samani PET | 1951–2025 (75 yrs) | 638/641 districts covered; 275 districts show FDR-significant (q<0.10) PET rise. |
| District Polygons & DEM | DataMeet Census 2011 Shapefile + AWS Terrarium z7 DEM | 641 Districts | Topology-preserving simplified GeoJSON + DEM elevation/slope % for check-dam storm runoff. |
| Household Water Exposure | Census 2011 District CSV (SHA-256: 88c924d78dc7…) | 2011 Baseline | 640/641 districts matched; 1 unmatched polygon explicitly flagged. |
| Daily Solutions Simulation | Observed Daily Rain Mass-Balance (10958 days) | 1996–2025 (30 yrs) | Max RWH mass error 7.15e-10 kL; MAR mass error 5.59e-09 m3. |

## 2. Equations & Hydrological Methods

- **Hargreaves-Samani PET:** `PET_HS = 0.0023 * Ra(lat, DOY) * (Tmean + 17.8) * sqrt(max(0, Tmax - Tmin))`
- **Whiplash Index:** `mean z-score(+ΔR95p_pp, +ΔSDII, +ΔCDD_JJAS, +ΔPET_pct)`
- **Rooftop RWH Mass Balance:** `Q_in,t = A_roof * 0.85 * eff_rain_t` (`eff_rain_t = max(0, P_t - 1.0)` on first rain-event day), `S_t = min(V_tank, S_{t-1} + Q_in,t) - D_delivered,t`
- **LCOH:** `(CapEx * CRF(8%, 20 yr) + 1200) / V_delivered_yr`, where `CRF = 0.10185` and `CapEx = 4500 * V_kL + 8000`

## 3. Macro-Region Comparison

| Macro-Region | Districts | Rain Mod (mm) | ΔR95p (pp) | ΔCDD (d) | ΔPET (%) | P − PET (mm) | RWH 20kL (d/yr) | Check-Dam (ML/yr) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Himalayan/North | 68 | 1610.1 | +2.51 | -1.91 | +0.21 | 217.8 | 272.8 | 14.61 |
| Indo-Gangetic Plain | 179 | 948.8 | -2.04 | -0.39 | -0.97 | -700.7 | 186.2 | 6.06 |
| Arid/Semi-Arid West | 62 | 838.6 | +5.66 | -2.40 | -0.06 | -930.3 | 154.0 | 5.88 |
| Central Highlands | 92 | 1148.8 | +2.04 | -0.43 | +0.66 | -607.3 | 202.9 | 7.49 |
| Peninsular/Deccan | 141 | 1345.7 | +3.70 | -0.80 | +2.88 | -389.1 | 228.2 | 7.79 |
| East/Northeast & Islands | 99 | 1935.6 | +2.03 | +0.13 | +2.60 | 406.2 | 274.7 | 13.88 |

## 4. Top 15 Monsoon-Whiplash Districts

| Rank | District | State | Whiplash z | ΔR95p (pp) | ΔCDD (d) | ΔPET (%) | RWH 20kL (d/yr) |
|---:|---|---|---:|---:|---:|---:|---:|
| 1 | South Garo Hills | Meghalaya | +3.852 | +32.86 | +0.13 | +2.06 | 297.9 |
| 2 | West Khasi Hills | Meghalaya | +2.123 | +19.77 | -0.77 | +3.51 | 296.4 |
| 3 | North Goa | Goa | +1.907 | +12.57 | +0.13 | +4.84 | 237.2 |
| 4 | South Goa | Goa | +1.635 | +12.76 | -1.20 | +4.35 | 236.7 |
| 5 | East Khasi Hills | Meghalaya | +1.604 | +14.58 | -0.10 | +3.51 | 298.6 |
| 6 | Leh (ladakh) | Jammu & Kashmir | +1.558 | +11.55 | +7.70 | +1.12 | 82.3 |
| 7 | West Garo Hills | Meghalaya | +1.527 | +13.05 | +0.97 | +2.06 | 285.1 |
| 8 | Sivaganga | Tamil Nadu | +1.415 | +6.73 | +4.97 | +4.61 | 230.8 |
| 9 | Kottayam | Kerala | +1.409 | +10.79 | +1.73 | +4.19 | 335.3 |
| 10 | Viluppuram | Tamil Nadu | +1.363 | +5.09 | +5.60 | +3.76 | 229.2 |
| 11 | Jamnagar | Gujarat | +1.361 | +17.24 | -0.93 | +1.00 | 153.5 |
| 12 | Junagadh | Gujarat | +1.312 | +18.89 | -1.07 | +0.43 | 175.5 |
| 13 | Idukki | Kerala | +1.279 | +12.11 | +0.23 | +4.51 | 329.3 |
| 14 | East Garo Hills | Meghalaya | +1.262 | +13.36 | +0.37 | +2.06 | 285.8 |
| 15 | Pathanamthitta | Kerala | +1.255 | +13.34 | -0.07 | +4.18 | 345.5 |

## 5. Top 15 Fastest Rooftop RWH Tanker-Payback Districts

| Rank | District | State | Optimal Tank (kL) | RWH 20kL (d/yr) | Harvested (kL/yr) | LCOH (INR/kL) | Payback (yr) |
|---:|---|---|---:|---:|---:|---:|---:|
| 1 | Pathanamthitta | Kerala | 5 | 345.5 | 95.63 | 116.9 | 7.5 |
| 2 | Kollam | Kerala | 5 | 342.9 | 94.81 | 117.9 | 7.5 |
| 3 | Alappuzha | Kerala | 5 | 338.8 | 93.84 | 119.1 | 7.6 |
| 4 | Kottayam | Kerala | 5 | 335.3 | 93.06 | 120.2 | 7.7 |
| 5 | West Siang | Arunanchal Pradesh | 5 | 329.5 | 91.66 | 122.0 | 7.8 |
| 6 | Idukki | Kerala | 5 | 329.3 | 91.75 | 121.9 | 7.8 |
| 7 | Thiruvananthapuram | Kerala | 5 | 330.9 | 92.07 | 121.4 | 7.8 |
| 8 | Ramban | Jammu & Kashmir | 5 | 326.6 | 90.40 | 123.7 | 7.9 |
| 9 | Udhampur | Jammu & Kashmir | 5 | 328.5 | 91.14 | 122.7 | 7.9 |
| 10 | Ernakulam | Kerala | 5 | 324.9 | 90.35 | 123.8 | 7.9 |
| 11 | Doda | Jammu & Kashmir | 5 | 321.5 | 89.39 | 125.1 | 8.0 |
| 12 | North | Sikkim | 5 | 323.3 | 89.80 | 124.5 | 8.0 |
| 13 | Upper Subansiri | Arunanchal Pradesh | 5 | 323.4 | 90.16 | 124.0 | 8.0 |
| 14 | East Siang | Arunanchal Pradesh | 5 | 323.5 | 90.06 | 124.2 | 8.0 |
| 15 | Reasi | Jammu & Kashmir | 5 | 320.5 | 88.98 | 125.7 | 8.1 |

## 6. Explicit Data Gaps & Uncertainties

- Census 2011 matching gap (640/641 matched, 1 explicit unmatched): Data Not Available (Jammu & Kashmir, code 0) flagged census_matched=false without imputation.
- IMD 0.25-deg mainland rain domain gap (4 island districts >0.75 deg from grid): Lakshadweep (code 587), Nicobar (code 638), North & Middle Andaman (code 639), South Andaman (code 640).
- IMD pre-2006 gauge zero-fill anomaly (2 border districts excluded from 1951–2025 shift/trend tests): Lawangtlai (Mizoram, code 287), Saiha (Mizoram, code 288).
- IMD 1.0-deg temperature/PET domain gap (3 island districts): Nicobar (code 638), North & Middle Andaman (code 639), South Andaman (code 640).
- Hargreaves-Samani PET relies on daily temperature range and FAO-56 extraterrestrial radiation; wind-speed and relative-humidity trends are not explicitly parameterized.
- Census 2011 household tap-water shares represent the pre-Jal Jeevan Mission (JJM) structural exposure baseline.

## 7. Reproducibility

```bash
python3 pipeline.py --resume && python3 tests/test_engine.py
```
