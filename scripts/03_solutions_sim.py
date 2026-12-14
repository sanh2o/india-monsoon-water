"""Stage 03: Exact 10,958-day (1996-2025) mass-balance simulation of Rooftop RWH,
Village Check-Dam MAR, and Solar Micro-Irrigation across 641 Indian districts,
exporting compact web payloads and authoritative paper_metrics.json.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
from typing import Any

import numpy as np

ROOF_AREA_M2 = 100.0
ROOF_RUNOFF_COEFF = 0.85
FIRST_FLUSH_MM = 1.0
HH_SIZE = 5
JJM_LPCD = 55.0
CPHEEO_LPCD = 135.0
TANK_SIZES_KL = [5, 10, 15, 20, 35, 50]
CAPEX_PER_KL = 4500.0
CAPEX_FIXED = 8000.0
TANK_LIFE_YR = 20
DISCOUNT_RATE = 0.08
CRF = DISCOUNT_RATE * ((1.0 + DISCOUNT_RATE) ** TANK_LIFE_YR) / (((1.0 + DISCOUNT_RATE) ** TANK_LIFE_YR) - 1.0)
OM_ANNUAL_INR = 1200.0
TANKER_PRICE_INR_KL = 150.0

CHECKDAM_CATCHMENT_M2 = 100000.0  # 10 ha
CHECKDAM_BASIN_M3 = 15000.0
CHECKDAM_POND_AREA_M2 = 5000.0
CHECKDAM_PERC_M_DAY = 0.012       # 12 mm/day
CHECKDAM_STORM_THRESH_MM = 25.0
CHECKDAM_CAPEX_INR = 1200000.0    # 12 lakh INR
RABI_WATER_NORM_M3_HA = 3000.0    # 300 mm = 3000 m3/ha
RABI_NET_MARGIN_INR_HA = 35000.0  # conservative supplemental Rabi crop value/ha/yr

DRIP_EFF_SAVING_FRAC = 0.38
FLOOD_IRRIG_EFF = 0.55
N_SIM_YEARS = 30.0


def simulate_rwh_daily(
    rain_mm: np.ndarray,
    tank_kl: float,
    demand_kl_day: float,
    roof_m2: float = ROOF_AREA_M2,
    runoff_coeff: float = ROOF_RUNOFF_COEFF,
    first_flush_mm: float = FIRST_FLUSH_MM,
) -> dict[str, float | None]:
    """Exact daily mass-balance for Rooftop Rainwater Harvesting."""
    n = len(rain_mm)
    storage = 0.0
    total_inflow = 0.0
    total_supplied = 0.0
    total_spill = 0.0
    reliable_days = 0

    prev_rain = 0.0
    factor = roof_m2 * runoff_coeff / 1000.0  # mm -> kL

    for t in range(n):
        r = float(rain_mm[t])
        if not math.isfinite(r) or r < 0.0:
            r = 0.0
        if r > 0.0:
            # First-flush applies on the opening day of each distinct rain event
            eff_r = max(0.0, r - first_flush_mm) if prev_rain <= 0.1 else r
            inflow = eff_r * factor
        else:
            inflow = 0.0
        prev_rain = r

        avail = storage + inflow
        spill = avail - tank_kl if avail > tank_kl else 0.0
        stored_mid = avail - spill
        supplied = demand_kl_day if stored_mid >= demand_kl_day else stored_mid
        storage = stored_mid - supplied

        total_inflow += inflow
        total_supplied += supplied
        total_spill += spill
        if supplied >= demand_kl_day - 1e-9:
            reliable_days += 1

    # Mass conservation check: total_inflow == total_supplied + total_spill + storage
    mass_err = abs(total_inflow - (total_supplied + total_spill + storage))
    if mass_err > 1e-5:
        raise AssertionError(f"RWH mass balance violation: {mass_err}")

    yrs = n / 365.25 if abs(n - 10958) > 10 else N_SIM_YEARS
    harvested_yr = total_supplied / yrs
    spill_yr = total_spill / yrs
    rel_days_yr = reliable_days / yrs

    capex = CAPEX_PER_KL * tank_kl + CAPEX_FIXED
    annual_cost = capex * CRF + OM_ANNUAL_INR
    lcoh = annual_cost / harvested_yr if harvested_yr > 1e-6 else None
    net_tanker_sav = harvested_yr * TANKER_PRICE_INR_KL - OM_ANNUAL_INR
    payback = capex / net_tanker_sav if net_tanker_sav > 1e-6 else None

    return {
        "tank_kl": float(tank_kl),
        "reliable_days_yr": round(rel_days_yr, 1),
        "reliability_pct": round(100.0 * reliable_days / n, 1),
        "harvested_kl_yr": round(harvested_yr, 2),
        "spill_kl_yr": round(spill_yr, 2),
        "capex_inr": round(capex, 0),
        "lcoh_inr_kl": round(lcoh, 1) if lcoh is not None else None,
        "payback_yr_tanker": round(payback, 1) if payback is not None else None,
        "mass_err_kl": mass_err,
    }


def slope_to_burst_runoff(slope_pct: float | None) -> float:
    s = 2.0 if slope_pct is None or not math.isfinite(slope_pct) else float(slope_pct)
    if s <= 2.0:
        return 0.20
    if s >= 8.0:
        return 0.45
    return 0.20 + ((s - 2.0) / 6.0) * (0.45 - 0.20)


def simulate_checkdam_daily(
    rain_mm: np.ndarray,
    pet_mm: np.ndarray,
    slope_pct: float | None,
) -> dict[str, float | None]:
    """Exact daily mass-balance for 10 ha Village Check-Dam / MAR basin (15,000 m3)."""
    n = len(rain_mm)
    c_runoff = slope_to_burst_runoff(slope_pct)
    inflow_factor = CHECKDAM_CATCHMENT_M2 * 0.001 * c_runoff  # mm -> m3 for >25 mm storms

    storage = 0.0
    total_inflow = 0.0
    total_spill = 0.0
    total_recharged = 0.0
    total_evap = 0.0

    perc_pot_base = CHECKDAM_PERC_M_DAY * CHECKDAM_POND_AREA_M2
    finite_pet = pet_mm[np.isfinite(pet_mm)]
    fallback_pet = float(np.mean(finite_pet)) if len(finite_pet) > 0 else 4.5

    for t in range(n):
        r = float(rain_mm[t])
        p = float(pet_mm[t])
        if not math.isfinite(r) or r < 0.0:
            r = 0.0
        if not math.isfinite(p) or p < 0.0:
            p = fallback_pet

        inflow = r * inflow_factor if r > CHECKDAM_STORM_THRESH_MM else 0.0
        avail = storage + inflow
        spill = avail - CHECKDAM_BASIN_M3 if avail > CHECKDAM_BASIN_M3 else 0.0
        stor_mid = avail - spill

        if stor_mid > 0.0:
            evap_pot = (p * 0.001) * CHECKDAM_POND_AREA_M2
            tot_loss_pot = perc_pot_base + evap_pot
            scale = 1.0 if stor_mid >= tot_loss_pot else (stor_mid / tot_loss_pot)
            rech = perc_pot_base * scale
            evap = evap_pot * scale
            storage = stor_mid - rech - evap
        else:
            rech = 0.0
            evap = 0.0
            storage = 0.0

        total_inflow += inflow
        total_spill += spill
        total_recharged += rech
        total_evap += evap

    mass_err = abs(total_inflow - (total_spill + total_recharged + total_evap + storage))
    if mass_err > 1e-4:
        raise AssertionError(f"Check-dam mass balance violation: {mass_err}")

    yrs = n / 365.25 if abs(n - 10958) > 10 else N_SIM_YEARS
    annual_recharge_ml = (total_recharged / yrs) / 1000.0
    captured_pct = 100.0 * (total_inflow - total_spill) / total_inflow if total_inflow > 1e-6 else 0.0
    irrigable_ha = (annual_recharge_ml * 1000.0) / RABI_WATER_NORM_M3_HA
    annual_benefit = irrigable_ha * RABI_NET_MARGIN_INR_HA
    payback = CHECKDAM_CAPEX_INR / annual_benefit if annual_benefit > 1e-6 else None

    return {
        "c_runoff": round(c_runoff, 3),
        "annual_recharge_ml": round(annual_recharge_ml, 2),
        "flash_flood_captured_pct": round(captured_pct, 1),
        "irrigable_ha_rabi": round(irrigable_ha, 2),
        "payback_yr_mar": round(payback, 1) if payback is not None else None,
        "mass_err_m3": mass_err,
    }


def simulate_solar_drip(annual_mm: float | None, pet_mm: float | None) -> dict[str, float | None]:
    if annual_mm is None or pet_mm is None:
        return {
            "crop_water_deficit_mm": None,
            "flood_gross_kl_ha_yr": None,
            "drip_saving_kl_ha_yr": None,
        }
    # Net agricultural irrigation requirement: 80% of PET minus 70% effective annual rainfall
    deficit_mm = max(0.0, 0.80 * pet_mm - 0.70 * annual_mm)
    flood_gross_kl = deficit_mm * 10.0 / FLOOD_IRRIG_EFF
    drip_saving_kl = flood_gross_kl * DRIP_EFF_SAVING_FRAC
    return {
        "crop_water_deficit_mm": round(deficit_mm, 1),
        "flood_gross_kl_ha_yr": round(flood_gross_kl, 1),
        "drip_saving_kl_ha_yr": round(drip_saving_kl, 1),
    }


def _clean_num(val: Any) -> Any:
    if isinstance(val, float) and not math.isfinite(val):
        return None
    return val


def _mean_or_none(vals: list[float | None]) -> float | None:
    clean = [float(v) for v in vals if v is not None and math.isfinite(float(v))]
    return round(float(np.mean(clean)), 2) if clean else None


def run(theme_dir: Path | None = None) -> dict[str, Any]:
    tdir = Path(theme_dir).resolve() if theme_dir else Path(__file__).resolve().parents[1]
    meta_data = json.loads((tdir / "results" / "districts_meta.json").read_text(encoding="utf-8"))
    clim_data = json.loads((tdir / "results" / "district_climate_metrics.json").read_text(encoding="utf-8"))
    npz = np.load(tdir / "results" / "district_daily_rain_1996_2025.npz")

    meta_by_code = {int(d["censuscode"]): d for d in meta_data["districts"]}
    clim_by_code = {int(d["censuscode"]): d for d in clim_data["districts"]}
    npz_codes = npz["censuscodes"]
    years_vec = npz["years"]
    rain_mat = npz["rain_mm"]
    pet_mat = npz["pet_mm"]

    code_to_col = {int(c): idx for idx, c in enumerate(npz_codes)}
    year_slices = {int(y): np.where(years_vec == y)[0] for y in range(1996, 2026)}

    jjm_demand_kl = HH_SIZE * JJM_LPCD / 1000.0       # 0.275 kL/day
    cpheeo_demand_kl = HH_SIZE * CPHEEO_LPCD / 1000.0 # 0.675 kL/day

    daily_profiles: dict[str, Any] = {}
    web_districts: list[dict[str, Any]] = []

    max_rwh_mass_err = 0.0
    max_mar_mass_err = 0.0

    for dm in meta_data["districts"]:
        code = int(dm["censuscode"])
        cm = clim_by_code[code]
        col = code_to_col[code]
        covered = bool(cm["imd_rain_complete"])

        if covered:
            r_series = rain_mat[:, col].astype(np.float64)
            p_series = pet_mat[:, col].astype(np.float64)

            # Solution A across all 6 tank sizes (JJM 55 LPCD) & 20 kL benchmark for CPHEEO 135 LPCD
            curve_jjm = []
            for tkl in TANK_SIZES_KL:
                res = simulate_rwh_daily(r_series, float(tkl), jjm_demand_kl)
                max_rwh_mass_err = max(max_rwh_mass_err, float(res.pop("mass_err_kl")))
                curve_jjm.append(res)

            res_20_cpheeo = simulate_rwh_daily(r_series, 20.0, cpheeo_demand_kl)
            max_rwh_mass_err = max(max_rwh_mass_err, float(res_20_cpheeo.pop("mass_err_kl")))

            # Optimal tank size: minimum LCOH among sizes achieving >=50% of 50 kL harvested water
            max_harv = max(item["harvested_kl_yr"] or 0.0 for item in curve_jjm)
            candidates = [item for item in curve_jjm if item["lcoh_inr_kl"] is not None and (item["harvested_kl_yr"] or 0.0) >= 0.5 * max_harv]
            if not candidates:
                candidates = [item for item in curve_jjm if item["lcoh_inr_kl"] is not None]
            opt_entry = min(candidates, key=lambda x: float(x["lcoh_inr_kl"])) if candidates else curve_jjm[3]
            rwh_20_jjm = next(item for item in curve_jjm if int(item["tank_kl"]) == 20)

            # Solution B: Check-Dam MAR
            mar_res = simulate_checkdam_daily(r_series, p_series, dm["slope_mean_pct"])
            max_mar_mass_err = max(max_mar_mass_err, float(mar_res.pop("mass_err_m3")))

            # Solution C: Solar Drip
            drip_res = simulate_solar_drip(cm["recent_1996_2025"]["annual_mm"], cm["recent_1996_2025"]["pet_mm"])

            # Daily profiles: driest, median, wettest real IMD years (1996-2025) -> 365 uint16 tenths-of-mm
            yr_totals = []
            for y in range(1996, 2026):
                sl = year_slices[y]
                tot = float(np.nansum(r_series[sl]))
                yr_totals.append((tot, y, sl))
            yr_totals.sort(key=lambda t: t[0])
            driest_t, median_t, wettest_t = yr_totals[0], yr_totals[len(yr_totals) // 2], yr_totals[-1]

            def to_tmm365(sl: np.ndarray) -> list[int]:
                vals = np.clip(np.nan_to_num(r_series[sl][:365], nan=0.0), 0.0, 6500.0)
                return [int(round(v * 10.0)) for v in vals]

            daily_profiles[str(code)] = {
                "driest": {"year": int(driest_t[1]), "annual_mm": round(driest_t[0], 1), "rain_tmm": to_tmm365(driest_t[2])},
                "median": {"year": int(median_t[1]), "annual_mm": round(median_t[0], 1), "rain_tmm": to_tmm365(median_t[2])},
                "wettest": {"year": int(wettest_t[1]), "annual_mm": round(wettest_t[0], 1), "rain_tmm": to_tmm365(wettest_t[2])},
            }

            solutions = {
                "rwh_optimal_tank_kl": int(opt_entry["tank_kl"]),
                "rwh_optimal_lcoh_inr_kl": opt_entry["lcoh_inr_kl"],
                "rwh_optimal_payback_yr": opt_entry["payback_yr_tanker"],
                "rwh_20kl_jjm": rwh_20_jjm,
                "rwh_20kl_cpheeo": {
                    "reliable_days_yr": res_20_cpheeo["reliable_days_yr"],
                    "harvested_kl_yr": res_20_cpheeo["harvested_kl_yr"],
                    "lcoh_inr_kl": res_20_cpheeo["lcoh_inr_kl"],
                    "payback_yr_tanker": res_20_cpheeo["payback_yr_tanker"],
                },
                "rwh_curve_jjm": [
                    [int(x["tank_kl"]), x["reliable_days_yr"], x["harvested_kl_yr"], x["lcoh_inr_kl"], x["payback_yr_tanker"]]
                    for x in curve_jjm
                ],
                "mar_checkdam": mar_res,
                "solar_drip": drip_res,
            }
        else:
            solutions = {
                "rwh_optimal_tank_kl": None,
                "rwh_optimal_lcoh_inr_kl": None,
                "rwh_optimal_payback_yr": None,
                "rwh_20kl_jjm": None,
                "rwh_20kl_cpheeo": None,
                "rwh_curve_jjm": None,
                "mar_checkdam": None,
                "solar_drip": simulate_solar_drip(None, None),
            }

        rec = cm["recent_1996_2025"]
        sh = cm["shifts"]
        t1901 = cm["trends_1901_2025"]
        t1951 = cm["trends_1951_2025"]

        web_districts.append({
            "censuscode": code,
            "district": dm["district"],
            "state": dm["state"],
            "macro_region": cm["macro_region"],
            "lat": dm["centroid_lat"],
            "lon": dm["centroid_lon"],
            "area_km2": dm["area_km2"],
            "elev_mean_m": dm["elev_mean_m"],
            "elev_p90_m": dm["elev_p90_m"],
            "slope_mean_pct": dm["slope_mean_pct"],
            "census_matched": dm["census_matched"],
            "population": dm["population"],
            "households": dm["households"],
            "rural_hh_pct": dm["rural_hh_pct"],
            "cultivator_agri_worker_pct": dm["cultivator_agri_worker_pct"],
            "tapwater_pct": dm["tapwater_pct"],
            "gw_bore_handpump_pct": dm["gw_bore_handpump_pct"],
            "uncovered_well_pct": dm["uncovered_well_pct"],
            "surface_water_pct": dm["surface_water_pct"],
            "water_away_pct": dm["water_away_pct"],
            "electric_lighting_pct": dm["electric_lighting_pct"],
            "imd_rain_covered": cm["imd_rain_covered"],
            "imd_rain_complete": cm["imd_rain_complete"],
            "imd_temp_covered": cm["imd_temp_covered"],
            "rain_grid_method": cm["rain_grid_method"],
            "n_rain_cells": cm["n_rain_cells"],
            "annual_mm": rec["annual_mm"],
            "jjas_mm": rec["jjas_mm"],
            "wet_days": rec["wet_days"],
            "r50_days": rec["r50_days"],
            "rx1day_mm": rec["rx1day_mm"],
            "sdii": rec["sdii"],
            "cdd_jjas": rec["cdd_jjas"],
            "r95p_share": rec["r95p_share"],
            "tmax_mean": rec["tmax_mean"],
            "tmin_mean": rec["tmin_mean"],
            "pet_mm": rec["pet_mm"],
            "p_minus_pet_mm": rec["p_minus_pet_mm"],
            "hot_nights_ge28": rec["hot_nights_ge28"],
            "delta_annual_pct": sh["delta_annual_pct"],
            "delta_r95p_pp": sh["delta_r95p_pp"],
            "delta_rx1day_pct": sh["delta_rx1day_pct"],
            "delta_cdd_days": sh["delta_cdd_days"],
            "delta_pet_pct": sh["delta_pet_pct"],
            "delta_p_minus_pet_mm": sh["delta_p_minus_pet_mm"],
            "whiplash_index": cm["whiplash_index"],
            "dual_significant_whiplash": cm["dual_significant_whiplash"],
            "trend_1901_annual_slope": t1901["annual_mm"]["slope_decade"],
            "trend_1901_annual_p": t1901["annual_mm"]["p"],
            "trend_1901_annual_q": t1901["annual_mm"]["q"],
            "trend_1951_r95p_slope": t1951["r95p_share"]["slope_decade"],
            "trend_1951_r95p_p": t1951["r95p_share"]["p"],
            "trend_1951_r95p_q": t1951["r95p_share"]["q"],
            "trend_1951_cdd_slope": t1951["cdd_jjas"]["slope_decade"],
            "trend_1951_cdd_p": t1951["cdd_jjas"]["p"],
            "trend_1951_cdd_q": t1951["cdd_jjas"]["q"],
            "trend_1951_pet_slope": t1951["pet_mm"]["slope_decade"],
            "trend_1951_pet_p": t1951["pet_mm"]["p"],
            "trend_1951_pet_q": t1951["pet_mm"]["q"],
            "decadal_rain_mm": [int(round(v)) if v is not None else None for v in cm["decadal_rain_mm"]],
            **solutions,
        })

    # Write web/data/district_daily_profiles.json
    prof_path = tdir / "web" / "data" / "district_daily_profiles.json"
    tmp_prof = prof_path.with_suffix(".json.tmp")
    tmp_prof.write_text(json.dumps(daily_profiles, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_prof, prof_path)

    # Aggregate macro-region and state summaries
    complete_dists = [d for d in web_districts if d["imd_rain_complete"]]
    macro_summary = []
    for reg in clim_data["metadata"]["macro_regions"]:
        sub = [d for d in complete_dists if d["macro_region"] == reg]
        sub_all = [d for d in web_districts if d["macro_region"] == reg]
        pop_sum = sum(int(d["population"] or 0) for d in sub_all)
        macro_summary.append({
            "macro_region": reg,
            "n_districts_total": len(sub_all),
            "n_districts_complete": len(sub),
            "population_2011": pop_sum,
            "mean_annual_mm": _mean_or_none([d["annual_mm"] for d in sub]),
            "mean_pet_mm": _mean_or_none([d["pet_mm"] for d in sub]),
            "mean_p_minus_pet_mm": _mean_or_none([d["p_minus_pet_mm"] for d in sub]),
            "mean_delta_r95p_pp": _mean_or_none([d["delta_r95p_pp"] for d in sub]),
            "mean_delta_cdd_days": _mean_or_none([d["delta_cdd_days"] for d in sub]),
            "mean_delta_pet_pct": _mean_or_none([d["delta_pet_pct"] for d in sub]),
            "mean_whiplash_index": _mean_or_none([d["whiplash_index"] for d in sub]),
            "dual_sig_whiplash_count": sum(1 for d in sub if d["dual_significant_whiplash"]),
            "mean_rwh20_reliable_days_yr": _mean_or_none([d["rwh_20kl_jjm"]["reliable_days_yr"] for d in sub if d["rwh_20kl_jjm"]]),
            "mean_rwh20_lcoh_inr_kl": _mean_or_none([d["rwh_20kl_jjm"]["lcoh_inr_kl"] for d in sub if d["rwh_20kl_jjm"]]),
            "mean_mar_recharge_ml": _mean_or_none([d["mar_checkdam"]["annual_recharge_ml"] for d in sub if d["mar_checkdam"]]),
            "mean_drip_saving_kl_ha_yr": _mean_or_none([d["solar_drip"]["drip_saving_kl_ha_yr"] for d in sub]),
        })

    states = sorted({d["state"] for d in web_districts})
    state_table = []
    for st in states:
        sub_all = [d for d in web_districts if d["state"] == st]
        sub = [d for d in sub_all if d["imd_rain_complete"]]
        state_table.append({
            "state": st,
            "n_districts_total": len(sub_all),
            "n_districts_complete": len(sub),
            "population_2011": sum(int(d["population"] or 0) for d in sub_all),
            "mean_annual_mm": _mean_or_none([d["annual_mm"] for d in sub]),
            "mean_r95p_share": _mean_or_none([d["r95p_share"] for d in sub]),
            "mean_delta_r95p_pp": _mean_or_none([d["delta_r95p_pp"] for d in sub]),
            "mean_delta_cdd_days": _mean_or_none([d["delta_cdd_days"] for d in sub]),
            "mean_pet_mm": _mean_or_none([d["pet_mm"] for d in sub]),
            "mean_p_minus_pet_mm": _mean_or_none([d["p_minus_pet_mm"] for d in sub]),
            "mean_whiplash_index": _mean_or_none([d["whiplash_index"] for d in sub]),
            "dual_sig_whiplash_count": sum(1 for d in sub if d["dual_significant_whiplash"]),
            "mean_tapwater_pct": _mean_or_none([d["tapwater_pct"] for d in sub_all if d["census_matched"]]),
            "mean_gw_bore_pct": _mean_or_none([d["gw_bore_handpump_pct"] for d in sub_all if d["census_matched"]]),
            "mean_water_away_pct": _mean_or_none([d["water_away_pct"] for d in sub_all if d["census_matched"]]),
            "mean_rwh20_reliable_days_yr": _mean_or_none([d["rwh_20kl_jjm"]["reliable_days_yr"] for d in sub if d["rwh_20kl_jjm"]]),
            "mean_rwh20_payback_yr": _mean_or_none([d["rwh_20kl_jjm"]["payback_yr_tanker"] for d in sub if d["rwh_20kl_jjm"]]),
            "mean_mar_recharge_ml": _mean_or_none([d["mar_checkdam"]["annual_recharge_ml"] for d in sub if d["mar_checkdam"]]),
            "mean_drip_saving_kl_ha_yr": _mean_or_none([d["solar_drip"]["drip_saving_kl_ha_yr"] for d in sub]),
        })
    state_table.sort(key=lambda r: -(r["population_2011"] or 0))

    total_pop = sum(int(d["population"] or 0) for d in web_districts if d["census_matched"])
    total_hh = sum(int(d["households"] or 0) for d in web_districts if d["census_matched"])
    national_summary = {
        "n_districts_total": len(web_districts),
        "n_districts_rain_covered": sum(1 for d in web_districts if d["imd_rain_covered"]),
        "n_districts_rain_complete": len(complete_dists),
        "n_districts_temp_covered": sum(1 for d in web_districts if d["imd_temp_covered"]),
        "n_districts_census_matched": sum(1 for d in web_districts if d["census_matched"]),
        "population_2011_total": total_pop,
        "households_2011_total": total_hh,
        "mean_annual_mm_1996_2025": _mean_or_none([d["annual_mm"] for d in complete_dists]),
        "mean_jjas_mm_1996_2025": _mean_or_none([d["jjas_mm"] for d in complete_dists]),
        "mean_pet_mm_1996_2025": _mean_or_none([d["pet_mm"] for d in complete_dists]),
        "mean_p_minus_pet_mm_1996_2025": _mean_or_none([d["p_minus_pet_mm"] for d in complete_dists]),
        "mean_r95p_share_1996_2025": _mean_or_none([d["r95p_share"] for d in complete_dists]),
        "mean_delta_annual_pct": _mean_or_none([d["delta_annual_pct"] for d in complete_dists]),
        "mean_delta_r95p_pp": _mean_or_none([d["delta_r95p_pp"] for d in complete_dists]),
        "mean_delta_cdd_days": _mean_or_none([d["delta_cdd_days"] for d in complete_dists]),
        "mean_delta_pet_pct": _mean_or_none([d["delta_pet_pct"] for d in complete_dists]),
        "dual_significant_whiplash_count": sum(1 for d in complete_dists if d["dual_significant_whiplash"]),
        "rwh20_jjm_mean_reliable_days_yr": _mean_or_none([d["rwh_20kl_jjm"]["reliable_days_yr"] for d in complete_dists if d["rwh_20kl_jjm"]]),
        "rwh20_jjm_median_reliable_days_yr": round(float(np.median([d["rwh_20kl_jjm"]["reliable_days_yr"] for d in complete_dists if d["rwh_20kl_jjm"]])), 1),
        "rwh20_jjm_mean_harvested_kl_yr": _mean_or_none([d["rwh_20kl_jjm"]["harvested_kl_yr"] for d in complete_dists if d["rwh_20kl_jjm"]]),
        "rwh20_jjm_mean_lcoh_inr_kl": _mean_or_none([d["rwh_20kl_jjm"]["lcoh_inr_kl"] for d in complete_dists if d["rwh_20kl_jjm"]]),
        "rwh20_jjm_median_payback_yr": round(float(np.median([d["rwh_20kl_jjm"]["payback_yr_tanker"] for d in complete_dists if d["rwh_20kl_jjm"] and d["rwh_20kl_jjm"]["payback_yr_tanker"] is not None])), 1),
        "rwh20_jjm_districts_gt180_days": sum(1 for d in complete_dists if d["rwh_20kl_jjm"] and d["rwh_20kl_jjm"]["reliable_days_yr"] >= 180),
        "rwh20_cpheeo_mean_reliable_days_yr": _mean_or_none([d["rwh_20kl_cpheeo"]["reliable_days_yr"] for d in complete_dists if d["rwh_20kl_cpheeo"]]),
        "mar_mean_recharge_ml_yr": _mean_or_none([d["mar_checkdam"]["annual_recharge_ml"] for d in complete_dists if d["mar_checkdam"]]),
        "mar_mean_flash_flood_captured_pct": _mean_or_none([d["mar_checkdam"]["flash_flood_captured_pct"] for d in complete_dists if d["mar_checkdam"]]),
        "mar_mean_irrigable_ha_rabi": _mean_or_none([d["mar_checkdam"]["irrigable_ha_rabi"] for d in complete_dists if d["mar_checkdam"]]),
        "drip_mean_saving_kl_ha_yr": _mean_or_none([d["solar_drip"]["drip_saving_kl_ha_yr"] for d in complete_dists]),
    }

    # Build compact web/data/india_monsoon_water.json (< 1.5 MB)
    # Strip verbose rwh_curve_jjm from main atlas JSON? Wait: check size with & without!
    web_payload = {
        "metadata": {
            "rain_years": [1901, 2025],
            "temp_years": [1951, 2025],
            "sim_years": [1996, 2025],
            "sim_days": int(rain_mat.shape[0]),
            "decadal_bins": clim_data["metadata"]["decadal_bins"],
            "macro_regions": clim_data["metadata"]["macro_regions"],
            "sim_params": {
                "roof_area_m2": ROOF_AREA_M2,
                "roof_runoff_coeff": ROOF_RUNOFF_COEFF,
                "first_flush_mm": FIRST_FLUSH_MM,
                "hh_size": HH_SIZE,
                "jjm_lpcd": JJM_LPCD,
                "cpheeo_lpcd": CPHEEO_LPCD,
                "tank_sizes_kl": TANK_SIZES_KL,
                "capex_per_kl_inr": CAPEX_PER_KL,
                "capex_fixed_inr": CAPEX_FIXED,
                "crf": round(CRF, 5),
                "om_annual_inr": OM_ANNUAL_INR,
                "tanker_price_inr_kl": TANKER_PRICE_INR_KL,
                "checkdam_catchment_ha": 10.0,
                "checkdam_basin_m3": CHECKDAM_BASIN_M3,
                "checkdam_perc_mm_day": 12.0,
                "checkdam_storm_thresh_mm": CHECKDAM_STORM_THRESH_MM,
                "checkdam_capex_inr": CHECKDAM_CAPEX_INR,
                "drip_eff_saving_frac": DRIP_EFF_SAVING_FRAC,
            },
        },
        "national_summary": national_summary,
        "fdr_summary": clim_data["fdr_summary"],
        "macro_regions": macro_summary,
        "national_series": clim_data["national_series"],
        "regional_series": clim_data["regional_series"],
        "districts": web_districts,
    }
    web_path = tdir / "web" / "data" / "india_monsoon_water.json"
    tmp_web = web_path.with_suffix(".json.tmp")
    tmp_web.write_text(json.dumps(web_payload, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_web, web_path)

    # Top 15 whiplash & Top 15 RWH payback districts
    top15_whiplash = sorted(
        [d for d in complete_dists if d["whiplash_index"] is not None],
        key=lambda d: float(d["whiplash_index"]),
        reverse=True,
    )[:15]
    top15_whiplash_rows = [
        {
            "censuscode": d["censuscode"],
            "district": d["district"],
            "state": d["state"],
            "macro_region": d["macro_region"],
            "population": d["population"],
            "annual_mm": d["annual_mm"],
            "whiplash_index": d["whiplash_index"],
            "dual_significant_whiplash": d["dual_significant_whiplash"],
            "delta_r95p_pp": d["delta_r95p_pp"],
            "delta_cdd_days": d["delta_cdd_days"],
            "delta_pet_pct": d["delta_pet_pct"],
            "rwh20_reliable_days_yr": d["rwh_20kl_jjm"]["reliable_days_yr"],
            "mar_recharge_ml": d["mar_checkdam"]["annual_recharge_ml"],
        }
        for d in top15_whiplash
    ]

    top15_rwh_payback = sorted(
        [d for d in complete_dists if d["rwh_20kl_jjm"] and d["rwh_20kl_jjm"]["payback_yr_tanker"] is not None],
        key=lambda d: float(d["rwh_20kl_jjm"]["payback_yr_tanker"]),
    )[:15]
    top15_rwh_rows = [
        {
            "censuscode": d["censuscode"],
            "district": d["district"],
            "state": d["state"],
            "macro_region": d["macro_region"],
            "population": d["population"],
            "annual_mm": d["annual_mm"],
            "water_away_pct": d["water_away_pct"],
            "rwh_optimal_tank_kl": d["rwh_optimal_tank_kl"],
            "rwh20_reliable_days_yr": d["rwh_20kl_jjm"]["reliable_days_yr"],
            "rwh20_harvested_kl_yr": d["rwh_20kl_jjm"]["harvested_kl_yr"],
            "rwh20_lcoh_inr_kl": d["rwh_20kl_jjm"]["lcoh_inr_kl"],
            "rwh20_payback_yr_tanker": d["rwh_20kl_jjm"]["payback_yr_tanker"],
        }
        for d in top15_rwh_payback
    ]

    data_gaps = {
        "census_unmatched": [
            {"censuscode": d["censuscode"], "district": d["district"], "state": d["state"], "reason": "No Census 2011 enumeration record"}
            for d in web_districts if not d["census_matched"]
        ],
        "imd_rain_uncovered_islands": [
            {"censuscode": d["censuscode"], "district": d["district"], "state": d["state"], "reason": "Outside IMD 0.25-deg mainland gridded rain domain (>0.75 deg)"}
            for d in web_districts if not d["imd_rain_covered"]
        ],
        "imd_rain_incomplete_zero_fill": [
            {"censuscode": d["censuscode"], "district": d["district"], "state": d["state"], "reason": "Pre-2006 gauge gap encoded as 0.0 mm/yr in IMD 0.25-deg grid"}
            for d in web_districts if d["imd_rain_covered"] and not d["imd_rain_complete"]
        ],
        "imd_temp_uncovered": [
            {"censuscode": d["censuscode"], "district": d["district"], "state": d["state"], "reason": "Outside IMD 1.0-deg 75-year complete temperature domain"}
            for d in web_districts if not d["imd_temp_covered"]
        ],
    }

    paper_metrics = {
        "provenance": {
            "census_csv_sha256": meta_data["metadata"]["census_csv_sha256"],
            "sim_days": int(rain_mat.shape[0]),
            "sim_years": [1996, 2025],
            "rain_years": [1901, 2025],
            "temp_years": [1951, 2025],
            "crf": round(CRF, 5),
        },
        "national_summary": national_summary,
        "fdr_summary": clim_data["fdr_summary"],
        "macro_regions": macro_summary,
        "state_table": state_table,
        "top15_whiplash_districts": top15_whiplash_rows,
        "top15_rwh_payback_districts": top15_rwh_rows,
        "data_gaps": data_gaps,
        "verification": {
            "max_rwh_mass_err_kl": max_rwh_mass_err,
            "max_mar_mass_err_m3": max_mar_mass_err,
            "districts_total": len(web_districts),
            "daily_profiles_count": len(daily_profiles),
        },
    }
    pm_path = tdir / "results" / "paper_metrics.json"
    tmp_pm = pm_path.with_suffix(".json.tmp")
    tmp_pm.write_text(json.dumps(paper_metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp_pm, pm_path)

    return {
        "outputs": [
            "web/data/district_daily_profiles.json",
            "web/data/india_monsoon_water.json",
            "results/paper_metrics.json",
        ],
        "metrics": {
            "districts_total": len(web_districts),
            "districts_simulated": len(daily_profiles),
            "max_rwh_mass_err_kl": max_rwh_mass_err,
            "max_mar_mass_err_m3": max_mar_mass_err,
            "daily_profiles_bytes": prof_path.stat().st_size,
            "india_monsoon_water_bytes": web_path.stat().st_size,
            "paper_metrics_bytes": pm_path.stat().st_size,
        },
    }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
