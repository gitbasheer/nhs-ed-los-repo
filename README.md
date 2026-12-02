# NHS England A&E length of stay, attendance and bed occupancy, 2025-26

Within providers, are busier months linked to longer median A&E stays, and higher bed occupancy to a wider admitted versus non-admitted stay gap?

- **Volume:** no clear evidence of longer median stays in busier months: -0.03 min per 10% more attendance (95% CI -1.15 to 1.08), 170 providers.
- **Occupancy (preliminary):** +26.1 min wider admitted-minus-non-admitted gap per 5 points (95% CI 1.9 to 50.4), 118 trusts; +15.0 (95% CI -4.9 to 35.0) under the 80-120% coverage rule. Association, not cause; not boarding time.

| Finding | Estimate | 95% CI | Sample |
|---|---|---|---|
| Volume -> median stay | -0.03 min per 10% | -1.15 to 1.08 | 170 providers, 2,040 |
| Occupancy -> stay gap | +26.1 min per 5 pp | 1.9 to 50.4 | 118 trusts, 1,416 |
| Occupancy -> admitted median | +31.7 min per 5 pp | 8.4 to 55.0 | 118 trusts, 1,416 |
| Occupancy -> non-admitted median | +5.5 min per 5 pp | 1.7 to 9.3 | 118 trusts, 1,416 |

![Three horizontal confidence intervals: admitted around 32 minutes with a wide interval, non-admitted around 6 minutes with a narrow interval, and the red difference around 26 minutes with a wide interval that stays above zero.](figures/Figure7_admitted_vs_nonadmitted.png)

*The wider gap comes mostly from longer admitted stays; bars are provider-clustered 95% CIs.*

![Seven horizontal confidence intervals; most center near 23 to 28 minutes and stay above zero, while the coverage rule (about 15) and previous-month occupancy (about 5) intervals cross zero.](figures/Figure8_occupancy_sensitivity.png)

*The occupancy estimate across sensitivity analyses; the primary model is in red.*

Other three figures: [figures/](figures/). The study on one page: [`study.py`](study.py).

```mermaid
flowchart LR
    A["NHS A&E quality indicators + bed situation reports"] --> B["Link by provider and month, Apr 2025 to Mar 2026"]
    B --> C["170 providers, 2,040 rows / 118 trusts, 1,416 rows"]
    C --> D["Audit: 42 extreme records checked against source"]
    D --> E["Fixed-effects models: provider + month, clustered SE"]
    E --> F["Sensitivity checks"]
    F --> G["Tables and figures"]
    G --> H["Report and slides"]
    G -.- S["105 reported numbers checked against rerun output"]
```

## Reproduce

```bash
python3.10 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
bash run_all.sh
```

```
$ bash run_all.sh; echo "exit=$?"
=== Verifying input checksums (data/SHA256SUMS)
All 37 input files match.
...
Committed-results comparison (compare_shipped.csv):
  IDENTICAL              37

Deck/report numbers (claims_check.csv): 105 of 105 match
...
results_manifest.csv matches results/: 105 number rows, 5 figure rows (hash fields excluded)
...
study.py: 5 of 5 estimates match results/
...
5 of 5 deck figures byte-identical to figures/

=== [21:23:30] Done (exit 0). Outputs in out/run_20261201_212254
exit=0
```

*Clean run on 1 December 2026 (macOS, Python 3.10.22, commit 5101561), abridged; record in [docs/run_record_2026-12-01.md](docs/run_record_2026-12-01.md).*

## Limits

`src/scripts/build_panel.py` builds Basheer's independent volume panel. The main analysis's 2,085-row panel has no build script yet; it is a checksummed input (`data/SHA256SUMS`).

## Data and credits

Data: NHS England A&E Clinical Quality Indicators and bed situation reports 2025-26, Open Government Licence v3.0.

Team: April, Basheer Alkhalil, Ella Cheng, Nadine. Ella Cheng wrote most of the analysis code in `src/`, included unmodified.

AI assistance was used to build the reproducibility package and checks; the analysis and conclusions are the team's.
