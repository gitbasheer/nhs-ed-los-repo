"""Reproduce the four figures and headline numbers from the 11/17 progress doc.

Reconstructed after the original analysis script was lost. Run
scripts/build_panel.py first; this reads derived/panel.csv.

Definitions recovered by matching the published figures:
  volume       ECDS attendances per day (MSITAE_COMPARISON_ECDS / days in month)
  stay         TOTAL_TIME_MEDIAN, minutes
  Figure 1     pooled Pearson r of stay on visits per day (r = 0.15)
  Figure 2     two-way fixed effects (provider + month), residualised log volume
               x100 against residualised stay; view limited to the 1st-99th
               percentile of adjusted volume, leaving 42 records outside
  Figure 3     unweighted monthly means across providers
  Figure 4     FE slope x ln(1.1) = minutes per 10% higher volume, 95% CI with
               SEs clustered by provider; sensitivity row drops providers with
               2+ extreme records; Type 1 row keeps providers reporting Type 1
               attendances in any SitRep CSV month

Outputs go to derived/: fig1-fig4 PNGs, extreme_records.csv, results.txt.
"""
import pathlib

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "derived"
SITREP = ROOT / "raw" / "sitrep"

# Sensitivity rule: drop providers with this many or more of the Figure 2
# extreme records (8 providers, leaving 162).
MIN_EXTREME_RECORDS = 2

# Arial where installed; matplotlib's bundled DejaVu Sans otherwise (avoids findfont warnings).
HAS_ARIAL = any(f.name == "Arial" for f in matplotlib.font_manager.fontManager.ttflist)
plt.rcParams.update({
    "font.family": "Arial" if HAS_ARIAL else "DejaVu Sans",
    "font.size": 11,
    "axes.spines.top": False,
    "axes.spines.right": False,
})


def load():
    p = pd.read_csv(OUT / "panel.csv")
    p["days"] = pd.to_datetime(p["month"]).dt.days_in_month
    p["visits_per_day"] = p["ecds_attendances"] / p["days"]
    p["log_volume"] = np.log(p["visits_per_day"])
    return p


def fe_slope(d, x="log_volume"):
    """Minutes per 10% higher volume from a provider + month FE model.

    Provider-clustered CRV1 SEs with small-sample correction and t inference
    with G - 1 df, matching the Methods and nhs_ed_analysis/analyze.py:49-52.
    """
    m = smf.ols(f"median_minutes ~ {x} + C(org_code) + C(month)", d).fit(
        cov_type="cluster", use_t=True,
        cov_kwds={"groups": pd.factorize(d["org_code"])[0],
                  "use_correction": True, "df_correction": True})
    k = np.log(1.1)
    lo, hi = m.conf_int().loc[x]
    return m.params[x] * k, lo * k, hi * k


def residualise(d, col):
    return smf.ols(f"{col} ~ C(org_code) + C(month)", d).fit().resid


def figure1(p):
    fig, ax = plt.subplots(figsize=(8.5, 3))
    ax.scatter(p["visits_per_day"], p["median_minutes"], s=6, c="black", alpha=0.18, lw=0)
    b, a = np.polyfit(p["log_volume"], p["median_minutes"], 1)
    xs = np.linspace(p["log_volume"].min(), p["log_volume"].max(), 100)
    ax.plot(np.exp(xs), a + b * xs, c="black", lw=1.5)
    ax.set_xscale("log")
    ax.set_xticks([2, 10, 50, 250, 1000], ["2", "10", "50", "250", "1000"])
    ax.set_yticks([0, 300, 600, 900])
    ax.set_xlabel("Visits per day (log scale)")
    ax.set_ylabel("Median stay\n(minutes)")
    fig.tight_layout()
    fig.savefig(OUT / "fig1_overall.png", dpi=200)


def figure2(p):
    p["adj_x"] = residualise(p, "log_volume") * 100
    p["adj_y"] = residualise(p, "median_minutes")
    lo, hi = np.percentile(p["adj_x"], [1, 99])
    p["extreme"] = (p["adj_x"] < lo) | (p["adj_x"] > hi)
    fig, ax = plt.subplots(figsize=(8.5, 3))
    ax.scatter(p["adj_x"], p["adj_y"], s=6, c="black", alpha=0.18, lw=0)
    ax.axhline(0, c="black", lw=1.5)
    ax.axvline(0, c="black", lw=0.6, ls=":")
    ax.set_xlim(lo, hi)
    ax.set_xlabel("Adjusted log volume (x100)")
    ax.set_ylabel("Adjusted median\nstay (minutes)")
    fig.tight_layout()
    fig.savefig(OUT / "fig2_within_provider.png", dpi=200)
    return lo, hi


