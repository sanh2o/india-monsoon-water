"""Stage 01: Fetch Census 2011 CSV, load 641 DataMeet district polygons,
sample Terrarium z7 DEM elevation/slope, and emit simplified GeoJSON + metadata.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import re
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np
import shapefile
from PIL import Image
from shapely.geometry import Point, mapping, shape

CENSUS_URL = (
    "https://raw.githubusercontent.com/nishusharma1608/"
    "India-Census-2011-Analysis/master/india-districts-census-2011.csv"
)
EARTH_AUTHALIC_R_KM = 6371.007181
EARTH_CIRCUM_M = 40075016.686


def resolve_paths(theme_dir: Path | None = None) -> tuple[Path, Path, Path]:
    tdir = Path(theme_dir).resolve() if theme_dir else Path(__file__).resolve().parents[1]
    main_dir = tdir.parents[1]
    hydrodata_dir = Path(os.environ.get("HYDRODATA_DIR", str(Path.home() / "hydrodata"))).expanduser().resolve()
    dem_dir = main_dir / "base" / "dem_terrarium_z7"
    return tdir, hydrodata_dir, dem_dir


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_census_csv(out_path: Path) -> str:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if not (out_path.is_file() and out_path.stat().st_size > 10000):
        req = urllib.request.Request(
            CENSUS_URL,
            headers={"User-Agent": "IndiaMonsoonWater/1.0 (TeraIndia scientific pipeline)"},
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
        tmp = out_path.with_suffix(".csv.tmp")
        tmp.write_bytes(data)
        os.replace(tmp, out_path)
    return sha256_file(out_path)


def _ring_spherical_area_km2(coords: list[tuple[float, float]]) -> float:
    if len(coords) < 3:
        return 0.0
    lam = np.radians([c[0] for c in coords])
    phi = np.radians([c[1] for c in coords])
    if lam[0] != lam[-1] or phi[0] != phi[-1]:
        lam = np.append(lam, lam[0])
        phi = np.append(phi, phi[0])
    dlon = lam[1:] - lam[:-1]
    # Wrap dateline jumps if any
    dlon = (dlon + math.pi) % (2 * math.pi) - math.pi
    area_sr = abs(0.5 * np.sum(dlon * (2.0 + np.sin(phi[:-1]) + np.sin(phi[1:]))))
    return float(area_sr * (EARTH_AUTHALIC_R_KM ** 2))


def polygon_geodesic_area_km2(geom: Any) -> float:
    if geom.geom_type == "Polygon":
        total = _ring_spherical_area_km2(list(geom.exterior.coords))
        for hole in geom.interiors:
            total -= _ring_spherical_area_km2(list(hole.coords))
        return max(0.0, total)
    if geom.geom_type == "MultiPolygon":
        return sum(polygon_geodesic_area_km2(p) for p in geom.geoms)
    return 0.0


def _round_coords(coords: Any, ndigits: int = 3) -> Any:
    if isinstance(coords, (int, float)):
        return round(float(coords), ndigits)
    return [_round_coords(c, ndigits) for c in coords]


def _latlon_to_tile_px(lat: float, lon: float, z: int = 7) -> tuple[int, int, int, int]:
    n = 2 ** z
    x_float = (lon + 180.0) / 360.0 * n
    lat_c = max(-85.0511, min(85.0511, lat))
    lat_rad = math.radians(lat_c)
    y_float = (1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n
    tx = int(math.floor(x_float))
    ty = int(math.floor(y_float))
    px = min(255, max(0, int((x_float - tx) * 256)))
    py = min(255, max(0, int((y_float - ty) * 256)))
    return tx, ty, px, py


class DemSampler:
    def __init__(self, dem_dir: Path) -> None:
        self.dem_dir = dem_dir
        self._cache: dict[tuple[int, int], np.ndarray | None] = {}

    def _load_tile(self, tx: int, ty: int) -> np.ndarray | None:
        key = (tx, ty)
        if key not in self._cache:
            p = self.dem_dir / f"7_{tx}_{ty}.png"
            if not p.is_file():
                self._cache[key] = None
            else:
                arr = np.asarray(Image.open(p).convert("RGB"), dtype=np.float64)
                elev = (arr[:, :, 0] * 256.0 + arr[:, :, 1] + arr[:, :, 2] / 256.0) - 32768.0
                self._cache[key] = elev
        return self._cache[key]

    def sample_point(self, lat: float, lon: float) -> tuple[float, float] | None:
        tx, ty, px, py = _latlon_to_tile_px(lat, lon, z=7)
        elev_arr = self._load_tile(tx, ty)
        if elev_arr is None:
            return None
        elev = float(elev_arr[py, px])
        # Compute local terrain slope (%) using adjacent pixels within tile
        px0, px1 = max(0, px - 1), min(255, px + 1)
        py0, py1 = max(0, py - 1), min(255, py + 1)
        m_per_px = EARTH_CIRCUM_M * math.cos(math.radians(lat)) / (128 * 256)
        dx_m = max(1.0, (px1 - px0) * m_per_px)
        dy_m = max(1.0, (py1 - py0) * m_per_px)
        dz_dx = (float(elev_arr[py, px1]) - float(elev_arr[py, px0])) / dx_m
        dz_dy = (float(elev_arr[py1, px]) - float(elev_arr[py0, px])) / dy_m
        slope_pct = math.hypot(dz_dx, dz_dy) * 100.0
        return elev, slope_pct

    def sample_district(self, geom: Any) -> dict[str, Any]:
        minx, miny, maxx, maxy = geom.bounds
        pts: list[tuple[float, float]] = []
        # 5x5 grid inside bbox filtered to polygon
        xs = np.linspace(minx, maxx, 7)[1:-1]
        ys = np.linspace(miny, maxy, 7)[1:-1]
        for y in ys:
            for x in xs:
                if geom.contains(Point(float(x), float(y))):
                    pts.append((float(y), float(x)))
        if len(pts) < 3:
            rp = geom.representative_point()
            c = geom.centroid
            for pt in (c, rp):
                pts.append((float(pt.y), float(pt.x)))
        elevs: list[float] = []
        slopes: list[float] = []
        for lat, lon in pts:
            res = self.sample_point(lat, lon)
            if res is not None:
                elevs.append(res[0])
                slopes.append(res[1])
        if not elevs:
            return {"elev_mean_m": None, "elev_p90_m": None, "slope_mean_pct": None, "dem_samples": 0}
        return {
            "elev_mean_m": round(float(np.mean(elevs)), 1),
            "elev_p90_m": round(float(np.percentile(elevs, 90)), 1),
            "slope_mean_pct": round(float(np.mean(slopes)), 2),
            "dem_samples": len(elevs),
        }


def _norm_name(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def load_census_lookup(csv_path: Path) -> tuple[dict[int, dict[str, str]], dict[tuple[str, str], dict[str, str]]]:
    by_code: dict[int, dict[str, str]] = {}
    by_name: dict[tuple[str, str], dict[str, str]] = {}
    with csv_path.open("r", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            code = int(row["District code"])
            by_code[code] = row
            by_name[(_norm_name(row["District name"]), _norm_name(row["State name"]))] = row
    return by_code, by_name


def extract_census_fields(row: dict[str, str]) -> dict[str, Any]:
    pop = int(row["Population"])
    hh = int(row["Households"])
    rural_hh = int(row["Rural_Households"])
    workers = int(row["Workers"])
    cult = int(row["Cultivator_Workers"])
    agri = int(row["Agricultural_Workers"])

    loc_within = int(row["Location_of_drinking_water_source_Within_the_premises_Households"])
    loc_near = int(row["Location_of_drinking_water_source_Near_the_premises_Households"])
    loc_away = int(row["Location_of_drinking_water_source_Away_Households"])
    hl_hh = loc_within + loc_near + loc_away

    tap = int(row["Main_source_of_drinking_water_Tapwater_Households"])
    gw_bore = int(row["Main_source_of_drinking_water_Handpump_Tubewell_Borewell_Households"])
    uncov_well = int(row["Main_source_of_drinking_water_Un_covered_well_Households"])
    surf = (
        int(row["Main_source_of_drinking_water_Spring_Households"])
        + int(row["Main_source_of_drinking_water_River_Canal_Households"])
        + int(row["Main_source_of_drinking_water_Tank_Pond_Lake_Households"])
    )
    elec = int(row["Housholds_with_Electric_Lighting"])

    def pct(num: int, den: int) -> float | None:
        return round(100.0 * num / den, 2) if den > 0 else None

    return {
        "population": pop,
        "households": hh,
        "houselisting_households": hl_hh,
        "rural_hh_pct": pct(rural_hh, hh),
        "cultivator_agri_worker_pct": pct(cult + agri, workers),
        "tapwater_pct": pct(tap, hl_hh),
        "gw_bore_handpump_pct": pct(gw_bore, hl_hh),
        "uncovered_well_pct": pct(uncov_well, hl_hh),
        "surface_water_pct": pct(surf, hl_hh),
        "water_away_pct": pct(loc_away, hl_hh),
        "electric_lighting_pct": pct(elec, hl_hh),
    }


def run(theme_dir: Path | None = None) -> dict[str, Any]:
    tdir, hydrodata_dir, dem_dir = resolve_paths(theme_dir)
    census_csv_path = tdir / "raw_data" / "census_2011_districts.csv"
    census_sha = download_census_csv(census_csv_path)
    by_code, by_name = load_census_lookup(census_csv_path)

    shp_path = hydrodata_dir / "raw" / "datameet_maps" / "Districts" / "Census_2011" / "2011_Dist.shp"
    if not shp_path.is_file():
        raise FileNotFoundError(f"Missing DataMeet shapefile: {shp_path}")
    if not dem_dir.is_dir():
        raise FileNotFoundError(f"Missing Terrarium DEM z7 dir: {dem_dir}")

    sf = shapefile.Reader(str(shp_path))
    sampler = DemSampler(dem_dir)

    districts_meta: list[dict[str, Any]] = []
    geo_features: list[dict[str, Any]] = []
    matched_count = 0
    unmatched_codes: list[int] = []

    for sr in sf.shapeRecords():
        rec = sr.record.as_dict()
        censuscode = int(rec["censuscode"])
        district_name = str(rec["DISTRICT"]).strip()
        state_name = str(rec["ST_NM"]).strip()
        st_cen_cd = int(rec["ST_CEN_CD"])
        dt_cen_cd = int(rec["DT_CEN_CD"])

        geom = shape(sr.shape.__geo_interface__)
        if not geom.is_valid:
            geom = geom.buffer(0)

        centroid = geom.centroid
        area_km2 = round(polygon_geodesic_area_km2(geom), 2)
        minx, miny, maxx, maxy = geom.bounds
        dem_stats = sampler.sample_district(geom)

        row = by_code.get(censuscode)
        match_method = "censuscode"
        if row is None:
            row = by_name.get((_norm_name(district_name), _norm_name(state_name)))
            match_method = "name_fallback" if row is not None else "unmatched"

        if row is not None:
            matched_count += 1
            census_fields = extract_census_fields(row)
            census_matched = True
        else:
            unmatched_codes.append(censuscode)
            census_matched = False
            census_fields = {
                "population": None,
                "households": None,
                "houselisting_households": None,
                "rural_hh_pct": None,
                "cultivator_agri_worker_pct": None,
                "tapwater_pct": None,
                "gw_bore_handpump_pct": None,
                "uncovered_well_pct": None,
                "surface_water_pct": None,
                "water_away_pct": None,
                "electric_lighting_pct": None,
            }

        districts_meta.append({
            "censuscode": censuscode,
            "district": district_name,
            "state": state_name,
            "st_cen_cd": st_cen_cd,
            "dt_cen_cd": dt_cen_cd,
            "centroid_lat": round(float(centroid.y), 4),
            "centroid_lon": round(float(centroid.x), 4),
            "area_km2": area_km2,
            "bbox": [round(float(minx), 4), round(float(miny), 4), round(float(maxx), 4), round(float(maxy), 4)],
            **dem_stats,
            "census_matched": census_matched,
            "census_match_method": match_method,
            **census_fields,
        })

        simp = geom.simplify(0.025, preserve_topology=True)
        if simp.is_empty:
            simp = geom
        geo_dict = mapping(simp)
        geo_dict["coordinates"] = _round_coords(geo_dict["coordinates"], 3)
        geo_features.append({
            "type": "Feature",
            "properties": {
                "censuscode": censuscode,
                "district": district_name,
                "state": state_name,
                "st_cen_cd": st_cen_cd,
                "dt_cen_cd": dt_cen_cd,
                "area_km2": area_km2,
                "centroid_lat": round(float(centroid.y), 4),
                "centroid_lon": round(float(centroid.x), 4),
            },
            "geometry": geo_dict,
        })

    districts_meta.sort(key=lambda d: d["censuscode"])
    geo_features.sort(key=lambda f: f["properties"]["censuscode"])

    geo_path = tdir / "web" / "data" / "india_districts_geo.json"
    geo_path.parent.mkdir(parents=True, exist_ok=True)
    geo_payload = {"type": "FeatureCollection", "features": geo_features}
    tmp_geo = geo_path.with_suffix(".json.tmp")
    tmp_geo.write_text(json.dumps(geo_payload, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_geo, geo_path)

    meta_path = tdir / "results" / "districts_meta.json"
    meta_path.parent.mkdir(parents=True, exist_ok=True)
    meta_payload = {
        "metadata": {
            "source_shapefile": "datameet_maps/Districts/Census_2011/2011_Dist.shp",
            "census_url": CENSUS_URL,
            "census_csv_sha256": census_sha,
            "dem_source": "base/dem_terrarium_z7",
            "n_districts": len(districts_meta),
            "census_matched_count": matched_count,
            "census_unmatched_codes": unmatched_codes,
        },
        "districts": districts_meta,
    }
    tmp_meta = meta_path.with_suffix(".json.tmp")
    tmp_meta.write_text(json.dumps(meta_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp_meta, meta_path)

    return {
        "outputs": [
            "raw_data/census_2011_districts.csv",
            "web/data/india_districts_geo.json",
            "results/districts_meta.json",
        ],
        "metrics": {
            "n_districts": len(districts_meta),
            "census_matched_count": matched_count,
            "census_unmatched_codes": unmatched_codes,
            "geo_bytes": geo_path.stat().st_size,
            "census_csv_sha256": census_sha,
        },
    }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
