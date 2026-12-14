"""Stage 02: Vectorized IMD 1901-2025 rainfall + 1951-2025 temperature/PET
aggregation, Mann-Kendall + Theil-Sen + BH-FDR trends, and Whiplash Index
across all 641 Indian districts.
"""
from __future__ import annotations

import calendar
import json
import math
import os
from pathlib import Path
from typing import Any

import numpy as np
import shapefile
from scipy import sparse, stats
from shapely.geometry import Point, shape

RAIN_LATS = 6.5 + np.arange(129) * 0.25
RAIN_LONS = 66.5 + np.arange(135) * 0.25
TEMP_LATS = 7.5 + np.arange(31) * 1.0
TEMP_LONS = 67.5 + np.arange(31) * 1.0

RAIN_YEARS = list(range(1901, 2026))
TEMP_YEARS = list(range(1951, 2026))
BASE_START, BASE_END = 1951, 1980
REC_START, REC_END = 1996, 2025

MACRO_REGIONS = [
    "Himalayan/North",
    "Indo-Gangetic Plain",
    "Arid/Semi-Arid West",
    "Central Highlands",
    "Peninsular/Deccan",
    "East/Northeast & Islands",
]

STATE_TO_REGION = {
    "Jammu & Kashmir": "Himalayan/North",
    "Himachal Pradesh": "Himalayan/North",
    "Uttarakhand": "Himalayan/North",
    "Sikkim": "Himalayan/North",
    "Arunanchal Pradesh": "Himalayan/North",
    "Punjab": "Indo-Gangetic Plain",
    "Haryana": "Indo-Gangetic Plain",
    "Chandigarh": "Indo-Gangetic Plain",
    "NCT of Delhi": "Indo-Gangetic Plain",
    "Uttar Pradesh": "Indo-Gangetic Plain",
    "Bihar": "Indo-Gangetic Plain",
    "West Bengal": "Indo-Gangetic Plain",
    "Rajasthan": "Arid/Semi-Arid West",
    "Gujarat": "Arid/Semi-Arid West",
    "Daman & Diu": "Arid/Semi-Arid West",
    "Dadara & Nagar Havelli": "Arid/Semi-Arid West",
    "Madhya Pradesh": "Central Highlands",
    "Chhattisgarh": "Central Highlands",
    "Jharkhand": "Central Highlands",
    "Maharashtra": "Peninsular/Deccan",
    "Goa": "Peninsular/Deccan",
    "Andhra Pradesh": "Peninsular/Deccan",
    "Karnataka": "Peninsular/Deccan",
    "Kerala": "Peninsular/Deccan",
    "Tamil Nadu": "Peninsular/Deccan",
    "Puducherry": "Peninsular/Deccan",
    "Lakshadweep": "Peninsular/Deccan",
    "Odisha": "East/Northeast & Islands",
    "Assam": "East/Northeast & Islands",
    "Meghalaya": "East/Northeast & Islands",
    "Manipur": "East/Northeast & Islands",
    "Mizoram": "East/Northeast & Islands",
    "Nagaland": "East/Northeast & Islands",
    "Tripura": "East/Northeast & Islands",
    "Andaman & Nicobar Island": "East/Northeast & Islands",
}


def resolve_paths(theme_dir: Path | None = None) -> tuple[Path, Path]:
    tdir = Path(theme_dir).resolve() if theme_dir else Path(__file__).resolve().parents[1]
    hydrodata_dir = Path(os.environ.get("HYDRODATA_DIR", str(Path.home() / "hydrodata"))).expanduser().resolve()
    return tdir, hydrodata_dir


def fao56_ra_mm(lat_deg: np.ndarray, doy: np.ndarray) -> np.ndarray:
    """Exact FAO-56 extraterrestrial radiation Ra expressed as equivalent evaporation (mm/day).
    lat_deg: shape (N,), doy: shape (T,). Returns shape (T, N).
    """
    lat_rad = np.radians(lat_deg)[None, :]  # (1, N)
    j = doy[:, None].astype(np.float64)     # (T, 1)
    dr = 1.0 + 0.033 * np.cos(2.0 * np.pi * j / 365.0)
    delta = 0.409 * np.sin(2.0 * np.pi * j / 365.0 - 1.39)
    tan_prod = np.clip(-np.tan(lat_rad) * np.tan(delta), -1.0, 1.0)
    ws = np.arccos(tan_prod)
    gsc = 0.0820
    ra_mj = (24.0 * 60.0 / np.pi) * gsc * dr * (
        ws * np.sin(lat_rad) * np.sin(delta) + np.cos(lat_rad) * np.cos(delta) * np.sin(ws)
    )
    return np.maximum(0.0, ra_mj / 2.45)


def hargreaves_samani_pet(
    tmax: np.ndarray, tmin: np.ndarray, lat_deg: np.ndarray, doy: np.ndarray
) -> np.ndarray:
    """Daily Hargreaves-Samani PET (mm/day). Preserves NaNs where tmax/tmin invalid."""
    ra_mm = fao56_ra_mm(lat_deg, doy)
    tmean = 0.5 * (tmax + tmin)
    tdiff = np.maximum(0.0, tmax - tmin)
    return np.maximum(0.0, 0.0023 * ra_mm * (tmean + 17.8) * np.sqrt(tdiff))


