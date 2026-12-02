#!/usr/bin/env bash
# run_all.sh - rerun the analysis and recreate every table, figure and reported number from data/ only.
#
#   bash run_all.sh            (uses .venv/bin/python; override with PYTHON=/path/to/python)
#
# Steps:
#   0. Verify every input file in data/ against data/SHA256SUMS.
#   1. Copy src/ code and data/ inputs into a new folder out/run_<timestamp>/ (gitignored),
#      in the folder layout the analysis scripts expect. The scripts are not modified.
#   2. Run the eight stages in dependency order. Ella's bed analysis runs through
#      src/reproduce/run_script.py, which leaves the script unchanged and only quiets
#      matplotlib's font warnings when Arial is not installed.
#   3. Check: (a) 105 numbers quoted in the report and slides against the rerun outputs,
#      (b) every rerun table against results/, (c) the results manifest against
#      results/results_manifest.csv (hash fields of figure rows excluded), (d) study.py's five estimates against results/,
#      (e) the five deck figures against figures/figure_manifest.json.
# Exit status 0 means (a)-(d) all match. Figure hashes (e) depend on fonts and platform,
# so a mismatch there is reported as a warning only.
# Nothing outside out/ is written.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="${PYTHON:-$ROOT/.venv/bin/python}"
RUN="$ROOT/out/run_$(date +%Y%m%d_%H%M%S)"
PKG="$RUN/pkg"            # Ella's analysis package layout
MINE="$RUN/basheer"       # Basheer's independent volume pipeline layout

[ -x "$PYTHON" ] || { echo "Python not found at $PYTHON (see README: Reproduce)" >&2; exit 1; }
[ -e "$RUN" ] && { echo "Refusing to reuse $RUN" >&2; exit 1; }

# Deterministic, headless plotting; no user site-packages.
export MPLBACKEND=Agg PYTHONHASHSEED=0 PYTHONNOUSERSITE=1 SOURCE_DATE_EPOCH=1764547200

# --- 0. Inputs are the committed, checksummed files --------------------------
echo "=== Verifying input checksums (data/SHA256SUMS)"
( cd "$ROOT/data" && shasum -a 256 -c --quiet SHA256SUMS ) || { echo "Input checksum mismatch" >&2; exit 1; }
echo "All $(wc -l < "$ROOT/data/SHA256SUMS" | tr -d ' ') input files match."