def figure3(p):
    monthly = p.groupby("month")[["visits_per_day", "median_minutes"]].mean()
    labels = pd.to_datetime(monthly.index).strftime("%b")
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(8.5, 3.8), sharex=True)
    top.plot(labels, monthly["visits_per_day"], c="black", marker="o", ms=4)
    top.set_ylabel("Visits per day")
    bottom.plot(labels, monthly["median_minutes"], c="black", marker="o", ms=4)
    bottom.set_ylabel("Mean median\nstay (minutes)")
    bottom.set_xlabel("April 2025 to March 2026")
    fig.tight_layout()
    fig.savefig(OUT / "fig3_monthly.png", dpi=200)
    return monthly


def type1_providers():
    """Org codes with Type 1 attendances > 0 in any of the 12 SitRep CSVs."""
    frames = [pd.read_csv(f) for f in sorted(SITREP.glob("*.csv"))]
    s = pd.concat(frames)
    s["type1"] = pd.to_numeric(s["A&E attendances Type 1"], errors="coerce")
    totals = s.groupby(s["Org Code"].str.strip())["type1"].sum()
    return set(totals[totals > 0].index)


def figure4(p):
    coverage_ok = p.groupby("org_code")["ecds_coverage_pct"].apply(lambda s: s.between(80, 120).all())
    msitae_ok = p.groupby("org_code")["msitae_attendances"].apply(lambda s: (s > 0).all())
    msitae = p[p["org_code"].isin(msitae_ok[msitae_ok].index)].copy()
    msitae["log_msitae"] = np.log(msitae["msitae_attendances"] / msitae["days"])
    extreme_counts = p[p["extreme"]].groupby("org_code").size()
    flagged = extreme_counts[extreme_counts >= MIN_EXTREME_RECORDS].index
    samples = [
        ("Original sample", p, "log_volume"),
        (f"Exclude {len(flagged)} providers", p[~p["org_code"].isin(flagged)], "log_volume"),
        ("Coverage 80-120%", p[p["org_code"].isin(coverage_ok[coverage_ok].index)], "log_volume"),
        ("MSitAE counts", msitae, "log_msitae"),
        ("Type 1 providers", p[p["org_code"].isin(type1_providers())], "log_volume"),
    ]
    rows = []
    for label, d, x in samples:
        est, lo, hi = fe_slope(d, x)
        rows.append((f"{label} ({d['org_code'].nunique()})", est, lo, hi, len(d)))
    fig, ax = plt.subplots(figsize=(8.5, 3.6))
    for i, (label, est, lo, hi, _) in enumerate(rows):
        ax.errorbar(est, -i, xerr=[[est - lo], [hi - est]], fmt="o", c="black", capsize=4)
    ax.axvline(0, c="black", lw=1, ls=":")
    ax.set_yticks([-i for i in range(len(rows))], [r[0] for r in rows])
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.set_xlim(-10, 4)
    ax.set_xlabel("Minutes per 10% higher volume")
    fig.tight_layout()
    fig.savefig(OUT / "fig4_sensitivity.png", dpi=200)
    return rows


def main():
    p = load()
    r = p["visits_per_day"].corr(p["median_minutes"])
    figure1(p)
    lo, hi = figure2(p)
    monthly = figure3(p)
    rows = figure4(p)

    extreme = p[p["extreme"]].sort_values(["org_code", "month"])
    extreme[["org_code", "org_name", "month", "ecds_attendances", "msitae_attendances",
             "ecds_coverage_pct", "median_minutes", "adj_x", "adj_y"]].to_csv(
        OUT / "extreme_records.csv", index=False)

    lines = [
        f"Sample: {p['org_code'].nunique()} providers, {len(p)} records",
        f"Figure 1: pooled r = {r:.3f}",
        f"Figure 2: view {lo:.1f} to {hi:.1f}; {int(p['extreme'].sum())} records outside "
        f"({extreme['org_code'].nunique()} providers)",
        f"Figure 3: volume peaks {pd.to_datetime(monthly['visits_per_day'].idxmax()):%B %Y}; "
        f"stay peaks {pd.to_datetime(monthly['median_minutes'].idxmax()):%B %Y}",
        monthly.round(1).to_string(),
        "Figure 4: minutes per 10% higher volume [95% CI], records",
        *[f"  {label:32} {est:6.2f} [{lo_:6.2f}, {hi_:5.2f}]  n={n}" for label, est, lo_, hi_, n in rows],
        f"  Exclude row: providers with {MIN_EXTREME_RECORDS}+ of the {int(p['extreme'].sum())} extreme records",
        "Footnote: Volume is ECDS attendances (CQI measure AEQI011, MSITAE_COMPARISON_ECDS), "
        "which are lower than SitRep (MSitAE) attendance totals.",
    ]
    (OUT / "results.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
