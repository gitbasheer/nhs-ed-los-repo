"""Rebuild the provider-month analysis panel from the HES A&E 2025-26 CQI open data.

Reconstructed after the original cleaning script was lost. Reproduces the
progress-doc sample: 170 providers x 12 months = 2,040 records.

Inclusion rule: a provider is kept only if TOTAL_TIME_MEDIAN (median total time
in department, minutes) is published and unsuppressed in all 12 months,
April 2025 to March 2026. The national ENG row is dropped.

Outputs (written to derived/):
  panel.csv       one row per provider-month in the sample
  exclusions.csv  every dropped provider and why
"""
import csv
import collections
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "raw" / "hes_ae" / "AE2526_CQI_Open_Data_AR.csv"
OUT = ROOT / "derived"

MONTHS = [f"2025-{m:02d}" for m in range(4, 13)] + [f"2026-{m:02d}" for m in range(1, 4)]
MEASURES = {
    "TOTAL_TIME_MEDIAN": "median_minutes",
    "TOTAL_TIME_DENOM": "time_denominator",
    "MSITAE_COMPARISON_ECDS": "ecds_attendances",
    "MSITAE_COMPARISON_MSITAE": "msitae_attendances",
    "MSITAE_COMPARISON_ECDS_RATE": "ecds_coverage_pct",
}


def usable(value, suppression):
    return value not in ("", "*") and suppression != "Y"


def main():
    data = collections.defaultdict(dict)  # (org, measure) -> {month: value or None}
    names = {}
    with open(SRC, encoding="latin-1", newline="") as f:
        for r in csv.DictReader(f):
            org = r["ORG_CODE"]
            if org == "ENG":
                continue
            names[org] = r["ORG_NAME"]
            value = r["MEASURE_VALUE"] if usable(r["MEASURE_VALUE"], r["SUPPRESSION"]) else None
            data[(org, r["MEASURE_NAME"])][r["ATTENDANCE_MONTH"]] = value

    kept, excluded = [], []
    for org in sorted(names):
        medians = data.get((org, "TOTAL_TIME_MEDIAN"), {})
        published = sum(m in medians for m in MONTHS)
        valid = sum(medians.get(m) is not None for m in MONTHS)
        if valid == 12:
            kept.append(org)
        else:
            if published == 0:
                reason = "no median published in any month"
            elif published < 12:
                reason = f"median published for {published} of 12 months"
            else:
                reason = f"median suppressed in {12 - valid} month(s)"
            excluded.append({"org_code": org, "org_name": names[org],
                             "valid_median_months": valid, "reason": reason})

    OUT.mkdir(exist_ok=True)
    with open(OUT / "panel.csv", "w", newline="") as f:
        w = csv.DictWriter(f, ["org_code", "org_name", "month", *MEASURES.values()])
        w.writeheader()
        for org in kept:
            for month in MONTHS:
                row = {"org_code": org, "org_name": names[org], "month": month}
                for measure, col in MEASURES.items():
                    row[col] = data.get((org, measure), {}).get(month)
                w.writerow(row)
    with open(OUT / "exclusions.csv", "w", newline="") as f:
        w = csv.DictWriter(f, ["org_code", "org_name", "valid_median_months", "reason"])
        w.writeheader()
        w.writerows(excluded)

    print(f"providers in source: {len(names)}")
    print(f"excluded: {len(excluded)}")
    print(f"kept: {len(kept)} providers, {len(kept) * 12} records")


if __name__ == "__main__":
    main()
