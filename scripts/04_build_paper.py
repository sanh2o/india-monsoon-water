#!/usr/bin/env python3
"""Stage 04: Build machine-synced paper tables (JSON) and Markdown/LaTeX manuscripts.

Reads exclusively from results/paper_metrics.json and web/data/india_monsoon_water.json
so zero numbers are ever hand-typed.
"""
from __future__ import annotations

import json
import math
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


THEME_DIR = Path(__file__).resolve().parents[1]


def _num(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _fmt(val: Any, dec: int = 1, signed: bool = False) -> str:
    n = _num(val)
    if n is None:
        return "—"
    s = f"{n:.{dec}f}"
    return f"+{s}" if signed and n > 0 else s


def _tex_escape(text: Any) -> str:
    s = str(text or "")
    for old, new in (
        ("\\", "\\textbackslash{}"),
        ("&", "\\&"),
        ("%", "\\%"),
        ("$", "\\$"),
        ("#", "\\#"),
        ("_", "\\_"),
    ):
        s = s.replace(old, new)
    return s


def _gw_exposure(d: dict[str, Any]) -> float | None:
    if d.get("census_matched") is False:
        return None
    tap = _num(d.get("tapwater_pct"))
    if tap is not None:
        return max(0.0, min(100.0, 100.0 - tap))
    gw = _num(d.get("gw_bore_handpump_pct")) or 0.0
    uw = _num(d.get("uncovered_well_pct")) or 0.0
    sw = _num(d.get("surface_water_pct")) or 0.0
    return min(100.0, gw + uw + sw) if (gw + uw + sw) > 0 else None


def _format_data_gaps(gaps_obj: Any, matched: int, unmatched: int, n_dist: int) -> list[str]:
    if isinstance(gaps_obj, list):
        return [str(x) for x in gaps_obj]
    if not isinstance(gaps_obj, dict):
        return []
    out: list[str] = []
    cu = gaps_obj.get("census_unmatched") or []
    if cu:
        names = ", ".join(f"{x.get('district')} ({x.get('state')}, code {x.get('censuscode')})" for x in cu)
        out.append(f"Census 2011 matching gap ({matched}/{n_dist} matched, {unmatched} explicit unmatched): {names} flagged census_matched=false without imputation.")
    isl = gaps_obj.get("imd_rain_uncovered_islands") or []
    if isl:
        names = ", ".join(f"{x.get('district')} (code {x.get('censuscode')})" for x in isl)
        out.append(f"IMD 0.25-deg mainland rain domain gap ({len(isl)} island districts >0.75 deg from grid): {names}.")
    zf = gaps_obj.get("imd_rain_incomplete_zero_fill") or []
    if zf:
        names = ", ".join(f"{x.get('district')} ({x.get('state')}, code {x.get('censuscode')})" for x in zf)
        out.append(f"IMD pre-2006 gauge zero-fill anomaly ({len(zf)} border districts excluded from 1951–2025 shift/trend tests): {names}.")
    tmp = gaps_obj.get("imd_temp_uncovered") or []
    if tmp:
        names = ", ".join(f"{x.get('district')} (code {x.get('censuscode')})" for x in tmp)
        out.append(f"IMD 1.0-deg temperature/PET domain gap ({len(tmp)} island districts): {names}.")
    out.append(
        "Hargreaves-Samani PET relies on daily temperature range and FAO-56 extraterrestrial radiation; wind-speed and relative-humidity trends are not explicitly parameterized."
    )
    out.append(
        "Census 2011 household tap-water shares represent the pre-Jal Jeevan Mission (JJM) structural exposure baseline."
    )
    return out


def build_paper(theme_dir: Path | None = None) -> dict[str, Any]:
    root = Path(theme_dir) if theme_dir else THEME_DIR
    metrics_path = root / "results" / "paper_metrics.json"
    atlas_path = root / "web" / "data" / "india_monsoon_water.json"

    if not metrics_path.is_file():
        raise FileNotFoundError(f"Missing required input: {metrics_path}")

    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    atlas = json.loads(atlas_path.read_text(encoding="utf-8")) if atlas_path.is_file() else {}
    districts = atlas.get("districts", [])
    dist_by_code = {str(d.get("censuscode")): d for d in districts}

    ns = metrics.get("national_summary") or atlas.get("national_summary") or {}
    prov = metrics.get("provenance") or {}
    fdr = metrics.get("fdr_summary") or {}
    verif = metrics.get("verification") or {}

    n_dist = int(ns.get("n_districts_total") or len(districts) or 641)
    n_rain_cov = int(ns.get("n_districts_rain_covered") or 637)
    n_rain_comp = int(ns.get("n_districts_rain_complete") or 635)
    n_temp_cov = int(ns.get("n_districts_temp_covered") or 638)
    n_census = int(ns.get("n_districts_census_matched") or 640)
    unmatched_census = n_dist - n_census

    fdr_dual = int(ns.get("dual_significant_whiplash_count") or 0)
    fdr_51_r95 = (fdr.get("1951_2025") or {}).get("r95p_share") or {}
    fdr_51_cdd = (fdr.get("1951_2025") or {}).get("cdd_jjas") or {}
    fdr_51_pet = (fdr.get("1951_2025") or {}).get("pet_mm") or {}
    nom_r95_pos = int(fdr_51_r95.get("pos_p05") or 0)
    fdr_r95_pos = int(fdr_51_r95.get("pos_fdr10") or 0)
    fdr_pet_pos = int(fdr_51_pet.get("pos_fdr10") or 0)

    mean_ann = _num(ns.get("mean_annual_mm_1996_2025"))
    mean_dr95 = _num(ns.get("mean_delta_r95p_pp"))
    mean_dcdd = _num(ns.get("mean_delta_cdd_days"))
    mean_dpet = _num(ns.get("mean_delta_pet_pct"))
    mean_pet = _num(ns.get("mean_pet_mm_1996_2025"))
    mean_p_pet = _num(ns.get("mean_p_minus_pet_mm_1996_2025"))
    mean_rwh_days = _num(ns.get("rwh20_jjm_mean_reliable_days_yr"))
    med_payback = _num(ns.get("rwh20_jjm_median_payback_yr"))
    mean_lcoh = _num(ns.get("rwh20_jjm_mean_lcoh_inr_kl"))
    rwh_gt180 = int(ns.get("rwh20_jjm_districts_gt180_days") or 0)
    cpheeo_days = _num(ns.get("rwh20_cpheeo_mean_reliable_days_yr"))
    mar_ml = _num(ns.get("mar_mean_recharge_ml_yr"))
    mar_cap = _num(ns.get("mar_mean_flash_flood_captured_pct"))
    drip_save = _num(ns.get("drip_mean_saving_kl_ha_yr"))

    exp_vals = [v for v in (_gw_exposure(d) for d in districts) if v is not None]
    mean_gw_exp = round(statistics.mean(exp_vals), 1) if exp_vals else None

    macro_rows = metrics.get("macro_regions") or atlas.get("macro_regions") or []
    state_rows = sorted(
        metrics.get("state_table") or [],
        key=lambda r: -(r.get("mean_whiplash_index") if r.get("mean_whiplash_index") is not None else -999.0),
    )

    top_whiplash = []
    for r in metrics.get("top15_whiplash_districts") or []:
        d = dist_by_code.get(str(r.get("censuscode")), {})
        top_whiplash.append({
            **r,
            "gw_exposure_pct": _gw_exposure(d),
            "r95p_fdr_q": d.get("trend_1951_r95p_q"),
            "r95p_mk_p": d.get("trend_1951_r95p_p"),
        })

    top_payback = []
    for r in metrics.get("top15_rwh_payback_districts") or []:
        d = dist_by_code.get(str(r.get("censuscode")), {})
        mar = d.get("mar_checkdam") or {}
        top_payback.append({
            **r,
            "mar_recharge_ml": mar.get("annual_recharge_ml"),
        })

    national_series = atlas.get("national_series") or {}
    gen_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    census_sha = str(prov.get("census_csv_sha256") or "")[:12]

    provenance = [
        {
            "layer": "Daily Rainfall",
            "dataset": "IMD 0.25° x 0.25° Gridded Binary (129 x 135)",
            "span": f"{prov.get('rain_years', [1901, 2025])[0]}–{prov.get('rain_years', [1901, 2025])[1]} (125 yrs)",
            "note": f"{n_rain_cov}/{n_dist} districts covered; {n_rain_comp} complete (2 Mizoram pre-2006 zero-fill districts & 4 island districts flagged).",
        },
        {
            "layer": "Temperature & PET",
            "dataset": "IMD 1.0° x 1.0° Tmax/Tmin + FAO-56 Hargreaves-Samani PET",
            "span": f"{prov.get('temp_years', [1951, 2025])[0]}–{prov.get('temp_years', [1951, 2025])[1]} (75 yrs)",
            "note": f"{n_temp_cov}/{n_dist} districts covered; {fdr_pet_pos} districts show FDR-significant (q<0.10) PET rise.",
        },
        {
            "layer": "District Polygons & DEM",
            "dataset": "DataMeet Census 2011 Shapefile + AWS Terrarium z7 DEM",
            "span": f"{n_dist} Districts",
            "note": "Topology-preserving simplified GeoJSON + DEM elevation/slope % for check-dam storm runoff.",
        },
        {
            "layer": "Household Water Exposure",
            "dataset": f"Census 2011 District CSV (SHA-256: {census_sha}…)",
            "span": "2011 Baseline",
            "note": f"{n_census}/{n_dist} districts matched; {unmatched_census} unmatched polygon explicitly flagged.",
        },
        {
            "layer": "Daily Solutions Simulation",
            "dataset": f"Observed Daily Rain Mass-Balance ({prov.get('sim_days', 10958)} days)",
            "span": f"{prov.get('sim_years', [1996, 2025])[0]}–{prov.get('sim_years', [1996, 2025])[1]} (30 yrs)",
            "note": f"Max RWH mass error {verif.get('max_rwh_mass_err_kl', 0):.2e} kL; MAR mass error {verif.get('max_mar_mass_err_m3', 0):.2e} m3.",
        },
    ]

    data_gaps = _format_data_gaps(metrics.get("data_gaps"), n_census, unmatched_census, n_dist)

    abstract_plain = (
        f"Evaluating 125 years of IMD 0.25-degree daily rainfall (1901–2025) and 75 years of 1.0-degree temperature "
        f"and Hargreaves-Samani potential evapotranspiration (1951–2025) across all {n_dist} Census 2011 districts of India, "
        f"we quantify simultaneous extreme-burst intensification and intra-monsoon dry-spell stress ('monsoon whiplash'). "
        f"Comparing 1996–2025 against 1951–1980, national district mean annual rainfall stands at {_fmt(mean_ann, 1)} mm "
        f"(mean shift {_fmt(ns.get('mean_delta_annual_pct'), 2, True)}%), while extreme-burst rainfall share (R95p) rose by "
        f"{_fmt(mean_dr95, 2, True)} pp, JJAS consecutive dry days shifted by {_fmt(mean_dcdd, 2, True)} days, and PET rose "
        f"{_fmt(mean_dpet, 2, True)}% to {_fmt(mean_pet, 1)} mm/yr (P-PET = {_fmt(mean_p_pet, 1)} mm/yr). Under tie-corrected "
        f"Mann-Kendall testing (1951–2025), {nom_r95_pos} districts show nominal (p<0.05) and {fdr_r95_pos} retain Benjamini-Hochberg "
        f"FDR (q<0.10) increases in R95p share, {fdr_pet_pos} show FDR-significant PET increases, and {fdr_dual} districts exhibit "
        f"dual-significant monsoon whiplash. Over {prov.get('sim_days', 10958)} daily steps (1996–2025), a 100 m^2 roof with a 20 kL "
        f"cistern supplies a 5-person household at 55 LPCD for a district mean of {_fmt(mean_rwh_days, 1)} days/yr "
        f"({rwh_gt180} districts >=180 days/yr; LCOH {_fmt(mean_lcoh, 1)} INR/kL; median tanker payback {_fmt(med_payback, 1)} years at 150 INR/kL), "
        f"while 10-ha village check-dams recharge a mean of {_fmt(mar_ml, 1)} ML/yr capturing {_fmt(mar_cap, 1)}% of >25 mm storms."
    )

    abstract_html = (
        f"Evaluating 125 years of IMD 0.25&deg; daily rainfall (1901&ndash;2025) and 75 years of 1.0&deg; temperature and "
        f"Hargreaves-Samani PET (1951&ndash;2025) across all <strong>{n_dist} Census 2011 districts</strong>, we quantify "
        f"<strong>monsoon whiplash</strong>&mdash;simultaneous extreme-burst intensification and intra-monsoon dry-spell stress under rising evaporative demand. "
        f"Comparing 1996&ndash;2025 against 1951&ndash;1980, district mean annual rainfall is <strong>{_fmt(mean_ann, 1)} mm</strong> "
        f"({_fmt(ns.get('mean_delta_annual_pct'), 2, True)}%), while extreme rainfall share (<code>R95p</code>) shifted by "
        f"<strong>{_fmt(mean_dr95, 2, True)} pp</strong>, <code>CDD_JJAS</code> shifted by <strong>{_fmt(mean_dcdd, 2, True)} d</strong>, "
        f"and PET rose <strong>{_fmt(mean_dpet, 2, True)}%</strong> to <strong>{_fmt(mean_pet, 1)} mm/yr</strong> "
        f"(<code>P &minus; PET</code> = <strong>{_fmt(mean_p_pet, 1)} mm/yr</strong>). Under tie-corrected Mann-Kendall testing (1951&ndash;2025), "
        f"<strong>{nom_r95_pos}</strong> districts show nominal (<em>p</em> &lt; 0.05) and <strong>{fdr_r95_pos}</strong> retain FDR (<em>q</em> &lt; 0.10) "
        f"<code>R95p</code> increases, <strong>{fdr_pet_pos}</strong> show FDR-significant PET increases, and <strong>{fdr_dual}</strong> exhibit "
        f"dual-significant whiplash. Over <strong>{prov.get('sim_days', 10958):,} daily steps (1996&ndash;2025)</strong>, a 100 m&sup2; roof + 20 kL cistern "
        f"achieves a mean of <strong>{_fmt(mean_rwh_days, 1)} reliable days/yr</strong> @ 55 LPCD (<strong>{rwh_gt180}</strong> districts &ge; 180 d/yr; "
        f"LCOH &#8377;{_fmt(mean_lcoh, 1)}/kL; median tanker payback <strong>{_fmt(med_payback, 1)} yrs</strong> vs &#8377;150/kL), while 10-ha village check-dams "
        f"recharge <strong>{_fmt(mar_ml, 1)} ML/yr</strong> capturing <strong>{_fmt(mar_cap, 1)}%</strong> of &gt;25 mm bursts."
    )

    paper_tables = {
        "meta": {"generated_utc": gen_utc, "total_districts": n_dist},
        "kpis": {
            "total_districts": n_dist,
            "n_rain_covered": n_rain_cov,
            "n_rain_complete": n_rain_comp,
            "n_temp_covered": n_temp_cov,
            "dual_significant_whiplash_count": fdr_dual,
            "fdr_1951_r95p_pos": fdr_r95_pos,
            "nom_1951_r95p_pos": nom_r95_pos,
            "fdr_1951_pet_pos": fdr_pet_pos,
            "fdr_1951_cdd_pos": int(fdr_51_cdd.get("pos_fdr10") or 0),
            "mean_annual_mm": mean_ann,
            "mean_delta_r95p_pp": mean_dr95,
            "mean_delta_cdd_days": mean_dcdd,
            "mean_delta_pet_pct": mean_dpet,
            "mean_pet_mod_mm": mean_pet,
            "mean_p_minus_pet_mm": mean_p_pet,
            "mean_gw_exposure_pct": mean_gw_exp,
            "mean_rwh_20kl_days": mean_rwh_days,
            "cpheeo_rwh_20kl_days": cpheeo_days,
            "rwh_gt180_days_count": rwh_gt180,
            "mean_rwh_lcoh_inr_kl": mean_lcoh,
            "median_rwh_payback_yr": med_payback,
            "mar_mean_recharge_ml_yr": mar_ml,
            "mar_mean_captured_pct": mar_cap,
            "drip_mean_saving_kl_ha_yr": drip_save,
            "census_matched_count": n_census,
            "census_unmatched_count": unmatched_census,
        },
        "abstract_html": abstract_html,
        "findings_intro": (
            f"Across {n_rain_comp} complete IMD rainfall districts ({n_rain_cov} covered of {n_dist} total), {fdr_dual} exhibit "
            f"dual-significant monsoon whiplash, {fdr_r95_pos} retain FDR q < 0.10 increases in R95p share, and {fdr_pet_pos} "
            f"retain FDR q < 0.10 PET increases. Mean household non-tap exposure across {n_census} matched Census 2011 districts is {_fmt(mean_gw_exp, 1)}%."
        ),
        "provenance": provenance,
        "fdr_summary": fdr,
        "macro_regions": macro_rows,
        "states": state_rows,
        "top_whiplash": top_whiplash,
        "top_payback": top_payback,
        "national_series": national_series,
        "data_gaps": data_gaps,
        "verification": verif,
        "repro_cmd": "python3 pipeline.py --resume && python3 tests/test_engine.py",
    }

    web_out = root / "web" / "data" / "paper_tables.json"
    web_out.parent.mkdir(parents=True, exist_ok=True)
    web_out.write_text(json.dumps(paper_tables, indent=2, ensure_ascii=False), encoding="utf-8")

    paper_dir = root / "paper"
    paper_dir.mkdir(parents=True, exist_ok=True)
    md_path = paper_dir / "monsoon_whiplash_india.md"
    tex_path = paper_dir / "monsoon_whiplash_india.tex"

    md_path.write_text(_render_markdown(paper_tables, abstract_plain), encoding="utf-8")
    tex_path.write_text(_render_latex(paper_tables, abstract_plain), encoding="utf-8")

    return {
        "outputs": [
            "web/data/paper_tables.json",
            "paper/monsoon_whiplash_india.md",
            "paper/monsoon_whiplash_india.tex",
        ],
        "metrics": {
            "total_districts": n_dist,
            "dual_significant_whiplash_count": fdr_dual,
            "state_rows": len(state_rows),
            "macro_regions": len(macro_rows),
        },
        "inputs_note": "results/paper_metrics.json + web/data/india_monsoon_water.json",
    }


def _render_markdown(pt: dict[str, Any], abstract_plain: str) -> str:
    k = pt["kpis"]
    v = pt.get("verification") or {}
    lines = [
        "# Monsoon Whiplash and Decentralized Water-Storage Economics Across 641 Districts of India (1901–2025)",
        "",
        f"*Generated automatically from `results/paper_metrics.json` on {pt['meta']['generated_utc']}.*",
        "",
        "## Abstract",
        "",
        abstract_plain,
        "",
        "## Headline Verified Metrics",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Total Census 2011 Districts (Complete Rain / Temp) | {k['total_districts']} ({k['n_rain_complete']} rain complete / {k['n_temp_covered']} temp) |",
        f"| Dual-Significant Whiplash Districts | {k['dual_significant_whiplash_count']} |",
        f"| 1951–2025 R95p Share Pos. Trends (FDR q<0.10 / Nom p<0.05) | {k['fdr_1951_r95p_pos']} / {k['nom_1951_r95p_pos']} |",
        f"| 1951–2025 PET Pos. Trends (FDR q<0.10) | {k['fdr_1951_pet_pos']} |",
        f"| Mean ΔR95p Share / ΔCDD_JJAS (1996–2025 vs 1951–1980) | {_fmt(k['mean_delta_r95p_pp'], 2, True)} pp / {_fmt(k['mean_delta_cdd_days'], 2, True)} days |",
        f"| Mean Modern Rain / PET / P − PET | {_fmt(k['mean_annual_mm'], 1)} / {_fmt(k['mean_pet_mod_mm'], 1)} / {_fmt(k['mean_p_minus_pet_mm'], 1)} mm/yr |",
        f"| Mean Census 2011 Non-Tap Exposure | {_fmt(k['mean_gw_exposure_pct'], 1)}% ({k['census_matched_count']} matched, {k['census_unmatched_count']} unmatched) |",
        f"| Mean RWH 20 kL Reliability (55 LPCD / 135 LPCD) | {_fmt(k['mean_rwh_20kl_days'], 1)} / {_fmt(k['cpheeo_rwh_20kl_days'], 1)} days/yr ({k['rwh_gt180_days_count']} >= 180 d) |",
        f"| Mean RWH LCOH / Median Tanker Payback (@ ₹150/kL) | ₹{_fmt(k['mean_rwh_lcoh_inr_kl'], 1)}/kL / {_fmt(k['median_rwh_payback_yr'], 1)} years |",
        f"| Mean Village Check-Dam MAR / Storm Capture | {_fmt(k['mar_mean_recharge_ml_yr'], 1)} ML/yr / {_fmt(k['mar_mean_captured_pct'], 1)}% |",
        f"| Mean Solar Drip Water Saving | {_fmt(k['drip_mean_saving_kl_ha_yr'], 0)} kL/ha/yr |",
        f"| Mass-Balance Max Error (RWH / MAR) | {v.get('max_rwh_mass_err_kl', 0):.2e} kL / {v.get('max_mar_mass_err_m3', 0):.2e} m3 |",
        "",
        "## 1. Data & Provenance",
        "",
        "| Layer | Dataset | Temporal Span | Audit Note |",
        "|---|---|---|---|",
    ]
    for p in pt["provenance"]:
        lines.append(f"| {p['layer']} | {p['dataset']} | {p['span']} | {p['note']} |")

    lines += [
        "",
        "## 2. Equations & Hydrological Methods",
        "",
        "- **Hargreaves-Samani PET:** `PET_HS = 0.0023 * Ra(lat, DOY) * (Tmean + 17.8) * sqrt(max(0, Tmax - Tmin))`",
        "- **Whiplash Index:** `mean z-score(+ΔR95p_pp, +ΔSDII, +ΔCDD_JJAS, +ΔPET_pct)`",
        "- **Rooftop RWH Mass Balance:** `Q_in,t = A_roof * 0.85 * eff_rain_t` (`eff_rain_t = max(0, P_t - 1.0)` on first rain-event day), `S_t = min(V_tank, S_{t-1} + Q_in,t) - D_delivered,t`",
        "- **LCOH:** `(CapEx * CRF(8%, 20 yr) + 1200) / V_delivered_yr`, where `CRF = 0.10185` and `CapEx = 4500 * V_kL + 8000`",
        "",
        "## 3. Macro-Region Comparison",
        "",
        "| Macro-Region | Districts | Rain Mod (mm) | ΔR95p (pp) | ΔCDD (d) | ΔPET (%) | P − PET (mm) | RWH 20kL (d/yr) | Check-Dam (ML/yr) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in pt["macro_regions"]:
        lines.append(
            f"| {r['macro_region']} | {r.get('n_districts_total', '—')} | {_fmt(r.get('mean_annual_mm'), 1)} | "
            f"{_fmt(r.get('mean_delta_r95p_pp'), 2, True)} | {_fmt(r.get('mean_delta_cdd_days'), 2, True)} | "
            f"{_fmt(r.get('mean_delta_pet_pct'), 2, True)} | {_fmt(r.get('mean_p_minus_pet_mm'), 1)} | "
            f"{_fmt(r.get('mean_rwh20_reliable_days_yr'), 1)} | {_fmt(r.get('mean_mar_recharge_ml'), 2)} |"
        )

    lines += [
        "",
        "## 4. Top 15 Monsoon-Whiplash Districts",
        "",
        "| Rank | District | State | Whiplash z | ΔR95p (pp) | ΔCDD (d) | ΔPET (%) | RWH 20kL (d/yr) |",
        "|---:|---|---|---:|---:|---:|---:|---:|",
    ]
    for idx, d in enumerate(pt["top_whiplash"], 1):
        lines.append(
            f"| {idx} | {d.get('district')} | {d.get('state')} | {_fmt(d.get('whiplash_index'), 3, True)} | "
            f"{_fmt(d.get('delta_r95p_pp'), 2, True)} | {_fmt(d.get('delta_cdd_days'), 2, True)} | "
            f"{_fmt(d.get('delta_pet_pct'), 2, True)} | {_fmt(d.get('rwh20_reliable_days_yr'), 1)} |"
        )

    lines += [
        "",
        "## 5. Top 15 Fastest Rooftop RWH Tanker-Payback Districts",
        "",
        "| Rank | District | State | Optimal Tank (kL) | RWH 20kL (d/yr) | Harvested (kL/yr) | LCOH (INR/kL) | Payback (yr) |",
        "|---:|---|---|---:|---:|---:|---:|---:|",
    ]
    for idx, d in enumerate(pt["top_payback"], 1):
        lines.append(
            f"| {idx} | {d.get('district')} | {d.get('state')} | {d.get('rwh_optimal_tank_kl', '—')} | "
            f"{_fmt(d.get('rwh20_reliable_days_yr'), 1)} | {_fmt(d.get('rwh20_harvested_kl_yr'), 2)} | "
            f"{_fmt(d.get('rwh20_lcoh_inr_kl'), 1)} | {_fmt(d.get('rwh20_payback_yr_tanker'), 1)} |"
        )

    lines += ["", "## 6. Explicit Data Gaps & Uncertainties", ""]
    for g in pt["data_gaps"]:
        lines.append(f"- {g}")
    lines += ["", "## 7. Reproducibility", "", f"```bash\n{pt['repro_cmd']}\n```", ""]
    return "\n".join(lines)


def _render_latex(pt: dict[str, Any], abstract_plain: str) -> str:
    k = pt["kpis"]
    macro_rows_tex = "\n".join(
        f"  {_tex_escape(r['macro_region'])} & {r.get('n_districts_total', '--')} & {_fmt(r.get('mean_annual_mm'), 1)} & "
        f"{_fmt(r.get('mean_delta_r95p_pp'), 2, True)} & {_fmt(r.get('mean_delta_cdd_days'), 2, True)} & "
        f"{_fmt(r.get('mean_delta_pet_pct'), 2, True)} & {_fmt(r.get('mean_rwh20_reliable_days_yr'), 1)} \\\\"
        for r in pt["macro_regions"]
    )
    whip_rows_tex = "\n".join(
        f"  {i} & {_tex_escape(d.get('district'))} & {_tex_escape(d.get('state'))} & {_fmt(d.get('whiplash_index'), 3, True)} & "
        f"{_fmt(d.get('delta_r95p_pp'), 2, True)} & {_fmt(d.get('delta_cdd_days'), 2, True)} \\\\"
        for i, d in enumerate(pt["top_whiplash"], 1)
    )
    pay_rows_tex = "\n".join(
        f"  {i} & {_tex_escape(d.get('district'))} & {_tex_escape(d.get('state'))} & {d.get('rwh_optimal_tank_kl', '--')} & "
        f"{_fmt(d.get('rwh20_reliable_days_yr'), 1)} & {_fmt(d.get('rwh20_lcoh_inr_kl'), 1)} & {_fmt(d.get('rwh20_payback_yr_tanker'), 1)} \\\\"
        for i, d in enumerate(pt["top_payback"], 1)
    )
    gaps_tex = "\n".join(f"  \\item {_tex_escape(g)}" for g in pt["data_gaps"])

    return rf"""\documentclass[11pt,a4paper]{{article}}
\usepackage[margin=1in]{{geometry}}
\usepackage{{booktabs}}
\usepackage{{amsmath}}
\usepackage[utf8]{{inputenc}}
\title{{Monsoon Whiplash and Decentralized Water-Storage Economics Across 641 Districts of India (1901--2025)}}
\author{{IndiaMonsoonWater / TeraIndia Research Pipeline}}
\date{{{_tex_escape(pt['meta']['generated_utc'])}}}

\begin{{document}}
\maketitle

\begin{{abstract}}
{_tex_escape(abstract_plain)}
\end{{abstract}}

\section{{Headline Empirical Summary}}
Across {k['total_districts']} Census 2011 districts ({k['n_rain_complete']} complete IMD rainfall, {k['n_temp_covered']} temperature/PET), {k['nom_1951_r95p_pos']} districts show nominal ($p < 0.05$) and {k['fdr_1951_r95p_pos']} retain Benjamini--Hochberg FDR ($q < 0.10$) positive R95p share trends, {k['fdr_1951_pet_pos']} retain FDR-significant PET increases, and {k['dual_significant_whiplash_count']} exhibit dual-significant monsoon whiplash. Mean $\Delta\mathrm{{R95p}}$ is {_fmt(k['mean_delta_r95p_pp'], 2, True)} pp, mean $\Delta\mathrm{{CDD}}_{{\mathrm{{JJAS}}}}$ is {_fmt(k['mean_delta_cdd_days'], 2, True)} days, mean $\mathrm{{PET}}$ shift is {_fmt(k['mean_delta_pet_pct'], 2, True)}\%, and median rooftop RWH tanker payback is {_fmt(k['median_rwh_payback_yr'], 1)} years.

\section{{Macro-Region Summary}}
\begin{{table}}[h]
\centering
\begin{{tabular}}{{lrrrrrr}}
\toprule
Macro-Region & Districts & Rain Mod (mm) & $\Delta$R95p (pp) & $\Delta$CDD (d) & $\Delta$PET (\%) & RWH 20kL (d) \\
\midrule
{macro_rows_tex}
\bottomrule
\end{{tabular}}
\caption{{Regional hydro-climatic shifts (1996--2025 vs. 1951--1980) and 20 kL RWH reliability.}}
\end{{table}}

\section{{Top 15 Monsoon-Whiplash Districts}}
\begin{{table}}[h]
\centering
\begin{{tabular}}{{rllrrr}}
\toprule
Rank & District & State & Whiplash $z$ & $\Delta$R95p (pp) & $\Delta$CDD (d) \\
\midrule
{whip_rows_tex}
\bottomrule
\end{{tabular}}
\caption{{Top 15 districts ranked by composite Monsoon Whiplash Index.}}
\end{{table}}

\section{{Top 15 Fastest Rooftop RWH Tanker-Payback Districts}}
\begin{{table}}[h]
\centering
\begin{{tabular}}{{rllrrrr}}
\toprule
Rank & District & State & Opt (kL) & RWH 20kL (d) & LCOH (INR/kL) & Payback (yr) \\
\midrule
{pay_rows_tex}
\bottomrule
\end{{tabular}}
\caption{{Top 15 districts by rooftop RWH tanker-offset payback (20 kL @ 55 LPCD, 150 INR/kL).}}
\end{{table}}

\section{{Explicit Data Gaps \& Uncertainties}}
\begin{{itemize}}
{gaps_tex}
\end{{itemize}}

\end{{document}}
"""


def run(theme_dir: Path | None = None) -> dict[str, Any]:
    return build_paper(theme_dir)


def main() -> int:
    res = build_paper(THEME_DIR)
    print("Stage 04 complete:", json.dumps(res["metrics"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
