"""check_study.py - confirm study.py gives the same five estimates as the full pipeline.

Runs study.py and compares each estimate and 95% CI with the committed results/ files
(relative tolerance 1e-9). Exit status 1 if any differs, so study.py cannot drift.

Usage: python src/reproduce/check_study.py
"""
import contextlib
import io
import math
import runpy
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results"


def row(file, model, columns):
    """Estimate, CI low and CI high for one model row of a committed results table."""
    table = pd.read_csv(RESULTS / file, encoding="utf-8-sig").set_index("model")
    return list(table.loc[model, columns])


BED = ["minutes_per_5pp_occupancy", "ci95_low_minutes", "ci95_high_minutes"]
EXPECTED = [  # same order as the results dict in study.py
    row("verified_results/volume_checks_verified.csv", "Primary volume model",
        ["minutes_per_10pct_more_volume", "ci95_low_t", "ci95_high_t"]),
    row("nhs_bed_occupancy_analysis/component_results.csv", "Admitted minus non-admitted gap", BED),
    row("nhs_bed_occupancy_analysis/component_results.csv", "Admitted median", BED),
    row("nhs_bed_occupancy_analysis/component_results.csv", "Non-admitted median", BED),
    row("nhs_bed_occupancy_analysis/model_results.csv", "Coverage 80-120% every month", BED),
]

with contextlib.redirect_stdout(io.StringIO()):          # study.py prints its own table; not needed here
    study = runpy.run_path(str(ROOT / "study.py"))["results"]

failed = 0
for (name, got), expected in zip(study.items(), EXPECTED):
    ok = all(math.isclose(g, e, rel_tol=1e-9, abs_tol=1e-9) for g, e in zip(got[:3], expected))
    failed += not ok
    print(f"{'match' if ok else 'DIFFERS':7s} {name}")
print(f"study.py: {len(EXPECTED) - failed} of {len(EXPECTED)} estimates match results/")
sys.exit(1 if failed else 0)
