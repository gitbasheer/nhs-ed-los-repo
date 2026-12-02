# Data and code availability statement (draft for group review)

All data are publicly available aggregate statistics published by NHS England, with no patient
identifiers, and are used under the Open Government Licence v3.0: the 2025-26 Accident and
Emergency Clinical Quality Indicators
(https://digital.nhs.uk/data-and-information/publications/statistical/hospital-accident--emergency-activity/2025-26),
the 2025-26 monthly general and acute bed situation reports
(https://www.england.nhs.uk/statistics/statistical-work-areas/bed-availability-and-occupancy/),
and the 2025-26 monthly A&E attendances and emergency admissions situation reports.
File URLs and SHA-256 fingerprints for the bed and CQI files are listed in
`data/nhs_bed_occupancy_analysis/source_manifest.csv`; every input file in `data/` is
fingerprinted in `data/SHA256SUMS`, which `run_all.sh` verifies before running.

The analysis code, input snapshots and a single script that reruns the analysis and recreates every table, figure and
reported number (`run_all.sh`, Python 3.10, pinned package versions in `requirements.txt`) are
in this repository. `results/results_manifest.csv` links each number in the report and slides
to the output file, row and script line that produce it.

Limits: the 2,085-row provider-month panel (`data/nhs_ed_analysis/NHS_ED_Provider_Month_2025_26.csv`)
has no build script yet; it is included as a checksummed input. Download dates of the source
files were not recorded.

AI assistance was used to build the reproducibility package and checks; the analysis and conclusions are the team's.
