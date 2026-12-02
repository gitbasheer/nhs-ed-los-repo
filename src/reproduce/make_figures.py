"""make_figures.py - rebuild the five Results-slide figures (deck slides 11-14) from code.

Reads only the rerun tables in a run_all.sh run folder, so every plotted
number comes from the same run that compare.py checked against the deck and report.

Usage:  python src/reproduce/make_figures.py --run out/run_<timestamp>
Writes: <run>/deck_figures/*.png (300 dpi) and *.svg, figure_captions.txt and
        figure_manifest.json (SHA-256, source file + row, and plotted values for each figure).

Figure file names match the PNGs currently in the deck, so a reviewer can compare
them side by side. Nothing in the deck is changed by this script.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")                      # headless: no window needed
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager
from matplotlib.lines import Line2D
from scipy import stats

# --- Shared style (sampled from the deck: highlight red #B31B1B, near-black #2D2E2D) ---
RED, INK, GREY = "#B31B1B", "#2D2E2D", "#9A9A9A"
# Arial as in the deck; matplotlib's bundled DejaVu Sans where Arial is not installed (no findfont warnings).
HAS_ARIAL = any(f.name == "Arial" for f in font_manager.fontManager.ttflist)
plt.rcParams.update({
    "font.family": ["Arial", "DejaVu Sans"] if HAS_ARIAL else ["DejaVu Sans"],
    "font.size": 15, "axes.labelsize": 15, "xtick.labelsize": 15, "ytick.labelsize": 15,
    "legend.fontsize": 15, "text.color": INK, "axes.labelcolor": INK,
    "xtick.color": INK, "ytick.color": INK, "axes.edgecolor": INK,
    "axes.spines.top": False, "axes.spines.right": False,
    "svg.hashsalt": "hinf5004",                # stable SVG ids between runs
    "savefig.facecolor": "white",
})
LN_1_1 = math.log(1.1)                     # log-volume coefficient x ln(1.1) = minutes per 10% more volume


def one_row(df, model):
    """Return the single result row for a named model (fails loudly if missing or duplicated)."""
    rows = df[df["model"] == model]
    assert len(rows) == 1, f"expected one row for {model!r}, found {len(rows)}"
    return rows.iloc[0]


def forest(ax, rows, labels, value, low, high, highlight):
    """Horizontal forest plot, top row first; the highlighted row (and its label) in red."""
    y = np.arange(len(rows))[::-1]
    for yy, row, label in zip(y, rows, labels):
        colour = RED if label == highlight else INK
        v, lo, hi = row[value], row[low], row[high]
        ax.errorbar(v, yy, xerr=[[v - lo], [hi - v]], fmt="o", color=colour, ecolor=colour,
                    elinewidth=2, capsize=5, markersize=8)
    ax.set_yticks(y, labels)
    for tick, label in zip(ax.get_yticklabels(), labels):
        tick.set_color(RED if label == highlight else INK)
    ax.set_ylim(-0.5, len(rows) - 0.5)
    ax.axvline(0, color=INK, lw=1, ls=":")
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)


def residual_panel(ax, x, y, slope, slope_low, slope_high, central=None, bins=False):
    """FWL residual scatter with the fixed-effects slope and its 95% CI band through the origin."""
    shown = central if central is not None else np.ones(len(x), bool)
    ax.scatter(x[shown], y[shown], s=10, color=GREY, alpha=0.3, linewidths=0, rasterized=True)
    handles = []
    if bins:  # ten equal-count bins of ALL points (as in Ella's Figure 2), so outer bins can sit near the axis edges
        b = pd.DataFrame({"x": x, "y": y})
        b["bin"] = pd.qcut(b["x"], q=10, duplicates="drop")
        m = b.groupby("bin", observed=True)[["x", "y"]].mean()
        ax.scatter(m["x"], m["y"], s=90, color=INK, edgecolor="white", linewidth=1.2, zorder=4)
        handles.append(Line2D([], [], marker="o", ls="", color=INK, markersize=9, label="Bin means"))
    lo_x, hi_x = (x[shown].min(), x[shown].max())
    line = np.linspace(lo_x, hi_x, 200)
    band = np.stack([slope_low * line, slope_high * line])
    ax.fill_between(line, band.min(axis=0), band.max(axis=0), color=RED, alpha=0.15, linewidth=0)
    ax.plot(line, slope * line, color=RED, lw=2.5)
    handles.append(Line2D([], [], color=RED, lw=2.5, label="Fit, 95% CI band"))
    ax.axvline(0, color=INK, lw=1, ls=":")
    ax.legend(handles=handles, frameon=False, loc="lower center", ncol=len(handles),
              handlelength=1.5, columnspacing=1.2)
    return int(shown.sum())


def save(fig, out, stem):
    """Save PNG (slides) and SVG (report), close, and return the PNG's SHA-256."""
    png = out / f"{stem}.png"
    fig.savefig(png, dpi=300, bbox_inches="tight", metadata={"Software": None})
    fig.savefig(out / f"{stem}.svg", bbox_inches="tight", metadata={"Date": None})
    plt.close(fig)
    return hashlib.sha256(png.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", type=Path, required=True, help="run_all.sh output folder")
    run = p.parse_args().run.resolve()
    pkg = run / "pkg"
    out = run / "deck_figures"
    out.mkdir(exist_ok=True)

    # --- Load the rerun tables (paths relative to the run folder) ---
    src = {
        "volume_checks": "pkg/verified_results/volume_checks_verified.csv",
        "volume_resid": "pkg/nhs_ed_analysis/adjusted_plot_data.csv",
        "bed_models": "pkg/nhs_bed_occupancy_analysis/model_results.csv",
        "bed_components": "pkg/nhs_bed_occupancy_analysis/component_results.csv",
        "bed_resid": "pkg/nhs_bed_occupancy_analysis/adjusted_plot_data.csv",
    }
    t = {k: pd.read_csv(run / v, encoding="utf-8-sig") for k, v in src.items()}
    manifest, captions = [], []

    def record(stem, sha, slide, sources, values, caption, alt):
        """Keep each figure's provenance next to its hash (course pattern: Oct14 nb cell 38)."""
        manifest.append({"file": f"{stem}.png", "sha256": sha, "deck_slide": slide,
                         "sources": sources, "plotted_values": values})
        captions.append(f"{stem}.png (deck slide {slide})\nCaption: {caption}\nAlt text: {alt}\n")

    # --- Slide 11: within-provider volume vs LOS (primary volume model) ---
    prim = one_row(t["volume_checks"], "Primary volume model")
    x = t["volume_resid"]["adjusted_log_volume_x100"].to_numpy()
    y = t["volume_resid"]["adjusted_median_los_minutes"].to_numpy()
    assert len(x) == prim["observations"] == 2040
    # Per x100 unit of log volume: coefficient = minutes per 10% / ln(1.1) / 100.
    per = lambda m: m / LN_1_1 / 100
    q1, q99 = np.quantile(x, [0.01, 0.99])
    central = (x >= q1) & (x <= q99)
    fig, ax = plt.subplots(figsize=(6.6, 4.2))
    n_shown = residual_panel(ax, x, y, per(prim["minutes_per_10pct_more_volume"]),
                             per(prim["ci95_low_t"]), per(prim["ci95_high_t"]), central=central, bins=True)
    ax.set_xlim(q1, q99)
    ax.set_xticks([-20, 0, 20])                                  # deck slide 11 tick marks
    ax.set_xlabel("Adjusted deviation in log daily\nvisit volume (x100)", loc="right")
    ax.set_ylabel("Adjusted deviation in\nmedian LOS (minutes)")
    sha = save(fig, out, "Figure2_volume_within_provider")
    record("Figure2_volume_within_provider", sha, 11,
           [src["volume_resid"], f"{src['volume_checks']} row 'Primary volume model'"],
           {"estimate_per_10pct": prim["minutes_per_10pct_more_volume"], "ci95_t": [prim["ci95_low_t"], prim["ci95_high_t"]],
            "observations_in_model": int(prim["observations"]), "points_shown": n_shown},
           f"Within-provider association between monthly daily attendance and median A&E length of stay, "
           f"170 NHS England providers, April 2025 to March 2026 (2,040 provider-months). Axes show deviations after removing "
           f"provider and calendar-month effects. Line: fixed-effects estimate, {prim['minutes_per_10pct_more_volume']:.2f} min per 10% "
           f"higher attendance (95% CI {prim['ci95_low_t']:.2f} to {prim['ci95_high_t']:.2f}; provider-clustered, t with 169 df). "
           f"Plot shows the central 98% of points ({n_shown:,}); the model uses all 2,040. Association only.",
           "Scatter of grey points centered on zero with ten black bin means lying on a flat red line; "
           "the red confidence band is narrow and horizontal, showing no clear relationship between busier months and longer stays.")

    # --- Slide 12: within-provider occupancy vs admitted minus non-admitted gap ---
    bed = one_row(t["bed_models"], "Primary: exclude prior reporting concerns")
    df_bed = int(bed["cluster_inference_df"])
    tcrit = stats.t.ppf(0.975, df_bed)
    b, se = bed["beta_minutes_per_1pp"], bed["cluster_se_per_1pp"]
    assert math.isclose(5 * (b - tcrit * se), bed["ci95_low_minutes"], rel_tol=1e-9)   # band = reported CI
    bx = t["bed_resid"]["adjusted_occupancy_pp"].to_numpy()
    by = t["bed_resid"]["adjusted_gap_minutes"].to_numpy()
    assert len(bx) == bed["observations"] == 1416
    fig, ax = plt.subplots(figsize=(6.6, 4.2))
    residual_panel(ax, bx, by, b, b - tcrit * se, b + tcrit * se)
    ax.set_xticks([-5, 0, 5]); ax.set_yticks([-500, 0, 500])   # deck slide 12 tick marks
    ax.set_xlabel("Adjusted occupancy (percentage points)")
    ax.set_ylabel("Adjusted A&E stay gap\n(minutes)")
    sha = save(fig, out, "Figure6_occupancy_gap_within_provider")
    record("Figure6_occupancy_gap_within_provider", sha, 12,
           [src["bed_resid"], f"{src['bed_models']} row 'Primary: exclude prior reporting concerns'"],
           {"estimate_per_5pp": bed["minutes_per_5pp_occupancy"], "ci95": [bed["ci95_low_minutes"], bed["ci95_high_minutes"]],
            "slope_per_1pp": b, "points_shown": int(len(bx))},
           f"Within-provider association between general and acute bed occupancy and the admitted minus non-admitted median "
           f"A&E stay gap, 118 trusts (1,416 provider-months). Axes show deviations after removing provider and calendar-month "
           f"effects and log daily attendance. Line: {bed['minutes_per_5pp_occupancy']:.1f} min per 5 percentage points "
           f"(95% CI {bed['ci95_low_minutes']:.1f} to {bed['ci95_high_minutes']:.1f}); axis is per 1 point. All points shown. "
           f"Exploratory association, not a measure of boarding.",
           "Grey scatter of 1,416 points with a red upward-sloping line and a red confidence band that widens away from zero, "
           "showing wider stay gaps in months with higher occupancy.")

    # --- Slide 13: admitted, non-admitted and gap components ---
    comp_models = ["Admitted median", "Non-admitted median", "Admitted minus non-admitted gap"]
    comp = [one_row(t["bed_components"], m) for m in comp_models]
    labels = ["Admitted median", "Non-admitted median", "Difference between medians"]
    fig, ax = plt.subplots(figsize=(6.6, 3.4))
    forest(ax, comp, labels, "minutes_per_5pp_occupancy", "ci95_low_minutes", "ci95_high_minutes",
           highlight="Difference between medians")
    ax.set_xticks([0, 20, 40])                                  # deck slide 13 tick marks
    ax.set_xlabel("Minutes per +5 pp occupancy")
    sha = save(fig, out, "Figure7_admitted_vs_nonadmitted")
    record("Figure7_admitted_vs_nonadmitted", sha, 13,
           [f"{src['bed_components']} rows {comp_models}"],
           {lab: [r["minutes_per_5pp_occupancy"], r["ci95_low_minutes"], r["ci95_high_minutes"]] for lab, r in zip(labels, comp)},
           "Change in median A&E stay per 5 percentage points higher bed occupancy, from separate fixed-effects models on the "
           "same 1,416 provider-months: admitted median, non-admitted median, and their difference (red). Points are estimates; "
           "bars are provider-clustered 95% CIs.",
           "Three horizontal confidence intervals: admitted around 32 minutes with a wide interval, non-admitted around 6 minutes "
           "with a narrow interval, and the red difference around 26 minutes with a wide interval that stays above zero.")

    # --- Slide 14 left: six volume models ---
    vol_models = ["Primary volume model", "Volume model restricted to the 121 bed-matched provider codes",
                  "Coverage 80-120% every month", "MSitAE volume, positive all 12 months",
                  "Exclude 8 providers with at least 2 flags", "All available records"]
    vol_labels = ["Primary model", "121 bed-linkable", "Coverage 80–120%", "MSitAE volume", "Exclude 8 flagged", "All records"]
    vol = [one_row(t["volume_checks"], m) for m in vol_models]
    fig, ax = plt.subplots(figsize=(5.2, 3.9))
    forest(ax, vol, vol_labels, "minutes_per_10pct_more_volume", "ci95_low_t", "ci95_high_t", highlight="Primary model")
    ax.set_xticks([-8, -4, 0, 4])
    ax.set_xlabel("Minutes per 10%\nhigher attendance", loc="right")
    sha = save(fig, out, "Figure4_volume_sensitivity_RESULTS_TEXT_models")
    record("Figure4_volume_sensitivity_RESULTS_TEXT_models", sha, 14,
           [f"{src['volume_checks']} rows {vol_models}"],
           {lab: [r["minutes_per_10pct_more_volume"], r["ci95_low_t"], r["ci95_high_t"], int(r["providers"])] for lab, r in zip(vol_labels, vol)},
           "Minutes of median A&E stay per 10% higher daily attendance in the primary model (red) and five alternative samples "
           "or volume measures (109 to 177 providers). Points are fixed-effects estimates; bars are provider-clustered 95% CIs "
           "(t with G-1 df). Every interval includes zero.",
           "Six horizontal confidence intervals all crossing the dotted zero line; estimates range from about -3.7 to 1.0 minutes.")

    # --- Slide 14 right: seven occupancy models ---
    occ_models = ["All 120 complete trusts", "Primary: exclude prior reporting concerns", "Coverage 80-120% every month",
                  "Without volume adjustment", "MSitAE volume adjustment",
                  "At least 100 admitted eligible visits every month", "Previous-month occupancy"]
    occ_labels = ["All 120 trusts", "Primary 118 trusts", "Coverage 80–120%", "No volume adjustment",
                  "MSitAE volume control", "Admitted count >=100", "Previous-month occupancy"]
    occ = [one_row(t["bed_models"], m) for m in occ_models]
    fig, ax = plt.subplots(figsize=(6.6, 3.9))
    forest(ax, occ, occ_labels, "minutes_per_5pp_occupancy", "ci95_low_minutes", "ci95_high_minutes",
           highlight="Primary 118 trusts")
    ax.set_xticks([0, 25, 50])
    ax.set_xlabel("Minutes per +5 pp occupancy", loc="right")
    sha = save(fig, out, "Figure8_occupancy_sensitivity")
    record("Figure8_occupancy_sensitivity", sha, 14,
           [f"{src['bed_models']} rows {occ_models}"],
           {lab: [r["minutes_per_5pp_occupancy"], r["ci95_low_minutes"], r["ci95_high_minutes"], int(r["providers"])] for lab, r in zip(occ_labels, occ)},
           "Admitted minus non-admitted median A&E stay gap per 5 percentage points higher occupancy: primary model (red) and six "
           "sensitivity analyses. The 80-120% coverage rule is an analyst-selected sensitivity rule, not an NHS standard. Points "
           "are estimates; bars are provider-clustered 95% CIs.",
           "Seven horizontal confidence intervals; most center near 23 to 28 minutes and stay above zero, while the coverage "
           "rule (about 15) and previous-month occupancy (about 5) intervals cross zero.")

    # --- Provenance files ---
    (out / "figure_manifest.json").write_text(json.dumps(
        {"run": run.name, "script": "src/reproduce/make_figures.py", "figures": manifest}, indent=2, default=float), encoding="utf-8")
    (out / "figure_captions.txt").write_text("\n".join(captions), encoding="utf-8")
    # Course check (Oct14 nb cell 38): reload every PNG and confirm it matches its manifest hash.
    for item in manifest:
        assert hashlib.sha256((out / item["file"]).read_bytes()).hexdigest() == item["sha256"]
    print(f"Saved {len(manifest)} deck figures, captions and manifest to {out}")


if __name__ == "__main__":
    main()