def mann_kendall_theil_sen(years: np.ndarray, values: np.ndarray) -> dict[str, float | int | None]:
    """Tie-corrected Mann-Kendall Z, two-sided p-value, and Theil-Sen slope per decade."""
    mask = np.isfinite(values)
    x = np.asarray(values[mask], dtype=np.float64)
    t = np.asarray(years[mask], dtype=np.float64)
    n = len(x)
    if n < 10:
        return {"n": int(n), "z": None, "p": None, "slope_decade": None}

    diff = x[None, :] - x[:, None]
    iu = np.triu_indices(n, k=1)
    s_val = float(np.sum(np.sign(diff[iu])))

    _, counts = np.unique(x, return_counts=True)
    tie_counts = counts[counts > 1]
    tie_term = float(np.sum(tie_counts * (tie_counts - 1) * (2 * tie_counts + 5)))
    var_s = (n * (n - 1) * (2 * n + 5) - tie_term) / 18.0
    if var_s <= 0.0:
        z_val = 0.0
    elif s_val > 0.0:
        z_val = (s_val - 1.0) / math.sqrt(var_s)
    elif s_val < 0.0:
        z_val = (s_val + 1.0) / math.sqrt(var_s)
    else:
        z_val = 0.0

    p_val = float(2.0 * stats.norm.sf(abs(z_val)))
    dt = t[None, :] - t[:, None]
    slopes = diff[iu] / dt[iu]
    slope_decade = float(np.median(slopes) * 10.0)
    return {
        "n": int(n),
        "z": round(z_val, 4),
        "p": round(p_val, 6),
        "slope_decade": round(slope_decade, 4),
    }


def benjamini_hochberg(p_values: list[float | None]) -> list[float | None]:
    """Compute Benjamini-Hochberg FDR q-values, preserving None positions."""
    valid_idx = [i for i, p in enumerate(p_values) if p is not None and math.isfinite(p)]
    out: list[float | None] = [None] * len(p_values)
    m = len(valid_idx)
    if m == 0:
        return out
    sorted_idx = sorted(valid_idx, key=lambda i: float(p_values[i]))  # type: ignore[arg-type]
    raw_q = [m * float(p_values[idx]) / (rank + 1) for rank, idx in enumerate(sorted_idx)]
    running_min = 1.0
    for rank in range(m - 1, -1, -1):
        running_min = min(running_min, raw_q[rank])
        out[sorted_idx[rank]] = round(min(1.0, max(0.0, running_min)), 6)
    return out


def max_consecutive_dry_jjas(jjas_rain: np.ndarray, thresh: float = 2.5) -> np.ndarray:
    """Compute max consecutive days < thresh in JJAS for shape (122, D)."""
    n_days, n_dist = jjas_rain.shape
    out = np.zeros(n_dist, dtype=np.float64)
    is_dry = jjas_rain < thresh
    cur = np.zeros(n_dist, dtype=np.int32)
    best = np.zeros(n_dist, dtype=np.int32)
    for t in range(n_days):
        d = is_dry[t]
        cur = np.where(d, cur + 1, 0)
        best = np.maximum(best, cur)
    all_nan = np.all(~np.isfinite(jjas_rain), axis=0)
    out = best.astype(np.float64)
    out[all_nan] = np.nan
    return out


