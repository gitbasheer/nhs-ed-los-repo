"""Reproduce the preliminary NHS ED volume/LOS analysis and four figures.

Run `python analyze.py` from this folder after installing requirements.txt.
All models use provider-month aggregates and equal provider-month weights.
"""

from pathlib import Path
import json
import platform
import hashlib

import numpy as np
import pandas as pd
from scipy import stats
import scipy
import statsmodels
import statsmodels.formula.api as smf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import ScalarFormatter


ROOT = Path(__file__).resolve().parent
FIGURES = ROOT / "figures"
FIGURES.mkdir(exist_ok=True)
SOURCE = ROOT / "NHS_ED_Provider_Month_2025_26.csv"
df = pd.read_csv(SOURCE, dtype={"provider_code": str, "month": str})
assert not df.duplicated(["provider_code", "month"]).any()
assert df[["ed_visits", "median_los_minutes"]].notna().all().all()
assert (df[["ed_visits", "median_los_minutes"]] > 0).all().all()
df["log_volume"] = np.log(df["visits_per_day"])
df["msitae_daily"] = df["msitae_visits"] / df["days_in_month"]
df["log_msitae"] = np.log(df["msitae_daily"].where(df["msitae_daily"] > 0))
balanced = df.loc[df["complete_12_months"].eq(1)].copy()
assert len(balanced) == 2040
assert balanced.groupby("provider_code").size().eq(12).all()


def fit_model(data, label, exposure="log_volume", provider_effect=True, month_effect=True):
    sample = data.dropna(subset=[exposure, "median_los_minutes"]).copy()
    terms = [exposure]
    if provider_effect:
        terms.append("C(provider_code)")
    if month_effect:
        terms.append("C(month)")
    formula = "median_los_minutes ~ " + " + ".join(terms)
    groups = pd.factorize(sample["provider_code"])[0]
    result = smf.ols(formula, data=sample).fit(
        cov_type="cluster", use_t=True,
        cov_kwds={"groups": groups, "use_correction": True, "df_correction": True},
    )
    beta = float(result.params[exposure])
    low, high = result.conf_int().loc[exposure].astype(float)
    factor = np.log(1.10)
    row = {
        "model": label, "observations": len(sample),
        "providers": sample["provider_code"].nunique(),
        "exposure": exposure, "provider_fixed_effects": provider_effect,
        "month_fixed_effects": month_effect,
        "minutes_per_10pct_more_volume": beta * factor,
        "ci95_low_minutes": low * factor, "ci95_high_minutes": high * factor,
        "p_value": float(result.pvalues[exposure]),
        "beta_minutes_per_log_unit": beta,
        "cluster_se_per_log_unit": float(result.bse[exposure]),
        "cluster_inference_df": sample["provider_code"].nunique() - 1,
        "formula": formula,
    }
    print(json.dumps(row), flush=True)
    return row, result


models = []
pooled, _ = fit_model(balanced, "Pooled association", provider_effect=False, month_effect=False)
models.append(pooled)
provider_only, _ = fit_model(balanced, "Provider effects only", month_effect=False)
models.append(provider_only)
primary, primary_fit = fit_model(balanced, "Primary: provider + month effects")
models.append(primary)
all_available, _ = fit_model(df, "All available provider-months")
models.append(all_available)

# This illustrative reporting-completeness restriction is an exploratory check.
# The 80-120% range is an analyst-selected band, without a claim of NHS validation.
coverage_ok = balanced["ecds_to_msitae_pct"].between(80, 120)
stable_providers = coverage_ok.groupby(balanced["provider_code"]).all()
stable = balanced.loc[balanced["provider_code"].isin(stable_providers[stable_providers].index)]
coverage_result, _ = fit_model(stable, "Coverage 80-120% in all 12 months")
models.append(coverage_result)

positive_msitae = balanced.groupby("provider_code")["msitae_daily"].min().gt(0)
official = balanced.loc[balanced["provider_code"].isin(positive_msitae[positive_msitae].index)]
official_result, _ = fit_model(official, "MSitAE volume, positive in all months", exposure="log_msitae")
models.append(official_result)

provider_means = balanced.groupby("provider_code").agg(
    provider_name=("provider_name", "last"),
    mean_visits_per_day=("visits_per_day", "mean"),
    mean_monthly_median_los_minutes=("median_los_minutes", "mean"),
)
provider_means.to_csv(ROOT / "provider_means.csv")

