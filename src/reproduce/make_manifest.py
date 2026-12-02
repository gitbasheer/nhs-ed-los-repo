"""make_manifest.py - results manifest linking every reported number and figure to data and code.

Guideline p. 3: "keep a manifest linking input data, transformations, tables, figures,
and report results". Built from a run_all.sh run folder:
  claims_check.csv           (each deck/report number, its rerun value, PASS/FAIL)
  deck_figures/figure_manifest.json (each deck figure, its SHA-256 and source rows)
Writes <run>/results_manifest.csv; run_all.sh compares it with results/results_manifest.csv.

Usage: python src/reproduce/make_manifest.py --run out/run_<timestamp>
"""
import argparse
import json
from pathlib import Path

import pandas as pd

# Which script line writes each output file (line numbers in the shipped scripts).
WRITTEN_BY = {
    "pkg/verified_results/volume_checks_verified.csv": "src/verify_results.py:63 (models fit at :54, t-based CRV1)",
    "pkg/verified_results/table1_provider_month_descriptives.csv": "src/verify_results.py:79",
    "pkg/verified_results/checks_summary.json": "src/verify_results.py:81",
    "pkg/nhs_ed_analysis/analysis_summary.json": "src/nhs_ed_analysis/analyze.py:137",
    "pkg/nhs_ed_analysis/monthly_plot_data.csv": "src/nhs_ed_analysis/analyze.py:218",
    "pkg/nhs_ed_analysis/adjusted_plot_data.csv": "src/nhs_ed_analysis/analyze.py:115",
    "pkg/nhs_ed_audit/audit_summary.json": "src/nhs_ed_audit/audit.py:129",
    "pkg/nhs_bed_occupancy_analysis/model_results.csv": "src/nhs_bed_occupancy_analysis/analyze.py:89 (fit at :58-71)",
    "pkg/nhs_bed_occupancy_analysis/component_results.csv": "src/nhs_bed_occupancy_analysis/analyze.py:96 (fit at :58-71)",
    "pkg/nhs_bed_occupancy_analysis/analysis_summary.json": "src/nhs_bed_occupancy_analysis/analyze.py:151",
    "pkg/nhs_bed_occupancy_analysis/adjusted_plot_data.csv": "src/nhs_bed_occupancy_analysis/analyze.py:107",
}
# Which input data each output ultimately comes from.
INPUT_OF = {
    "nhs_ed": "NHS_ED_Provider_Month_2025_26.csv (2,085 provider-months; SHA-256 in input_sha256.txt; no build script)",
    "bed": "inputs/beds_202504-202603.csv + original_provider_month_2085.csv -> prepare_matched_input.py -> 1,451 rows",
    "audit": "inputs/AE2526_CQI_Open_Data_AR.csv + provider_month.csv + annual_department_types.csv",
}


def input_for(path):
    """Name the input data behind an output file."""
    if "bed_occupancy" in path:
        return INPUT_OF["bed"]
    if "audit" in path or "checks_summary" in path:
        return INPUT_OF["audit"]
    return INPUT_OF["nhs_ed"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", type=Path, required=True)
    run = p.parse_args().run.resolve()

    claims = pd.read_csv(run / "claims_check.csv", dtype=str).fillna("")
    rows = [{
        "kind": "number", "id": c["id"], "appears_in": c["where"], "quoted": c["quoted"],
        "rerun": c["rerun_rounded"], "rerun_full": c["rerun_value"],
        "output_file": c["file"], "row_or_field": (c["filter"] + " -> " if c["filter"] else "") + c["field"],
        "written_by": WRITTEN_BY.get(c["file"], "?"), "input_data": input_for(c["file"]), "check": c["result"],
    } for _, c in claims.iterrows()]

    figs = json.loads((run / "deck_figures" / "figure_manifest.json").read_text())
    for f in figs["figures"]:
        rows.append({
            "kind": "figure", "id": f["file"], "appears_in": f"Deck slide {f['deck_slide']}", "quoted": "",
            "rerun": f"sha256 {f['sha256'][:16]}...", "rerun_full": f["sha256"],
            "output_file": f"deck_figures/{f['file']}", "row_or_field": "; ".join(f["sources"]),
            "written_by": "src/reproduce/make_figures.py", "input_data": "rerun tables above",
            "check": "hash verified at write",
        })

    out = pd.DataFrame(rows)
    out.to_csv(run / "results_manifest.csv", index=False)
    n_fail = (out["kind"].eq("number") & out["check"].ne("PASS")).sum()
    print(f"results_manifest.csv: {len(out)} entries ({out.kind.eq('number').sum()} numbers, "
          f"{out.kind.eq('figure').sum()} figures); {n_fail} numbers not matching")


if __name__ == "__main__":
    main()