def build_grid_mappings(
    districts_meta: list[dict[str, Any]], shp_path: Path, raw_dir: Path
) -> tuple[sparse.csr_matrix, sparse.csr_matrix, list[dict[str, Any]]]:
    """Map IMD 0.25° rain cells and 1.0° temp cells to 641 district polygons."""
    # Valid rain mask across boundary/sample years
    rain_valid = np.ones((129, 135), dtype=bool)
    for y in (1901, 1951, 1980, 2000, 2025):
        arr = np.fromfile(raw_dir / "imd_rain" / f"rain_{y}.bin", dtype="<f4").reshape(-1, 129, 135)
        rain_valid &= (arr >= 0.0).mean(axis=0) >= 0.90

    # Valid temp cells: count years 1951-2025 with >= 330 valid days
    temp_valid_yrs = np.zeros((31, 31), dtype=np.int32)
    for y in TEMP_YEARS:
        tx = np.fromfile(raw_dir / "imd_temp" / f"tmax_{y}.bin", dtype="<f4").reshape(-1, 31, 31)
        tn = np.fromfile(raw_dir / "imd_temp" / f"tmin_{y}.bin", dtype="<f4").reshape(-1, 31, 31)
        vt = ((tx < 90.0) & (tx > -50.0) & (tn < 90.0) & (tn > -50.0) & (tx >= tn)).sum(axis=0)
        temp_valid_yrs += vt >= 330

    rain_pts = [
        (float(RAIN_LATS[i]), float(RAIN_LONS[j]), i * 135 + j)
        for i in range(129)
        for j in range(135)
        if rain_valid[i, j]
    ]
    temp_pts_full = [
        (float(TEMP_LATS[i]), float(TEMP_LONS[j]), i * 31 + j, int(temp_valid_yrs[i, j]))
        for i in range(31)
        for j in range(31)
        if temp_valid_yrs[i, j] >= 70
    ]
    temp_pts_partial = [
        (float(TEMP_LATS[i]), float(TEMP_LONS[j]), i * 31 + j, int(temp_valid_yrs[i, j]))
        for i in range(31)
        for j in range(31)
        if temp_valid_yrs[i, j] >= 30
    ]

    sf = shapefile.Reader(str(shp_path))
    geom_by_code: dict[int, Any] = {}
    for sr in sf.shapeRecords():
        code = int(sr.record["censuscode"])
        g = shape(sr.shape.__geo_interface__)
        if not g.is_valid:
            g = g.buffer(0)
        geom_by_code[code] = g

    n_dist = len(districts_meta)
    r_rows, r_cols, r_vals = [], [], []
    t_rows, t_cols, t_vals = [], [], []
    grid_info: list[dict[str, Any]] = []

    for d_idx, dm in enumerate(districts_meta):
        code = int(dm["censuscode"])
        g = geom_by_code[code]
        minx, miny, maxx, maxy = g.bounds
        clat, clon = float(dm["centroid_lat"]), float(dm["centroid_lon"])

        # Rain mapping
        in_r = [p for p in rain_pts if miny <= p[0] <= maxy and minx <= p[1] <= maxx and g.contains(Point(p[1], p[0]))]
        if in_r:
            r_method = "inside_polygon"
            r_cells = [p[2] for p in in_r]
            r_dist_deg = 0.0
        else:
            best_r = min(rain_pts, key=lambda p: math.hypot(p[0] - clat, p[1] - clon))
            dist_deg = math.hypot(best_r[0] - clat, best_r[1] - clon)
            if dist_deg <= 0.75:
                r_method = "nearest_within_0.75deg"
                r_cells = [best_r[2]]
                r_dist_deg = round(dist_deg, 3)
            else:
                r_method = "no_coverage"
                r_cells = []
                r_dist_deg = round(dist_deg, 3)

        for cid in r_cells:
            r_rows.append(cid)
            r_cols.append(d_idx)
            r_vals.append(1.0)

        # Temp mapping (prefer >=70-yr cells inside; fallback to >=30-yr inside or >=70-yr within 1.5 deg)
        in_t = [p for p in temp_pts_full if miny <= p[0] <= maxy and minx <= p[1] <= maxx and g.contains(Point(p[1], p[0]))]
        if in_t:
            t_method = "inside_polygon"
            t_cells = [p[2] for p in in_t]
            t_dist_deg = 0.0
        else:
            best_t = min(temp_pts_full, key=lambda p: math.hypot(p[0] - clat, p[1] - clon))
            dist_t = math.hypot(best_t[0] - clat, best_t[1] - clon)
            if dist_t <= 1.5:
                t_method = "nearest_within_1.5deg"
                t_cells = [best_t[2]]
                t_dist_deg = round(dist_t, 3)
            else:
                in_t_part = [p for p in temp_pts_partial if miny <= p[0] <= maxy and minx <= p[1] <= maxx and g.contains(Point(p[1], p[0]))]
                if in_t_part:
                    t_method = "inside_partial_years"
                    t_cells = [p[2] for p in in_t_part]
                    t_dist_deg = 0.0
                else:
                    t_method = "no_coverage"
                    t_cells = []
                    t_dist_deg = round(dist_t, 3)

        for cid in t_cells:
            t_rows.append(cid)
            t_cols.append(d_idx)
            t_vals.append(1.0)

        grid_info.append({
            "rain_grid_method": r_method,
            "n_rain_cells": len(r_cells),
            "rain_fallback_dist_deg": r_dist_deg,
            "temp_grid_method": t_method,
            "n_temp_cells": len(t_cells),
            "temp_fallback_dist_deg": t_dist_deg,
            "imd_rain_covered": len(r_cells) > 0,
            "imd_temp_covered": len(t_cells) > 0,
        })

    m_rain = sparse.csr_matrix((r_vals, (r_rows, r_cols)), shape=(129 * 135, n_dist), dtype=np.float32)
    m_temp = sparse.csr_matrix((t_vals, (t_rows, t_cols)), shape=(31 * 31, n_dist), dtype=np.float32)
    return m_rain, m_temp, grid_info


def _safe_mean(arr: np.ndarray) -> float | None:
    fin = arr[np.isfinite(arr)]
    return round(float(np.mean(fin)), 2) if len(fin) > 0 else None


def _clean_val(val: float | None, ndigits: int = 2) -> float | None:
    if val is None or not math.isfinite(val):
        return None
    return round(float(val), ndigits)