adjustment = "C(provider_code) + C(month)"
rx = smf.ols("log_volume ~ " + adjustment, data=balanced).fit().resid
ry = smf.ols("median_los_minutes ~ " + adjustment, data=balanced).fit().resid
assert np.isclose(float(rx @ ry / (rx @ rx)), primary["beta_minutes_per_log_unit"], rtol=1e-7, atol=1e-8)
display_low, display_high = rx.quantile([.01,.99])
central_volume = rx.between(display_low, display_high)
trimmed, _ = fit_model(balanced.loc[central_volume], "Adjusted volume 1st-99th percentile")
models.append(trimmed)
models_df = pd.DataFrame(models)
models_df.to_csv(ROOT / "model_results.csv", index=False)
balanced["adjusted_log_volume_x100"] = 100 * rx
balanced["adjusted_median_los_minutes"] = ry
balanced[["provider_code", "month", "adjusted_log_volume_x100", "adjusted_median_los_minutes"]].to_csv(
    ROOT / "adjusted_plot_data.csv", index=False,
)
within_x = balanced["log_volume"] - balanced.groupby("provider_code")["log_volume"].transform("mean")
within_y = balanced["median_los_minutes"] - balanced.groupby("provider_code")["median_los_minutes"].transform("mean")
summary = {
    "sample_choice": "Primary analysis uses the 170 providers with all 12 months. All 177 providers are a sensitivity analysis.",
    "observations": len(balanced), "providers": int(balanced["provider_code"].nunique()),
    "period": [balanced["month"].min(), balanced["month"].max()],
    "pooled_pearson_raw_volume_los": float(stats.pearsonr(balanced["visits_per_day"], balanced["median_los_minutes"]).statistic),
    "pooled_spearman_volume_los": float(stats.spearmanr(balanced["visits_per_day"], balanced["median_los_minutes"]).statistic),
    "between_provider_pearson": float(stats.pearsonr(provider_means["mean_visits_per_day"], provider_means["mean_monthly_median_los_minutes"]).statistic),
    "within_provider_pearson_log_volume": float(stats.pearsonr(within_x, within_y).statistic),
    "provider_and_month_adjusted_pearson": float(stats.pearsonr(rx, ry).statistic),
    "figure2_displayed_observations": int(central_volume.sum()),
    "extreme_2pct_exposure_share_of_residual_squares": float((rx[~central_volume]**2).sum()/(rx**2).sum()),
    "primary_model": primary, "sensitivity_models": models[3:],
    "missing_optional_admitted_los_balanced": int(balanced["median_los_admitted_minutes"].isna().sum()),
    "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
    "versions": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
                 "scipy": scipy.__version__, "statsmodels": statsmodels.__version__, "matplotlib": matplotlib.__version__},
}
(ROOT / "analysis_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
print("SUMMARY", json.dumps(summary, indent=2), flush=True)

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 11, "axes.titlesize": 15,
    "axes.labelsize": 11, "axes.spines.top": False, "axes.spines.right": False,
    "axes.edgecolor": "#8995A1", "text.color": "#1C3045", "axes.labelcolor": "#1C3045",
    "xtick.color": "#41566B", "ytick.color": "#41566B",
    "savefig.facecolor": "white", "pdf.fonttype": 42, "ps.fonttype": 42,
})
BLUE, ORANGE, GRAY = "#2166A5", "#D46C30", "#9BA7B2"
source_line = "Source: NHS England, Hospital A&E Activity 2025-26. Provider-month aggregates."


def save_figure(fig, stem):
    fig.savefig(FIGURES / f"{stem}.png", dpi=300, bbox_inches="tight")
    fig.savefig(FIGURES / f"{stem}.pdf", bbox_inches="tight")
    plt.close(fig)