# --- 1. Stage code and inputs -------------------------------------------------
mkdir -p "$PKG/nhs_ed_analysis" "$PKG/nhs_ed_audit" "$PKG/nhs_bed_occupancy_analysis" "$MINE/derived"
cp -p "$ROOT/src/nhs_ed_analysis/analyze.py"                   "$PKG/nhs_ed_analysis/"
cp -p "$ROOT/data/nhs_ed_analysis/NHS_ED_Provider_Month_2025_26.csv" "$PKG/nhs_ed_analysis/"
cp -p "$ROOT/src/nhs_ed_audit/audit.py"                        "$PKG/nhs_ed_audit/"
cp -Rp "$ROOT/data/nhs_ed_audit/inputs"                        "$PKG/nhs_ed_audit/inputs"
cp -p "$ROOT"/src/nhs_bed_occupancy_analysis/*.py              "$PKG/nhs_bed_occupancy_analysis/"
cp -Rp "$ROOT/data/nhs_bed_occupancy_analysis/inputs"          "$PKG/nhs_bed_occupancy_analysis/inputs"
cp -p "$ROOT/src/verify_results.py"                            "$PKG/"
cp -Rp "$ROOT/src/scripts"                                     "$MINE/scripts"
cp -Rp "$ROOT/data/raw"                                        "$MINE/raw"

{ echo "run_started: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "python: $("$PYTHON" -c 'import sys; print(sys.version.split()[0])')"
  echo "platform: $(uname -sm)"; } > "$RUN/environment.txt"
"$PYTHON" -m pip freeze --local > "$RUN/pip_freeze.txt"
( cd "$RUN" && find . -type f ! -name "*.py" ! -name environment.txt ! -name pip_freeze.txt -print0 | sort -z | xargs -0 shasum -a 256 ) > "$RUN/input_sha256.txt"

# --- 2. Run each stage in dependency order -----------------------------------
log() { echo; echo "=== [$(date +%H:%M:%S)] $*"; }
run() { log "$1"; shift; ( "$@" ) 2>&1 | tee -a "$RUN/run_log.txt"; }

run "1/8 Volume analysis (src/nhs_ed_analysis/analyze.py)" \
    "$PYTHON" "$PKG/nhs_ed_analysis/analyze.py"
run "2/8 Source audit (src/nhs_ed_audit/audit.py)" \
    "$PYTHON" "$PKG/nhs_ed_audit/audit.py"
run "3/8 Rebuild bed-matched input from the 12 bed files (prepare_matched_input.py)" \
    "$PYTHON" "$PKG/nhs_bed_occupancy_analysis/prepare_matched_input.py"
run "4/8 Bed occupancy analysis on the rebuilt input (analyze.py)" \
    bash -c "cd '$PKG/nhs_bed_occupancy_analysis' && '$PYTHON' '$ROOT/src/reproduce/run_script.py' analyze.py --input reconstructed_matched_input.csv --output ."
run "5/8 Independent bed validation (validate_workspace_analysis.py)" \
    "$PYTHON" "$PKG/nhs_bed_occupancy_analysis/validate_workspace_analysis.py"
run "6/8 Volume sensitivity table and Table 1 (src/verify_results.py)" \
    "$PYTHON" "$PKG/verify_results.py" --data-root "$PKG" --output "$PKG/verified_results"
run "7/8 Independent volume pipeline (src/scripts/build_panel.py, analysis.py)" \
    bash -c "'$PYTHON' '$MINE/scripts/build_panel.py' && '$PYTHON' '$MINE/scripts/analysis.py'"
run "8/8 Deck figures (src/reproduce/make_figures.py)" \
    "$PYTHON" "$ROOT/src/reproduce/make_figures.py" --run "$RUN"

# --- 3. Checks -----------------------------------------------------------------
set +e
log "Check: reported numbers and committed tables"
"$PYTHON" "$ROOT/src/reproduce/compare.py" --run "$RUN" --shipped "$ROOT/results" \
          --mine-shipped "$ROOT/results/scripts_derived" --claims "$ROOT/src/reproduce/claims.csv" 2>&1 | tee -a "$RUN/run_log.txt"
status=${PIPESTATUS[0]}

log "Check: results manifest"
"$PYTHON" "$ROOT/src/reproduce/make_manifest.py" --run "$RUN" 2>&1 | tee -a "$RUN/run_log.txt"
# Number rows fully; figure rows without their font/platform-dependent hash fields.
"$PYTHON" "$ROOT/src/reproduce/check_manifest.py" "$RUN/results_manifest.csv" "$ROOT/results/results_manifest.csv" 2>&1 | tee -a "$RUN/run_log.txt"
[ "${PIPESTATUS[0]}" -eq 0 ] || status=1

log "Check: study.py gives the same estimates as the full pipeline"
"$PYTHON" "$ROOT/src/reproduce/check_study.py" 2>&1 | tee -a "$RUN/run_log.txt"
[ "${PIPESTATUS[0]}" -eq 0 ] || status=1

log "Check: deck figure hashes (warning only)"
"$PYTHON" - "$RUN/deck_figures/figure_manifest.json" "$ROOT/figures/figure_manifest.json" <<'EOF' 2>&1 | tee -a "$RUN/run_log.txt"
import json, sys
new, old = (json.load(open(p))["figures"] for p in sys.argv[1:])
same = [a["file"] for a, b in zip(new, old) if a["sha256"] == b["sha256"]]
print(f"{len(same)} of {len(old)} deck figures byte-identical to figures/")
if len(same) < len(old):
    print("WARNING: figure bytes differ (fonts/platform); plotted values come from the checked tables above")
EOF
set -e
echo "run_finished: $(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$RUN/environment.txt"
log "Done (exit $status). Outputs in ${RUN#$ROOT/}"
exit "$status"