def run(theme_dir: Path | None = None) -> dict[str, Any]:
    tdir, hydrodata_dir = resolve_paths(theme_dir)
    raw_dir = hydrodata_dir / "raw"
    meta_path = tdir / "results" / "districts_meta.json"
    meta_payload = json.loads(meta_path.read_text(encoding="utf-8"))
    districts_meta: list[dict[str, Any]] = meta_payload["districts"]
    n_dist = len(districts_meta)
    shp_path = raw_dir / "datameet_maps" / "Districts" / "Census_2011" / "2011_Dist.shp"

    m_rain, m_temp, grid_info = build_grid_mappings(districts_meta, shp_path, raw_dir)

    # First pass for 1951-1980 baseline wet-day 95th percentile (R95p threshold)
    wet_samples: list[list[np.ndarray]] = [[] for _ in range(n_dist)]
    for y in range(BASE_START, BASE_END + 1):
        days = 366 if calendar.isleap(y) else 365
        raw_r = np.fromfile(raw_dir / "imd_rain" / f"rain_{y}.bin", dtype="<f4").reshape(days, 129 * 135)
        valid = (raw_r >= 0.0) & np.isfinite(raw_r)
        clean = np.where(valid, raw_r, 0.0)
        d_sum = clean @ m_rain
        d_cnt = valid.astype(np.float32) @ m_rain
        d_rain = np.where(d_cnt > 0, d_sum / np.maximum(d_cnt, 1.0), np.nan)
        for d in range(n_dist):
            col = d_rain[:, d]
            w = col[np.isfinite(col) & (col >= 2.5)]
            if len(w) > 0:
                wet_samples[d].append(w)

    p95_thresh = np.full(n_dist, np.nan, dtype=np.float64)
    for d in range(n_dist):
        if wet_samples[d]:
            all_w = np.concatenate(wet_samples[d])
            p95_thresh[d] = float(np.percentile(all_w, 95))
    del wet_samples

    # Stream all 125 years of rainfall (1901-2025)
    n_ry = len(RAIN_YEARS)
    rain_annual = np.full((n_ry, n_dist), np.nan, dtype=np.float64)
    rain_jjas = np.full((n_ry, n_dist), np.nan, dtype=np.float64)
    rain_wet_days = np.full((n_ry, n_dist), np.nan, dtype=np.float64)
    rain_r50_days = np.full((n_ry, n_dist), np.nan, dtype=np.float64)
    rain_rx1day = np.full((n_ry, n_dist), np.nan, dtype=np.float64)
    rain_sdii = np.full((n_ry, n_dist), np.nan, dtype=np.float64)
    rain_cdd_jjas = np.full((n_ry, n_dist), np.nan, dtype=np.float64)
    rain_r95p_mm = np.full((n_ry, n_dist), np.nan, dtype=np.float64)
    rain_r95p_share = np.full((n_ry, n_dist), np.nan, dtype=np.float64)

    daily_rain_1996_2025_parts: list[np.ndarray] = []
    daily_years_1996_2025: list[np.ndarray] = []
    daily_doy_1996_2025: list[np.ndarray] = []

    for yi, y in enumerate(RAIN_YEARS):
        leap = calendar.isleap(y)
        days = 366 if leap else 365
        jjas_start = 152 if leap else 151
        jjas_end = jjas_start + 122

        raw_r = np.fromfile(raw_dir / "imd_rain" / f"rain_{y}.bin", dtype="<f4").reshape(days, 129 * 135)
        valid = (raw_r >= 0.0) & np.isfinite(raw_r)
        clean = np.where(valid, raw_r, 0.0)
        d_sum = clean @ m_rain
        d_cnt = valid.astype(np.float32) @ m_rain
        d_rain = np.where(d_cnt > 0, d_sum / np.maximum(d_cnt, 1.0), np.nan)

        if y >= REC_START:
            daily_rain_1996_2025_parts.append(d_rain.astype(np.float32))
            daily_years_1996_2025.append(np.full(days, y, dtype=np.int16))
            daily_doy_1996_2025.append(np.arange(1, days + 1, dtype=np.int16))

        valid_days = np.sum(np.isfinite(d_rain), axis=0)
        ok_yr = valid_days >= 330

        ann = np.nansum(d_rain, axis=0)
        jjas = np.nansum(d_rain[jjas_start:jjas_end], axis=0)
        wet_mask = d_rain >= 2.5
        wet_cnt = np.sum(wet_mask, axis=0).astype(np.float64)
        wet_sum = np.sum(np.where(wet_mask, d_rain, 0.0), axis=0)
        r50_cnt = np.sum(d_rain >= 50.0, axis=0).astype(np.float64)
        rx1 = np.nanmax(np.where(np.isfinite(d_rain), d_rain, -1.0), axis=0)
        rx1 = np.where(rx1 < 0, np.nan, rx1)
        sdii = np.where(wet_cnt > 0, wet_sum / np.maximum(wet_cnt, 1.0), 0.0)
        cdd = max_consecutive_dry_jjas(d_rain[jjas_start:jjas_end], 2.5)
        r95_mask = d_rain > p95_thresh[None, :]
        r95_sum = np.sum(np.where(r95_mask, d_rain, 0.0), axis=0)
        r95_sh = np.where(ann > 0, 100.0 * r95_sum / np.maximum(ann, 1e-9), 0.0)

        rain_annual[yi] = np.where(ok_yr, ann, np.nan)
        rain_jjas[yi] = np.where(ok_yr, jjas, np.nan)
        rain_wet_days[yi] = np.where(ok_yr, wet_cnt, np.nan)
        rain_r50_days[yi] = np.where(ok_yr, r50_cnt, np.nan)
        rain_rx1day[yi] = np.where(ok_yr, rx1, np.nan)
        rain_sdii[yi] = np.where(ok_yr, sdii, np.nan)
        rain_cdd_jjas[yi] = np.where(ok_yr, cdd, np.nan)
        rain_r95p_mm[yi] = np.where(ok_yr & np.isfinite(p95_thresh), r95_sum, np.nan)
        rain_r95p_share[yi] = np.where(ok_yr & np.isfinite(p95_thresh), r95_sh, np.nan)

    # Stream all 75 years of tmax/tmin (1951-2025)
    lats_deg = np.array([float(dm["centroid_lat"]) for dm in districts_meta], dtype=np.float64)
    n_ty = len(TEMP_YEARS)
    temp_tmax_mean = np.full((n_ty, n_dist), np.nan, dtype=np.float64)
    temp_tmin_mean = np.full((n_ty, n_dist), np.nan, dtype=np.float64)
    temp_pet_mm = np.full((n_ty, n_dist), np.nan, dtype=np.float64)
    temp_p_minus_pet = np.full((n_ty, n_dist), np.nan, dtype=np.float64)
    temp_hot_nights = np.full((n_ty, n_dist), np.nan, dtype=np.float64)

    daily_pet_1996_2025_parts: list[np.ndarray] = []

    for yi, y in enumerate(TEMP_YEARS):
        days = 366 if calendar.isleap(y) else 365
        doy = np.arange(1, days + 1, dtype=np.int32)
        tx_raw = np.fromfile(raw_dir / "imd_temp" / f"tmax_{y}.bin", dtype="<f4").reshape(days, 31 * 31)
        tn_raw = np.fromfile(raw_dir / "imd_temp" / f"tmin_{y}.bin", dtype="<f4").reshape(days, 31 * 31)
        valid_tx = (tx_raw < 90.0) & (tx_raw > -50.0) & np.isfinite(tx_raw)
        valid_tn = (tn_raw < 90.0) & (tn_raw > -50.0) & np.isfinite(tn_raw)
        valid_both = valid_tx & valid_tn & (tx_raw >= tn_raw)

        tx_sum = np.where(valid_both, tx_raw, 0.0) @ m_temp
        tn_sum = np.where(valid_both, tn_raw, 0.0) @ m_temp
        t_cnt = valid_both.astype(np.float32) @ m_temp

        d_tx = np.where(t_cnt > 0, tx_sum / np.maximum(t_cnt, 1.0), np.nan)
        d_tn = np.where(t_cnt > 0, tn_sum / np.maximum(t_cnt, 1.0), np.nan)
        d_pet = hargreaves_samani_pet(d_tx, d_tn, lats_deg, doy)

        if y >= REC_START:
            daily_pet_1996_2025_parts.append(d_pet.astype(np.float32))

        ok_t = np.sum(np.isfinite(d_tx) & np.isfinite(d_tn), axis=0) >= 330
        tx_yr = np.full(n_dist, np.nan, dtype=np.float64)
        tn_yr = np.full(n_dist, np.nan, dtype=np.float64)
        pet_yr = np.full(n_dist, np.nan, dtype=np.float64)
        if np.any(ok_t):
            tx_yr[ok_t] = np.nanmean(d_tx[:, ok_t], axis=0)
            tn_yr[ok_t] = np.nanmean(d_tn[:, ok_t], axis=0)
            pet_yr[ok_t] = np.nansum(d_pet[:, ok_t], axis=0)
        hot_yr = np.sum(d_tn >= 28.0, axis=0).astype(np.float64)

        rain_idx = y - 1901
        p_yr = rain_annual[rain_idx]

        temp_tmax_mean[yi] = np.where(ok_t, tx_yr, np.nan)
        temp_tmin_mean[yi] = np.where(ok_t, tn_yr, np.nan)
        temp_pet_mm[yi] = np.where(ok_t, pet_yr, np.nan)
        temp_p_minus_pet[yi] = np.where(ok_t & np.isfinite(p_yr), p_yr - pet_yr, np.nan)
        temp_hot_nights[yi] = np.where(ok_t, hot_yr, np.nan)

    # Save 1996-2025 daily matrix for Stage 03
    npz_path = tdir / "results" / "district_daily_rain_1996_2025.npz"
    np.savez_compressed(
        npz_path,
        censuscodes=np.array([int(dm["censuscode"]) for dm in districts_meta], dtype=np.int32),
        years=np.concatenate(daily_years_1996_2025),
        doy=np.concatenate(daily_doy_1996_2025),
        rain_mm=np.vstack(daily_rain_1996_2025_parts),
        pet_mm=np.vstack(daily_pet_1996_2025_parts),
    )

    # Flag districts with zero-filled missing gauge years in IMD rain (e.g., <1 mm/yr in >3 years)
    rain_zero_years = np.sum(np.isfinite(rain_annual) & (rain_annual < 1.0), axis=0)
    rain_complete_mask = np.array([gi["imd_rain_covered"] for gi in grid_info], dtype=bool) & (rain_zero_years <= 15)
    # Mask isolated zero-filled early years in otherwise complete districts (e.g. Dibang Valley, Anjaw)
    iso_zero = (np.isfinite(rain_annual) & (rain_annual < 1.0)) & rain_complete_mask[None, :]
    for mat in (rain_annual, rain_jjas, rain_wet_days, rain_r50_days, rain_rx1day, rain_sdii, rain_cdd_jjas, rain_r95p_mm, rain_r95p_share):
        mat[iso_zero] = np.nan
    temp_p_minus_pet[iso_zero[1951 - 1901 : 2026 - 1901]] = np.nan
    for d in range(n_dist):
        grid_info[d]["imd_rain_complete"] = bool(rain_complete_mask[d])
        grid_info[d]["rain_zero_years_count"] = int(rain_zero_years[d])
        if grid_info[d]["imd_rain_covered"] and not rain_complete_mask[d]:
            rain_annual[:, d] = np.nan
            rain_jjas[:, d] = np.nan
            rain_wet_days[:, d] = np.nan
            rain_r50_days[:, d] = np.nan
            rain_rx1day[:, d] = np.nan
            rain_sdii[:, d] = np.nan
            rain_cdd_jjas[:, d] = np.nan
            rain_r95p_mm[:, d] = np.nan
            rain_r95p_share[:, d] = np.nan
            p95_thresh[d] = np.nan
            temp_p_minus_pet[:, d] = np.nan

    # Trends & period shifts
    r_yrs_arr = np.array(RAIN_YEARS, dtype=np.float64)
    t_yrs_arr = np.array(TEMP_YEARS, dtype=np.float64)
    r_1951_slice = slice(1951 - 1901, 2026 - 1901)  # 75 yrs aligning with TEMP_YEARS
    r_base_slice = slice(BASE_START - 1901, BASE_END + 1 - 1901)
    r_rec_slice = slice(REC_START - 1901, REC_END + 1 - 1901)
    t_base_slice = slice(BASE_START - 1951, BASE_END + 1 - 1951)
    t_rec_slice = slice(REC_START - 1951, REC_END + 1 - 1951)

    trend_specs_1901 = {
        "annual_mm": rain_annual,
        "jjas_mm": rain_jjas,
        "wet_days": rain_wet_days,
        "r50_days": rain_r50_days,
        "rx1day_mm": rain_rx1day,
        "sdii": rain_sdii,
        "cdd_jjas": rain_cdd_jjas,
        "r95p_mm": rain_r95p_mm,
        "r95p_share": rain_r95p_share,
    }
    trend_specs_1951 = {
        "annual_mm": rain_annual[r_1951_slice],
        "jjas_mm": rain_jjas[r_1951_slice],
        "r95p_share": rain_r95p_share[r_1951_slice],
        "rx1day_mm": rain_rx1day[r_1951_slice],
        "sdii": rain_sdii[r_1951_slice],
        "cdd_jjas": rain_cdd_jjas[r_1951_slice],
        "tmax_mean": temp_tmax_mean,
        "tmin_mean": temp_tmin_mean,
        "pet_mm": temp_pet_mm,
        "p_minus_pet_mm": temp_p_minus_pet,
        "hot_nights_ge28": temp_hot_nights,
    }

    trends_1901: dict[str, list[dict[str, Any]]] = {k: [] for k in trend_specs_1901}
    for k, mat in trend_specs_1901.items():
        for d in range(n_dist):
            trends_1901[k].append(mann_kendall_theil_sen(r_yrs_arr, mat[:, d]))
        qs = benjamini_hochberg([item["p"] for item in trends_1901[k]])
        for d, q in enumerate(qs):
            trends_1901[k][d]["q"] = q

    trends_1951: dict[str, list[dict[str, Any]]] = {k: [] for k in trend_specs_1951}
    for k, mat in trend_specs_1951.items():
        for d in range(n_dist):
            trends_1951[k].append(mann_kendall_theil_sen(t_yrs_arr, mat[:, d]))
        qs = benjamini_hochberg([item["p"] for item in trends_1951[k]])
        for d, q in enumerate(qs):
            trends_1951[k][d]["q"] = q

    # Period shifts (1996-2025 vs 1951-1980)
    shifts: list[dict[str, float | None]] = []
    vec_r95p_pp = np.full(n_dist, np.nan)
    vec_sdii = np.full(n_dist, np.nan)
    vec_cdd = np.full(n_dist, np.nan)
    vec_pet_pct = np.full(n_dist, np.nan)

    for d in range(n_dist):
        ann_b = float(np.nanmean(rain_annual[r_base_slice, d])) if np.any(np.isfinite(rain_annual[r_base_slice, d])) else math.nan
        ann_r = float(np.nanmean(rain_annual[r_rec_slice, d])) if np.any(np.isfinite(rain_annual[r_rec_slice, d])) else math.nan
        r95_b = float(np.nanmean(rain_r95p_share[r_base_slice, d])) if np.any(np.isfinite(rain_r95p_share[r_base_slice, d])) else math.nan
        r95_r = float(np.nanmean(rain_r95p_share[r_rec_slice, d])) if np.any(np.isfinite(rain_r95p_share[r_rec_slice, d])) else math.nan
        rx1_b = float(np.nanmean(rain_rx1day[r_base_slice, d])) if np.any(np.isfinite(rain_rx1day[r_base_slice, d])) else math.nan
        rx1_r = float(np.nanmean(rain_rx1day[r_rec_slice, d])) if np.any(np.isfinite(rain_rx1day[r_rec_slice, d])) else math.nan
        sdii_b = float(np.nanmean(rain_sdii[r_base_slice, d])) if np.any(np.isfinite(rain_sdii[r_base_slice, d])) else math.nan
        sdii_r = float(np.nanmean(rain_sdii[r_rec_slice, d])) if np.any(np.isfinite(rain_sdii[r_rec_slice, d])) else math.nan
        cdd_b = float(np.nanmean(rain_cdd_jjas[r_base_slice, d])) if np.any(np.isfinite(rain_cdd_jjas[r_base_slice, d])) else math.nan
        cdd_r = float(np.nanmean(rain_cdd_jjas[r_rec_slice, d])) if np.any(np.isfinite(rain_cdd_jjas[r_rec_slice, d])) else math.nan
        pet_b = float(np.nanmean(temp_pet_mm[t_base_slice, d])) if np.any(np.isfinite(temp_pet_mm[t_base_slice, d])) else math.nan
        pet_r = float(np.nanmean(temp_pet_mm[t_rec_slice, d])) if np.any(np.isfinite(temp_pet_mm[t_rec_slice, d])) else math.nan
        pmp_b = float(np.nanmean(temp_p_minus_pet[t_base_slice, d])) if np.any(np.isfinite(temp_p_minus_pet[t_base_slice, d])) else math.nan
        pmp_r = float(np.nanmean(temp_p_minus_pet[t_rec_slice, d])) if np.any(np.isfinite(temp_p_minus_pet[t_rec_slice, d])) else math.nan

        d_ann_pct = 100.0 * (ann_r - ann_b) / ann_b if math.isfinite(ann_b) and ann_b > 0 and math.isfinite(ann_r) else math.nan
        d_r95_pp = r95_r - r95_b if math.isfinite(r95_b) and math.isfinite(r95_r) else math.nan
        d_rx1_pct = 100.0 * (rx1_r - rx1_b) / rx1_b if math.isfinite(rx1_b) and rx1_b > 0 and math.isfinite(rx1_r) else math.nan
        d_sdii = sdii_r - sdii_b if math.isfinite(sdii_b) and math.isfinite(sdii_r) else math.nan
        d_cdd = cdd_r - cdd_b if math.isfinite(cdd_b) and math.isfinite(cdd_r) else math.nan
        d_pet_pct = 100.0 * (pet_r - pet_b) / pet_b if math.isfinite(pet_b) and pet_b > 0 and math.isfinite(pet_r) else math.nan
        d_pmp = pmp_r - pmp_b if math.isfinite(pmp_b) and math.isfinite(pmp_r) else math.nan

        vec_r95p_pp[d] = d_r95_pp
        vec_sdii[d] = d_sdii
        vec_cdd[d] = d_cdd
        vec_pet_pct[d] = d_pet_pct

        shifts.append({
            "delta_annual_pct": _clean_val(d_ann_pct, 2),
            "delta_r95p_pp": _clean_val(d_r95_pp, 2),
            "delta_rx1day_pct": _clean_val(d_rx1_pct, 2),
            "delta_sdii": _clean_val(d_sdii, 2),
            "delta_cdd_days": _clean_val(d_cdd, 2),
            "delta_pet_pct": _clean_val(d_pet_pct, 2),
            "delta_p_minus_pet_mm": _clean_val(d_pmp, 1),
        })

    def z_vec(v: np.ndarray) -> np.ndarray:
        fin = v[np.isfinite(v)]
        mu, sd = float(np.mean(fin)), float(np.std(fin))
        return (v - mu) / sd if sd > 0 else np.zeros_like(v)

    zr95 = z_vec(vec_r95p_pp)
    zsdii = z_vec(vec_sdii)
    zcdd = z_vec(vec_cdd)
    zpet = z_vec(vec_pet_pct)
    whiplash_arr = 0.25 * (zr95 + zsdii + zcdd + zpet)

    # Assemble district climate output records
    decadal_bins = [(1901 + 10 * k, min(2025, 1910 + 10 * k)) for k in range(13)]
    district_records: list[dict[str, Any]] = []

    dual_sig_whiplash_count = 0
    for d, dm in enumerate(districts_meta):
        gi = grid_info[d]
        region = STATE_TO_REGION.get(dm["state"], "Peninsular/Deccan")

        # Dual-significant whiplash: significant increase (p<0.05 & q<0.10) in
        # >=1 extreme rain intensity metric (r95p_share or sdii or rx1day_mm over 1951-2025)
        # AND >=1 dry/evap stress metric (cdd_jjas or pet_mm over 1951-2025)
        rain_sig = any(
            (trends_1951[m][d]["p"] is not None and trends_1951[m][d]["p"] < 0.05
             and trends_1951[m][d]["q"] is not None and trends_1951[m][d]["q"] < 0.10
             and (trends_1951[m][d]["slope_decade"] or 0.0) > 0)
            for m in ("r95p_share", "sdii", "rx1day_mm")
        )
        stress_sig = any(
            (trends_1951[m][d]["p"] is not None and trends_1951[m][d]["p"] < 0.05
             and trends_1951[m][d]["q"] is not None and trends_1951[m][d]["q"] < 0.10
             and (trends_1951[m][d]["slope_decade"] or 0.0) > 0)
            for m in ("cdd_jjas", "pet_mm")
        )
        dual_sig = bool(rain_sig and stress_sig)
        if dual_sig:
            dual_sig_whiplash_count += 1

        decadal_rain = []
        for y0, y1 in decadal_bins:
            sl = slice(y0 - 1901, y1 + 1 - 1901)
            decadal_rain.append(_safe_mean(rain_annual[sl, d]))

        w_idx = _clean_val(float(whiplash_arr[d]), 3) if math.isfinite(whiplash_arr[d]) else None

        district_records.append({
            "censuscode": dm["censuscode"],
            "district": dm["district"],
            "state": dm["state"],
            "macro_region": region,
            **gi,
            "r95p_thresh_mm": _clean_val(float(p95_thresh[d]), 2) if math.isfinite(p95_thresh[d]) else None,
            "recent_1996_2025": {
                "annual_mm": _safe_mean(rain_annual[r_rec_slice, d]),
                "jjas_mm": _safe_mean(rain_jjas[r_rec_slice, d]),
                "wet_days": _safe_mean(rain_wet_days[r_rec_slice, d]),
                "r50_days": _safe_mean(rain_r50_days[r_rec_slice, d]),
                "rx1day_mm": _safe_mean(rain_rx1day[r_rec_slice, d]),
                "sdii": _safe_mean(rain_sdii[r_rec_slice, d]),
                "cdd_jjas": _safe_mean(rain_cdd_jjas[r_rec_slice, d]),
                "r95p_mm": _safe_mean(rain_r95p_mm[r_rec_slice, d]),
                "r95p_share": _safe_mean(rain_r95p_share[r_rec_slice, d]),
                "tmax_mean": _safe_mean(temp_tmax_mean[t_rec_slice, d]),
                "tmin_mean": _safe_mean(temp_tmin_mean[t_rec_slice, d]),
                "pet_mm": _safe_mean(temp_pet_mm[t_rec_slice, d]),
                "p_minus_pet_mm": _safe_mean(temp_p_minus_pet[t_rec_slice, d]),
                "hot_nights_ge28": _safe_mean(temp_hot_nights[t_rec_slice, d]),
            },
            "baseline_1951_1980": {
                "annual_mm": _safe_mean(rain_annual[r_base_slice, d]),
                "jjas_mm": _safe_mean(rain_jjas[r_base_slice, d]),
                "r95p_share": _safe_mean(rain_r95p_share[r_base_slice, d]),
                "rx1day_mm": _safe_mean(rain_rx1day[r_base_slice, d]),
                "sdii": _safe_mean(rain_sdii[r_base_slice, d]),
                "cdd_jjas": _safe_mean(rain_cdd_jjas[r_base_slice, d]),
                "pet_mm": _safe_mean(temp_pet_mm[t_base_slice, d]),
                "p_minus_pet_mm": _safe_mean(temp_p_minus_pet[t_base_slice, d]),
            },
            "shifts": shifts[d],
            "whiplash_index": w_idx,
            "dual_significant_whiplash": dual_sig,
            "trends_1901_2025": {k: trends_1901[k][d] for k in trends_1901},
            "trends_1951_2025": {k: trends_1951[k][d] for k in trends_1951},
            "decadal_rain_mm": decadal_rain,
        })

    # National & Macro-region annual 1901-2025 series (and 1951-2025 temp/PET)
    reg_indices = {
        reg: [i for i, rec in enumerate(district_records) if rec["macro_region"] == reg and rec["imd_rain_complete"]]
        for reg in MACRO_REGIONS
    }
    covered_idx = [i for i, rec in enumerate(district_records) if rec["imd_rain_complete"]]

    def series_means(mat: np.ndarray, idxs: list[int]) -> list[float | None]:
        sub = mat[:, idxs]
        return [_clean_val(float(np.nanmean(sub[r])), 2) if np.any(np.isfinite(sub[r])) else None for r in range(sub.shape[0])]

    national_series = {
        "years_rain": RAIN_YEARS,
        "annual_mm": series_means(rain_annual, covered_idx),
        "jjas_mm": series_means(rain_jjas, covered_idx),
        "r95p_share": series_means(rain_r95p_share, covered_idx),
        "cdd_jjas": series_means(rain_cdd_jjas, covered_idx),
        "years_temp": TEMP_YEARS,
        "pet_mm": series_means(temp_pet_mm, [i for i in covered_idx if district_records[i]["imd_temp_covered"]]),
        "tmax_mean": series_means(temp_tmax_mean, [i for i in covered_idx if district_records[i]["imd_temp_covered"]]),
        "tmin_mean": series_means(temp_tmin_mean, [i for i in covered_idx if district_records[i]["imd_temp_covered"]]),
    }
    regional_series = {}
    for reg in MACRO_REGIONS:
        idxs = reg_indices[reg]
        t_idxs = [i for i in idxs if district_records[i]["imd_temp_covered"]]
        regional_series[reg] = {
            "n_districts_total": sum(1 for rec in district_records if rec["macro_region"] == reg),
            "n_districts_covered": len(idxs),
            "annual_mm": series_means(rain_annual, idxs),
            "r95p_share": series_means(rain_r95p_share, idxs),
            "cdd_jjas": series_means(rain_cdd_jjas, idxs),
            "pet_mm": series_means(temp_pet_mm, t_idxs),
        }

    # FDR summary counts across all covered districts
    fdr_summary: dict[str, dict[str, Any]] = {}
    for period_label, tdict in (("1901_2025", trends_1901), ("1951_2025", trends_1951)):
        fdr_summary[period_label] = {}
        for metric, items in tdict.items():
            valid_items = [x for x in items if x["p"] is not None and x["q"] is not None]
            pos_nom = sum(1 for x in valid_items if x["p"] < 0.05 and (x["slope_decade"] or 0) > 0)
            neg_nom = sum(1 for x in valid_items if x["p"] < 0.05 and (x["slope_decade"] or 0) < 0)
            pos_fdr = sum(1 for x in valid_items if x["p"] < 0.05 and x["q"] < 0.10 and (x["slope_decade"] or 0) > 0)
            neg_fdr = sum(1 for x in valid_items if x["p"] < 0.05 and x["q"] < 0.10 and (x["slope_decade"] or 0) < 0)
            fdr_summary[period_label][metric] = {
                "n_tested": len(valid_items),
                "pos_p05": pos_nom,
                "neg_p05": neg_nom,
                "pos_fdr10": pos_fdr,
                "neg_fdr10": neg_fdr,
            }

    out_path = tdir / "results" / "district_climate_metrics.json"
    out_payload = {
        "metadata": {
            "rain_years": [1901, 2025],
            "temp_years": [1951, 2025],
            "baseline_period": [BASE_START, BASE_END],
            "recent_period": [REC_START, REC_END],
            "n_districts": n_dist,
            "n_rain_covered": sum(1 for rec in district_records if rec["imd_rain_covered"]),
            "n_rain_complete": len(covered_idx),
            "n_temp_covered": sum(1 for rec in district_records if rec["imd_temp_covered"]),
            "dual_significant_whiplash_count": dual_sig_whiplash_count,
            "decadal_bins": decadal_bins,
            "macro_regions": MACRO_REGIONS,
        },
        "fdr_summary": fdr_summary,
        "national_series": national_series,
        "regional_series": regional_series,
        "districts": district_records,
    }
    tmp_out = out_path.with_suffix(".json.tmp")
    tmp_out.write_text(json.dumps(out_payload, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_out, out_path)

    return {
        "outputs": [
            "results/district_climate_metrics.json",
            "results/district_daily_rain_1996_2025.npz",
        ],
        "metrics": {
            "n_districts": n_dist,
            "n_rain_covered": sum(1 for rec in district_records if rec["imd_rain_covered"]),
            "n_rain_complete": len(covered_idx),
            "dual_significant_whiplash_count": dual_sig_whiplash_count,
            "climate_json_bytes": out_path.stat().st_size,
            "npz_bytes": npz_path.stat().st_size,
        },
    }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