# Figure 1: show the pooled descriptive association without treating repeated
# monthly observations as independent for inferential p-values.
fig, ax = plt.subplots(figsize=(9.6, 6))
fig.subplots_adjust(top=.83, bottom=.19, left=.12, right=.97)
fig.suptitle("ED visit volume and length of stay", x=.12, ha="left", y=.98, weight="bold", fontsize=18)
fig.text(.12, .91, "2,040 monthly observations from 170 providers | April 2025-March 2026", fontsize=11, color="#51677B")
ax.scatter(balanced["visits_per_day"], balanced["median_los_minutes"], s=17, alpha=.25, color=BLUE, linewidths=0, rasterized=True)
grid = np.geomspace(balanced["visits_per_day"].min(), balanced["visits_per_day"].max(), 200)
fit = np.polyfit(balanced["log_volume"], balanced["median_los_minutes"], 1)
ax.plot(grid, fit[0]*np.log(grid)+fit[1], color=ORANGE, lw=2, label="Descriptive log-volume fit")
ax.set_xscale("log")
ax.set_xticks([2, 5, 10, 25, 50, 100, 250, 500, 1000])
ax.xaxis.set_major_formatter(ScalarFormatter())
ax.set_xlabel("Monthly ED visits / calendar days (log scale)")
ax.set_ylabel("Monthly median ED length of stay (minutes)")
ax.grid(axis="y", alpha=.16)
ax.legend(frameon=False, loc="upper left")
ax.text(.98,.96, f"Pearson r = {summary['pooled_pearson_raw_volume_los']:.2f}\nSpearman rho = {summary['pooled_spearman_volume_los']:.2f}",
        transform=ax.transAxes, va="top", ha="right", fontsize=11)
fig.text(.12,.065,"Each dot is one provider-month. Repeated months share the same provider.",fontsize=9,color="#51677B")
fig.text(.12,.025,source_line,fontsize=8,color="#51677B")
save_figure(fig,"01_pooled_volume_los")

# Figure 2: FWL residual plot matching the primary fixed-effects model.
fig, ax = plt.subplots(figsize=(9.6,6))
fig.subplots_adjust(top=.80,bottom=.21,left=.12,right=.97)
fig.suptitle("Within-provider monthly volume and length of stay",x=.12,ha="left",y=.98,weight="bold",fontsize=17)
effect=primary["minutes_per_10pct_more_volume"]
ci_lo,ci_hi=primary["ci95_low_minutes"],primary["ci95_high_minutes"]
fig.text(.12,.91,"Provider and calendar-month effects removed | 170 providers",fontsize=11,color="#51677B")
fig.text(.12,.855,f"10% higher volume: {effect:+.2f} minutes (95% CI {ci_lo:+.2f} to {ci_hi:+.2f})",fontsize=11,color=BLUE,weight="bold")
ax.scatter(100*rx,ry,s=13,alpha=.15,color=GRAY,linewidths=0,rasterized=True)
bins=pd.DataFrame({"x":100*rx,"y":ry})
bins["bin"]=pd.qcut(bins["x"],q=10,duplicates="drop")
means=bins.groupby("bin",observed=True)[["x","y"]].mean()
ax.scatter(means["x"],means["y"],s=50,color=BLUE,edgecolor="white",linewidth=.7,zorder=4,label="Equal-count bin means")
xline=np.linspace(float(rx.min()),float(rx.max()),200)
beta=primary["beta_minutes_per_log_unit"]
beta_low,beta_high=primary_fit.conf_int().loc["log_volume"]
ax.plot(100*xline,beta*xline,color=ORANGE,lw=2,label="Adjusted linear fit")
band=np.stack([beta_low*xline,beta_high*xline])
ax.fill_between(100*xline,band.min(axis=0),band.max(axis=0),color=ORANGE,alpha=.15)
ax.axhline(0,color="#7E8C99",lw=.8,ls="--")
ax.axvline(0,color="#7E8C99",lw=.8,ls="--")
ax.set_xlabel("Adjusted deviation in log daily visit volume (x100)")
ax.set_ylabel("Adjusted deviation in median LOS (minutes)")
ax.set_xlim(100*display_low,100*display_high)
ax.grid(axis="y",alpha=.15)
ax.legend(frameon=False,loc="lower right",fontsize=9)
fig.text(.12,.09,"About 10 units on the x-axis represents about 10.5% higher volume after adjustment.",fontsize=9,color="#51677B")
fig.text(.12,.055,f"View shows the central 98% of adjusted volumes ({int(central_volume.sum()):,} dots). The fit uses all 2,040 observations.",fontsize=9,color="#51677B")
fig.text(.12,.02,source_line,fontsize=8,color="#51677B")
save_figure(fig,"02_within_provider_adjusted")

