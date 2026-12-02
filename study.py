"""NHS England A&E, April 2025 to March 2026: the study on one page.

Q1  Are busier months linked to longer median A&E stays?          (170 providers)
Q2  Is higher bed occupancy linked to a wider admitted-minus-non-admitted stay gap?  (118 trusts)

Every model: OLS with provider and calendar-month fixed effects (within-provider change),
provider-clustered CRV1 standard errors, t inference with G - 1 degrees of freedom.
"""
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

DATA = Path(__file__).resolve().parent / "data"


def within_provider(df, outcome, exposure, per, controls=""):
    """Fixed-effects estimate of `exposure` on `outcome` (x `per`), with its 95% CI and sample size."""
    fit = smf.ols(f"{outcome} ~ {exposure}{controls} + C(provider_code) + C(month)", df).fit(
        cov_type="cluster", use_t=True,
        cov_kwds={"groups": pd.factorize(df.provider_code)[0], "use_correction": True, "df_correction": True})
    low, high = fit.conf_int().loc[exposure] * per
    return fit.params[exposure] * per, low, high, df.provider_code.nunique(), len(df)


# Provider-months with all 12 months of published medians (2,040 rows, 170 providers).
ed = pd.read_csv(DATA / "nhs_ed_analysis/NHS_ED_Provider_Month_2025_26.csv", dtype={"provider_code": str})
ed = ed[ed.complete_12_months.eq(1)].assign(log_volume=lambda d: np.log(d.visits_per_day))

# Monthly G&A occupancy for Type 1 trusts, from the 12 NHS bed situation reports.
beds = pd.concat(
    pd.read_csv(f, dtype=str).query("Level == 'Provider' and Type == 'Type 1' and Metric == 'G&A occupancy rate'")
      .assign(month=f"{f.stem[-6:-2]}-{f.stem[-2:]}")
    for f in sorted((DATA / "nhs_bed_occupancy_analysis/inputs").glob("beds_20????.csv")))
beds = beds.assign(provider_code=beds["Org Code"].str.strip(),
                   occupancy_pp=100 * pd.to_numeric(beds.Value, errors="coerce"))[["provider_code", "month", "occupancy_pp"]]

# Link by provider and month; keep complete years; drop RWD and RQW (earlier reporting audit).
bed = (ed.merge(beds, on=["provider_code", "month"])
         .dropna(subset=["occupancy_pp", "median_los_admitted_minutes", "median_los_nonadmitted_minutes"])
         .query("0 < occupancy_pp <= 100")
         .assign(gap=lambda d: d.median_los_admitted_minutes - d.median_los_nonadmitted_minutes))
bed = bed[bed.groupby("provider_code").month.transform("nunique").eq(12) & ~bed.provider_code.isin(["RWD", "RQW"])]
covered = bed.groupby("provider_code").ecds_to_msitae_pct.transform(lambda s: s.between(80, 120).all())

PER_10PCT, PER_5PP, VOLUME = np.log(1.1), 5, " + log_volume"
results = {
    "Volume -> median stay (min per 10%)":           within_provider(ed, "median_los_minutes", "log_volume", PER_10PCT),
    "Occupancy -> stay gap (min per 5 pp)":          within_provider(bed, "gap", "occupancy_pp", PER_5PP, VOLUME),
    "Occupancy -> admitted median":                  within_provider(bed, "median_los_admitted_minutes", "occupancy_pp", PER_5PP, VOLUME),
    "Occupancy -> non-admitted median":              within_provider(bed, "median_los_nonadmitted_minutes", "occupancy_pp", PER_5PP, VOLUME),
    "Occupancy -> stay gap, 80-120% coverage rule":  within_provider(bed[covered], "gap", "occupancy_pp", PER_5PP, VOLUME),
}
for name, (est, low, high, providers, rows) in results.items():
    print(f"{name:46s} {est:+6.2f}  (95% CI {low:6.2f} to {high:6.2f})  {providers} providers, {rows:,} rows")
