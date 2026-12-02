from pathlib import Path
import argparse
import json
import sys

parser = argparse.ArgumentParser()
parser.add_argument('--data-root', type=Path, default=Path(__file__).resolve().parent)
parser.add_argument('--output', type=Path, default=Path(__file__).resolve().parent / 'verified_results')
parser.add_argument('--deps', type=Path)
args = parser.parse_args()
if args.deps:
    sys.path.insert(0, str(args.deps.resolve()))

import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.formula.api as smf

root = args.data_root.resolve()
out = args.output.resolve()
out.mkdir(parents=True, exist_ok=True)
d = pd.read_csv(root / 'nhs_ed_analysis/NHS_ED_Provider_Month_2025_26.csv')
d['log_volume'] = np.log(d.visits_per_day)
d['log_msitae'] = np.log((d.msitae_visits / d.days_in_month).where(d.msitae_visits.gt(0)))
b = d[d.complete_12_months.eq(1)].copy()
assert len(b) == 2040 and b.provider_code.nunique() == 170
dept = pd.read_csv(root / 'nhs_ed_audit/inputs/annual_department_types.csv')
type1 = dept.loc[dept.MEASURE.eq('01 Major A&E Consultant Led') & pd.to_numeric(dept.MEASURE_VALUE, errors='coerce').gt(0), 'ORG_CODE']
rx = smf.ols('log_volume ~ C(provider_code) + C(month)', b).fit().resid
low, high = rx.quantile([.01, .99])
flags = b.loc[~rx.between(low, high)].copy()
assert len(flags) == 42
counts = flags.groupby('provider_code').size()
exclude8 = counts[counts.ge(2)].index
assert len(exclude8) == 8
coverage = b.ecds_to_msitae_pct.between(80, 120).groupby(b.provider_code).all()
positive = b.groupby('provider_code').msitae_visits.min().gt(0)
bed_matched_codes = pd.read_csv(root / 'nhs_bed_occupancy_analysis/matched_candidate_1451.csv').provider_code.unique()

specs = [
    ('Primary volume model', b, 'log_volume'),
    ('Type 1 present only, no concern-based exclusions', b[b.provider_code.isin(type1)], 'log_volume'),
    ('Type 1 present, exclude RWD and RQW', b[b.provider_code.isin(type1) & ~b.provider_code.isin(['RWD', 'RQW'])], 'log_volume'),
    ('Volume model restricted to the 121 bed-matched provider codes', b[b.provider_code.isin(bed_matched_codes)], 'log_volume'),
    ('Coverage 80-120% every month', b[b.provider_code.isin(coverage[coverage].index)], 'log_volume'),
    ('MSitAE volume, positive all 12 months', b[b.provider_code.isin(positive[positive].index)], 'log_msitae'),
    ('Exclude 8 providers with at least 2 flags', b[~b.provider_code.isin(exclude8)], 'log_volume'),
    ('All available records', d, 'log_volume'),
]
rows = []
for label, frame, exposure in specs:
    q = frame.dropna(subset=['median_los_minutes', exposure]).copy()
    formula = 'median_los_minutes ~ ' + exposure + ' + C(provider_code) + C(month)'
    f = smf.ols(formula, q).fit(cov_type='cluster', use_t=True, cov_kwds={'groups': pd.factorize(q.provider_code)[0], 'use_correction': True, 'df_correction': True})
    factor = np.log(1.1)
    estimate = float(f.params[exposure] * factor)
    se = float(f.bse[exposure] * factor)
    ci = f.conf_int().loc[exposure] * factor
    z = stats.norm.ppf(.975)
    row = dict(model=label, providers=q.provider_code.nunique(), observations=len(q), minutes_per_10pct_more_volume=estimate, ci95_low_t=float(ci.iloc[0]), ci95_high_t=float(ci.iloc[1]), p_value_t=float(f.pvalues[exposure]), ci95_low_normal=estimate-z*se, ci95_high_normal=estimate+z*se, inference_df=q.provider_code.nunique()-1, formula=formula)
    rows.append(row)
    print(json.dumps(row), flush=True)
pd.DataFrame(rows).to_csv(out / 'volume_checks_verified.csv', index=False, encoding='utf-8-sig')

saved = pd.read_csv(root / 'nhs_ed_analysis/model_results.csv')
saved_main = saved[saved.model.str.startswith('Primary:')].iloc[0]
assert np.isclose(rows[0]['minutes_per_10pct_more_volume'], saved_main.minutes_per_10pct_more_volume, atol=1e-8)
assert np.isclose(rows[0]['ci95_low_t'], saved_main.ci95_low_minutes, atol=1e-8)
assert np.isclose(rows[0]['ci95_high_t'], saved_main.ci95_high_minutes, atol=1e-8)

bed = pd.read_csv(root / 'nhs_bed_occupancy_analysis/primary_118_trusts.csv')
descriptives = []
for sample, frame in [('Volume primary', b), ('Bed primary', bed)]:
    for variable in ['visits_per_day', 'median_los_minutes', 'median_los_admitted_minutes', 'median_los_nonadmitted_minutes', 'occupancy_pp']:
        if variable not in frame:
            continue
        values = frame[variable].dropna()
        descriptives.append(dict(sample=sample, variable=variable, nonmissing_provider_months=len(values), median=values.median(), q1=values.quantile(.25), q3=values.quantile(.75)))
pd.DataFrame(descriptives).to_csv(out / 'table1_provider_month_descriptives.csv', index=False, encoding='utf-8-sig')
summary = dict(pooled_pearson=float(stats.pearsonr(b.visits_per_day, b.median_los_minutes).statistic), pooled_spearman=float(stats.spearmanr(b.visits_per_day, b.median_los_minutes).statistic), flagged_records=42, flags_outside_80_120=int((~flags.ecds_to_msitae_pct.between(80,120)).sum()), flags_with_unequal_published_counts=int(flags.ed_visits.ne(flags.msitae_visits).sum()), excluded_8_provider_codes=sorted(exclude8.tolist()), flag_cutoffs_log_volume=[float(low),float(high)], primary_saved_output_match=True)
(out / 'checks_summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
print('SUMMARY', json.dumps(summary), flush=True)
