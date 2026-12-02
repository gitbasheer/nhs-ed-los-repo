# Verification run, 1 December 2026

| | |
|---|---|
| Command | `bash run_all.sh; echo "exit=$?"` (from the repository root) |
| Commit | `5101561` (working tree clean) |
| Started / finished | 2026-12-01 21:22:54 to 21:23:30 local (2026-12-02 02:22:54Z to 02:23:30Z), 36 seconds |
| Machine | macOS, Apple silicon (Darwin arm64), Arial installed |
| Python | 3.10.22 in a fresh `.venv` from `requirements.txt` |
| Key packages | numpy 2.2.6, pandas 2.3.3, scipy 1.15.3, statsmodels 0.15.0, matplotlib 3.10.9, patsy 1.0.3, pillow 12.3.0 |
| Exit status | **0** |
| Full log | [`run_log_2026-12-01.txt`](run_log_2026-12-01.txt) |

## Result

| Check | Result |
|---|---|
| Input files against `data/SHA256SUMS` | 37 of 37 match |
| Rerun tables against `results/` | 37 of 37 byte-identical |
| Numbers quoted in the report and slides | 105 of 105 match |
| `results/results_manifest.csv` | matches: 105 number rows, 5 figure rows (hash fields excluded) |
| `study.py` against the full pipeline | 5 of 5 estimates match |
| Deck figures against `figures/` | 5 of 5 byte-identical |

Headline estimates printed during the run (stage 4 and stage 6):

| Model | Estimate | 95% CI | Sample |
|---|---|---|---|
| Volume, primary (min per 10% more attendance) | -0.034 | -1.148 to 1.080 | 170 providers, 2,040 |
| Occupancy, stay gap (min per 5 pp) | 26.133 | 1.897 to 50.370 | 118 trusts, 1,416 |
| Occupancy, admitted median | 31.663 | 8.366 to 54.961 | 118 trusts, 1,416 |
| Occupancy, non-admitted median | 5.530 | 1.735 to 9.325 | 118 trusts, 1,416 |
| Occupancy, 80-120% coverage rule | 15.030 | -4.945 to 35.004 | 90 trusts, 1,080 |

## Console output (checks, verbatim)

```
$ bash run_all.sh; echo "exit=$?"
=== Verifying input checksums (data/SHA256SUMS)
All 37 input files match.
...
=== [21:23:29] Check: reported numbers and committed tables

Committed-results comparison (compare_shipped.csv):
  IDENTICAL              37

Deck/report numbers (claims_check.csv): 105 of 105 match

=== [21:23:30] Check: results manifest
results_manifest.csv: 110 entries (105 numbers, 5 figures); 0 numbers not matching
results_manifest.csv matches results/: 105 number rows, 5 figure rows (hash fields excluded)

=== [21:23:30] Check: study.py gives the same estimates as the full pipeline
match   Volume -> median stay (min per 10%)
match   Occupancy -> stay gap (min per 5 pp)
match   Occupancy -> admitted median
match   Occupancy -> non-admitted median
match   Occupancy -> stay gap, 80-120% coverage rule
study.py: 5 of 5 estimates match results/

=== [21:23:30] Check: deck figure hashes (warning only)
5 of 5 deck figures byte-identical to figures/

=== [21:23:30] Done (exit 0). Outputs in out/run_20261201_212254
exit=0
```

## Notes on the log

- **NumPy RuntimeWarnings in stage 5** (`validate_workspace_analysis.py:12`: divide by zero,
  overflow and invalid value in `matmul`). They come from the plain-NumPy cross-check of the bed
  regression, which inverts a 131-parameter fixed-effects design matrix; they appear on every run.
  The script's own checks pass in the same run (`independent_numpy_coefficient_check: passed`,
  `independent_numpy_provider_clustered_se_check: passed`, 11,328 source checks, 0 mismatches).
  The script is Ella Cheng's and is included unmodified.
- **`"analysis_date": "2026-11-30"`** in the stage 4 summary is a fixed value set in the bed
  analysis script, not the date of this run.
- **Pooled models** printed first in stages 1 and 4 (for example +2.04 min per 10% volume, +36.1
  min per 5 pp occupancy) are descriptive, without provider or month effects; they are not the
  study's estimates.
