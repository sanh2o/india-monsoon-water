"""Scientific verification, mass-conservation, statistical, and hygiene tests
for IndiaMonsoonWater (Stages 01-03).
"""
from __future__ import annotations

import importlib.util
import json
import math
import sys
import unittest
from pathlib import Path

import numpy as np

THEME_DIR = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = THEME_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


def _load_mod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mod02 = _load_mod("stage02", SCRIPTS_DIR / "02_district_climate.py")
mod03 = _load_mod("stage03", SCRIPTS_DIR / "03_solutions_sim.py")


class TestScientificEngine(unittest.TestCase):
    def test_rwh_mass_conservation_extreme(self) -> None:
        rng = np.random.default_rng(42)
        rain = np.where(rng.random(10958) < 0.25, rng.exponential(28.0, 10958), 0.0)
        for tank_kl in (5.0, 20.0, 50.0):
            res = mod03.simulate_rwh_daily(rain, tank_kl=tank_kl, demand_kl_day=0.275)
            self.assertLess(res["mass_err_kl"], 1e-6)
            self.assertGreater(res["reliable_days_yr"], 0.0)
            self.assertLessEqual(res["reliable_days_yr"], 366.0)

    def test_checkdam_mass_conservation_extreme(self) -> None:
        rng = np.random.default_rng(7)
        rain = np.where(rng.random(3650) < 0.15, rng.exponential(45.0, 3650), 0.0)
        pet = np.full(3650, 5.2, dtype=np.float64)
        for slope in (0.5, 5.0, 12.0):
            res = mod03.simulate_checkdam_daily(rain, pet, slope_pct=slope)
            self.assertLess(res["mass_err_m3"], 1e-6)
            self.assertGreaterEqual(res["flash_flood_captured_pct"], 0.0)
            self.assertLessEqual(res["flash_flood_captured_pct"], 100.0)

    def test_mann_kendall_and_theil_sen_synthetic(self) -> None:
        yrs = np.arange(1951, 2026, dtype=np.float64)
        inc = 2.0 * (yrs - 1951.0) + 10.0
        mk_inc = mod02.mann_kendall_theil_sen(yrs, inc)
        self.assertAlmostEqual(mk_inc["slope_decade"], 20.0, places=3)
        self.assertGreater(mk_inc["z"], 8.0)
        self.assertLess(mk_inc["p"], 1e-6)

        dec = -1.5 * (yrs - 1951.0) + 500.0
        mk_dec = mod02.mann_kendall_theil_sen(yrs, dec)
        self.assertAlmostEqual(mk_dec["slope_decade"], -15.0, places=3)
        self.assertLess(mk_dec["z"], -8.0)
        self.assertLess(mk_dec["p"], 1e-6)

        const = np.full_like(yrs, 42.0)
        mk_const = mod02.mann_kendall_theil_sen(yrs, const)
        self.assertEqual(mk_const["z"], 0.0)
        self.assertEqual(mk_const["p"], 1.0)

    def test_bh_fdr_monotonicity(self) -> None:
        pvals = [0.001, 0.04, 0.02, None, 0.5, 0.005]
        qvals = mod02.benjamini_hochberg(pvals)
        self.assertIsNone(qvals[3])
        valid_pairs = sorted((p, q) for p, q in zip(pvals, qvals) if p is not None and q is not None)
        for idx, (p, q) in enumerate(valid_pairs):
            self.assertGreaterEqual(q, p - 1e-9)
            self.assertLessEqual(q, 1.0)
            if idx > 0:
                self.assertGreaterEqual(q, valid_pairs[idx - 1][1] - 1e-9)

    def test_hargreaves_pet_physical_bounds(self) -> None:
        lats = np.array([8.5, 18.5, 28.6, 34.1], dtype=np.float64)
        doy = np.array([15, 135, 200, 300], dtype=np.int32)
        tmax = np.full((4, 4), 35.0)
        tmin = np.full((4, 4), 22.0)
        pet = mod02.hargreaves_samani_pet(tmax, tmin, lats, doy)
        self.assertTrue(np.all(np.isfinite(pet)))
        self.assertTrue(np.all((pet > 1.0) & (pet < 12.0)))
        pet_zero = mod02.hargreaves_samani_pet(tmax, tmax, lats, doy)
        self.assertTrue(np.allclose(pet_zero, 0.0))


class TestGeneratedArtifacts(unittest.TestCase):
    def _reject_nan(self, token: str):
        raise ValueError(f"Invalid JSON numeric constant found: {token}")

    def _load_strict_json(self, rel_path: str):
        p = THEME_DIR / rel_path
        self.assertTrue(p.is_file(), f"Missing artifact: {rel_path}")
        txt = p.read_text(encoding="utf-8")
        self.assertNotIn("/home/" + "dev/", txt, f"Forbidden home path in {rel_path}")
        return json.loads(txt, parse_constant=self._reject_nan), p.stat().st_size

    def test_outputs_completeness_sizes_and_hygiene(self) -> None:
        geo, geo_sz = self._load_strict_json("web/data/india_districts_geo.json")
        self.assertEqual(len(geo["features"]), 641)
        self.assertLess(geo_sz, 1_500_000)

        meta, _ = self._load_strict_json("results/districts_meta.json")
        self.assertEqual(len(meta["districts"]), 641)
        self.assertEqual(meta["metadata"]["census_matched_count"], 640)

        clim, _ = self._load_strict_json("results/district_climate_metrics.json")
        self.assertEqual(len(clim["districts"]), 641)
        for d in clim["districts"]:
            if d["imd_temp_covered"] and d["recent_1996_2025"]["pet_mm"] is not None:
                pet = d["recent_1996_2025"]["pet_mm"]
                self.assertTrue(400.0 <= pet <= 2600.0, f"PET out of range for {d['district']}: {pet}")

        web_main, web_sz = self._load_strict_json("web/data/india_monsoon_water.json")
        self.assertEqual(len(web_main["districts"]), 641)
        self.assertLess(web_sz, 1_500_000)
        self.assertEqual(len(web_main["macro_regions"]), 6)

        profs, prof_sz = self._load_strict_json("web/data/district_daily_profiles.json")
        self.assertGreaterEqual(len(profs), 630)
        self.assertLess(prof_sz, 2_500_000)
        for code, entry in profs.items():
            for regime in ("driest", "median", "wettest"):
                arr = entry[regime]["rain_tmm"]
                self.assertEqual(len(arr), 365, f"{code} {regime} length != 365")
                self.assertTrue(all(isinstance(v, int) and 0 <= v <= 65000 for v in arr))

        pm, _ = self._load_strict_json("results/paper_metrics.json")
        self.assertLess(pm["verification"]["max_rwh_mass_err_kl"], 1e-6)
        self.assertLess(pm["verification"]["max_mar_mass_err_m3"], 1e-6)
        self.assertEqual(len(pm["top15_whiplash_districts"]), 15)
        self.assertEqual(len(pm["top15_rwh_payback_districts"]), 15)
        self.assertEqual(len(pm["state_table"]), 35)

    def test_no_hardcoded_home_paths_in_scripts(self) -> None:
        owned = [
            THEME_DIR / "pipeline.py",
            SCRIPTS_DIR / "01_fetch_sources.py",
            SCRIPTS_DIR / "02_district_climate.py",
            SCRIPTS_DIR / "03_solutions_sim.py",
            THEME_DIR / "tests" / "test_engine.py",
        ]
        for fp in owned:
            txt = fp.read_text(encoding="utf-8")
            self.assertNotIn("/home/" + "dev/", txt, f"Found forbidden home path in {fp.name}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
