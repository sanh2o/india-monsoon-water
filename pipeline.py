"""Checkpoint-resumable scientific pipeline for IndiaMonsoonWater."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

THEME_DIR = Path(__file__).resolve().parent
MAIN_DIR = THEME_DIR.parents[1]
if str(MAIN_DIR) not in sys.path:
    sys.path.insert(0, str(MAIN_DIR))

from lib.checkpoint import Stage, run_pipeline  # noqa: E402


def _load_stage_module(filename: str) -> Any:
    path = THEME_DIR / "scripts" / filename
    spec = importlib.util.spec_from_file_location(path.stem, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load stage module: {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run_stage_file(filename: str, theme_dir: Path) -> Any:
    mod = _load_stage_module(filename)
    if hasattr(mod, "run"):
        return mod.run(theme_dir)
    if hasattr(mod, "main"):
        return mod.main()
    raise AttributeError(f"{filename} must define run(theme_dir) or main()")


def build_stages() -> list[Stage]:
    stages = [
        Stage(
            stage_id="01_fetch_sources",
            fn=lambda tdir: _run_stage_file("01_fetch_sources.py", tdir),
            description="Fetch Census 2011 CSV, load 641 DataMeet polygons, sample Terrarium DEM",
            inputs_note="DataMeet 2011_Dist.shp, Terrarium z7 DEM, Census 2011 CSV",
            outputs=[
                "raw_data/census_2011_districts.csv",
                "web/data/india_districts_geo.json",
                "results/districts_meta.json",
            ],
        ),
        Stage(
            stage_id="02_district_climate",
            fn=lambda tdir: _run_stage_file("02_district_climate.py", tdir),
            description="Aggregate IMD 1901-2025 rain & 1951-2025 temp/PET, MK+Theil-Sen+FDR",
            inputs_note="IMD 0.25-deg rain (1901-2025), IMD 1-deg tmax/tmin (1951-2025)",
            outputs=[
                "results/district_climate_metrics.json",
                "results/district_daily_rain_1996_2025.npz",
            ],
        ),
        Stage(
            stage_id="03_solutions_sim",
            fn=lambda tdir: _run_stage_file("03_solutions_sim.py", tdir),
            description="Simulate 1996-2025 daily RWH, Check-Dam MAR, and Solar Drip across 641 districts",
            inputs_note="results/district_daily_rain_1996_2025.npz, districts_meta, climate_metrics",
            outputs=[
                "web/data/district_daily_profiles.json",
                "web/data/india_monsoon_water.json",
                "results/paper_metrics.json",
            ],
        ),
    ]
    if (THEME_DIR / "scripts" / "04_build_paper.py").is_file():
        stages.append(
            Stage(
                stage_id="04_build_paper",
                fn=lambda tdir: _run_stage_file("04_build_paper.py", tdir),
                description="Generate paper_tables.json and synchronized MD/LaTeX research paper",
                inputs_note="results/paper_metrics.json",
            )
        )
    return stages


def main(argv: list[str] | None = None) -> int:
    return run_pipeline(THEME_DIR, build_stages(), argv=argv)


if __name__ == "__main__":
    raise SystemExit(main())