# Figure 3: retain a fixed provider population, separate axes and explicit
# unweighted aggregation. A mean of provider medians is labeled as such.
monthly=balanced.groupby("month").agg(
    mean_visits_per_day=("visits_per_day","mean"),
    mean_provider_median_los_minutes=("median_los_minutes","mean"),
    providers=("provider_code","nunique"),
).reset_index()
monthly.to_csv(ROOT/"monthly_plot_data.csv",index=False)
fig,axes=plt.subplots(2,1,figsize=(9.6,6.8),sharex=True)
fig.subplots_adjust(top=.83,bottom=.18,left=.13,right=.97,hspace=.28)
fig.suptitle("Monthly patterns in volume and length of stay",x=.13,ha="left",y=.98,weight="bold",fontsize=17)
fig.text(.13,.91,"The same 170 providers contribute every month | Equal provider weights",fontsize=11,color="#51677B")
x=np.arange(len(monthly))
axes[0].plot(x,monthly["mean_visits_per_day"],color=BLUE,marker="o",lw=2)
axes[0].set_ylabel("Mean daily ED visits\nper provider")
axes[1].plot(x,monthly["mean_provider_median_los_minutes"],color=ORANGE,marker="o",lw=2)
axes[1].set_ylabel("Mean of provider\nmedian LOS (minutes)")
labels=pd.to_datetime(monthly["month"]).dt.strftime("%b\n%Y")
axes[1].set_xticks(x,labels)
for axis in axes:
    axis.grid(axis="y",alpha=.18)
    axis.tick_params(axis="x",length=0)
fig.text(.13,.085,"LOS is the arithmetic mean of 170 provider-level monthly medians, with equal provider weights.",fontsize=9,color="#51677B")
fig.text(.13,.05,"Daily volume is a monthly average calculated by dividing visits by calendar days.",fontsize=9,color="#51677B")
fig.text(.13,.015,source_line,fontsize=8,color="#51677B")
save_figure(fig,"03_monthly_patterns")

# Figure 4: common-unit estimates from the primary and exploratory models.
forest=models_df.iloc[1:].copy().reset_index(drop=True)
labels=["Provider effects only","Primary: provider + month effects","All available provider-months","Coverage 80-120% every month","MSitAE volume","Adjusted volume, central 98%"]
fig,ax=plt.subplots(figsize=(10.4,6.2))
fig.subplots_adjust(top=.79,bottom=.25,left=.36,right=.97)
fig.suptitle("Adjusted association and sensitivity checks",x=.06,ha="left",y=.98,weight="bold",fontsize=17)
fig.text(.06,.90,"Change in median ED length of stay for 10% higher daily visit volume",fontsize=11,color="#51677B")
fig.text(.06,.845,"Points are estimates. Lines are 95% confidence intervals clustered by provider.",fontsize=10,color="#51677B")
for i,row in forest.iterrows():
    color=BLUE if i==1 else "#758698"
    ax.errorbar(row["minutes_per_10pct_more_volume"],i,
                xerr=[[row["minutes_per_10pct_more_volume"]-row["ci95_low_minutes"]],
                      [row["ci95_high_minutes"]-row["minutes_per_10pct_more_volume"]]],
                fmt="o",color=color,capsize=4,markersize=7 if i==1 else 5,lw=2 if i==1 else 1.5)
ax.axvline(0,color="#6D7D8D",lw=1,ls="--")
ax.set_yticks(range(len(forest)),[f"{label}\n{int(row.observations):,} observations, {int(row.providers)} providers" for label,row in zip(labels,forest.itertuples())])
ax.invert_yaxis()
ax.set_xlabel("Difference in monthly median LOS (minutes)")
ax.grid(axis="x",alpha=.15)
ax.spines["left"].set_visible(False)
ax.tick_params(axis="y",length=0,pad=10)
fig.text(.06,.12,"All models include provider and month effects except the first, which includes provider effects only.",fontsize=9,color="#51677B")
fig.text(.06,.08,"The 80-120% reporting band is an exploratory analyst choice. MSitAE uses a different activity collection.",fontsize=9,color="#51677B")
fig.text(.06,.035,source_line,fontsize=8,color="#51677B")
save_figure(fig,"04_model_sensitivity")

print("Saved four PNG/PDF figure pairs and model tables.",flush=True)
