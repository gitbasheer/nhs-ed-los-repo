"""Analyze NHS monthly bed occupancy and the admitted/non-admitted ED LOS gap.

Usage: python run_occupancy_analysis.py --input candidate.csv --output output_dir
Dependencies: numpy, pandas, scipy, statsmodels, matplotlib.
The input is a join of published provider-month aggregates, not patient data.
"""
from pathlib import Path
import argparse, json, hashlib, platform, shutil
import numpy as np
import pandas as pd
from scipy import stats
import scipy
import statsmodels
import statsmodels.formula.api as smf
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

parser=argparse.ArgumentParser()
parser.add_argument('--input',type=Path,required=True)
parser.add_argument('--output',type=Path,required=True)
args=parser.parse_args()
OUT=args.output.resolve();OUT.mkdir(parents=True,exist_ok=True)
FIG=OUT/'figures';FIG.mkdir(exist_ok=True)
d=pd.read_csv(args.input,dtype={'provider_code':str,'month':str})
assert not d.duplicated(['provider_code','month']).any()
assert d[['ga_occupancy_rate','median_los_admitted_minutes','median_los_nonadmitted_minutes','visits_per_day']].notna().all().all()
assert d.ga_occupancy_rate.between(0,1,inclusive='right').all()
assert (d.visits_per_day>0).all()
assert np.allclose(d.median_los_gap_minutes,d.median_los_admitted_minutes-d.median_los_nonadmitted_minutes)
d['occupancy_pp']=100*d.ga_occupancy_rate
d['log_volume']=np.log(d.visits_per_day)
d['log_msitae_volume']=np.log((d.msitae_visits/d.days_in_month).where(d.msitae_visits.gt(0)))
complete=d.groupby('provider_code').month.nunique().eq(12)
full=d[d.provider_code.isin(complete[complete].index)].copy()
primary=full[~full.provider_code.isin(['RWD','RQW'])].copy()
assert len(full)==1440 and full.provider_code.nunique()==120
assert len(primary)==1416 and primary.provider_code.nunique()==118
for frame in [full,primary]:assert frame.groupby('provider_code').size().eq(12).all()
plan={
 'hypothesis':'Within a provider, higher occupancy is associated with a wider admitted-minus-non-admitted median ED LOS gap.',
 'primary_sample':'118 complete-year Type 1 acute trusts after excluding RWD and RQW, identified in the earlier reporting-comparability audit, before fitting any new models.',
 'outcome':'Published admitted median ED LOS minus published non-admitted median ED LOS, minutes; not an individual patient contrast and not boarding time.',
 'exposure':'Published monthly G&A occupancy rate, expressed as percentage points; effect reported per +5 percentage points.',
 'primary_formula':'median_los_gap_minutes ~ occupancy_pp + log_volume + C(provider_code) + C(month)',
 'inference':'Equal provider-month weights; provider-clustered CRV1 standard errors; t inference with G-1 degrees of freedom; two-sided 95% CI and p value.',
 'exclusions':'No exclusion based on outcome magnitude, negative gaps, statistical significance or influence diagnostics.',
 'checks':['All 120 complete trusts','ECDS/MSitAE 80-120% every month (analyst-selected)','No volume adjustment','Use MSitAE rather than ECDS volume as control','At least 100 LOS-eligible admitted visits every month (precision sensitivity, not NHS standard)','Previous-month occupancy'],
 'unit_of_analysis':'Provider-month. Bed classification identifies trusts with Type 1 EDs; CQI outcomes retain the provider-level published department scope.',
}
(OUT/'analysis_plan.json').write_text(json.dumps(plan,indent=2),encoding='utf-8')
shutil.copyfile(args.input,OUT/'matched_candidate_1451.csv')
full.to_csv(OUT/'all_complete_120_trusts.csv',index=False,encoding='utf-8-sig')
primary.to_csv(OUT/'primary_118_trusts.csv',index=False,encoding='utf-8-sig')
d.loc[~d.provider_code.isin(complete[complete].index),['provider_code','provider_name','month']].to_csv(OUT/'incomplete_provider_available_months.csv',index=False,encoding='utf-8-sig')
full[full.provider_code.isin(['RWD','RQW'])][['provider_code','provider_name','month']].assign(reason='Prior audit reporting-comparability concern; not selected on new outcomes').to_csv(OUT/'excluded_provider_months.csv',index=False,encoding='utf-8-sig')

def fit(q,label,outcome='median_los_gap_minutes',volume='log_volume',provider=True,month=True,exposure='occupancy_pp'):
 cols=[outcome,exposure]+([volume] if volume else [])
 q=q.dropna(subset=cols).copy()
 terms=[exposure]+([volume] if volume else [])+(['C(provider_code)'] if provider else [])+(['C(month)'] if month else [])
 formula=outcome+' ~ '+' + '.join(terms)
 result=smf.ols(formula,q).fit(cov_type='cluster',use_t=True,
   cov_kwds={'groups':pd.factorize(q.provider_code)[0],'use_correction':True,'df_correction':True})
 low,high=result.conf_int().loc[exposure]
 row={'model':label,'outcome':outcome,'observations':len(q),'providers':q.provider_code.nunique(),
 'minutes_per_5pp_occupancy':float(result.params[exposure]*5),'ci95_low_minutes':float(low*5),'ci95_high_minutes':float(high*5),
 'p_value_two_sided':float(result.pvalues[exposure]),'beta_minutes_per_1pp':float(result.params[exposure]),
 'cluster_se_per_1pp':float(result.bse[exposure]),'cluster_inference_df':q.provider_code.nunique()-1,'formula':formula}
 print(json.dumps(row),flush=True)
 return row,result

models=[]
pooled,_=fit(primary,'Pooled unadjusted association',volume=None,provider=False,month=False);models.append(pooled)
baseline,_=fit(full,'All 120 complete trusts');models.append(baseline)
main,mainfit=fit(primary,'Primary: exclude prior reporting concerns');models.append(main)
stablemask=primary.ecds_to_msitae_pct.between(80,120).groupby(primary.provider_code).all()
stable=primary[primary.provider_code.isin(stablemask[stablemask].index)]
coverage,_=fit(stable,'Coverage 80-120% every month');models.append(coverage)
no_volume,_=fit(primary,'Without volume adjustment',volume=None);models.append(no_volume)
msitae,_=fit(primary,'MSitAE volume adjustment',volume='log_msitae_volume');models.append(msitae)
precisionmask=primary.groupby('provider_code').los_eligible_admitted_visits.min().ge(100)
precision=primary[primary.provider_code.isin(precisionmask[precisionmask].index)]
precision_result,_=fit(precision,'At least 100 admitted eligible visits every month');models.append(precision_result)
lagged=primary.sort_values(['provider_code','month']).copy()
lagged['previous_month_occupancy_pp']=lagged.groupby('provider_code').occupancy_pp.shift(1)
lag_result,_=fit(lagged,'Previous-month occupancy',exposure='previous_month_occupancy_pp');models.append(lag_result)
allavailable,_=fit(d,'All 1451 matched records');models.append(allavailable)
pd.DataFrame(models).to_csv(OUT/'model_results.csv',index=False,encoding='utf-8-sig')

components=[]
for label,outcome in [('Admitted median','median_los_admitted_minutes'),('Non-admitted median','median_los_nonadmitted_minutes')]:
 r,_=fit(primary,label,outcome=outcome);components.append(r)
components.append(dict(main,model='Admitted minus non-admitted gap'))
assert np.isclose(components[0]['beta_minutes_per_1pp']-components[1]['beta_minutes_per_1pp'],main['beta_minutes_per_1pp'],atol=1e-8)
pd.DataFrame(components).to_csv(OUT/'component_results.csv',index=False,encoding='utf-8-sig')

# FWL residuals for a plot that matches the complete primary model.
adj='log_volume + C(provider_code) + C(month)'
rx=smf.ols('occupancy_pp ~ '+adj,primary).fit().resid
ry=smf.ols('median_los_gap_minutes ~ '+adj,primary).fit().resid
assert np.isclose(rx@ry/(rx@rx),main['beta_minutes_per_1pp'],atol=1e-8)
residuals=primary[['provider_code','provider_name','month']].copy()
residuals['adjusted_occupancy_pp']=rx
residuals['adjusted_gap_minutes']=ry
residuals['share_adjusted_exposure_variation_pct']=100*rx**2/(rx@rx)
residuals.to_csv(OUT/'adjusted_plot_data.csv',index=False,encoding='utf-8-sig')

# Closed-form two-way demeaning gives exact OLS coefficients on these balanced
# panels. Verify against the full dummy regression, then use it for leave-one-
# provider-out diagnostics, without selecting a new primary sample.
def demean(q,cols):
 return q[cols]-q.groupby('provider_code')[cols].transform('mean')-q.groupby('month')[cols].transform('mean')+q[cols].mean()

def fast_beta(q):
 z=demean(q,['occupancy_pp','log_volume','median_los_gap_minutes'])
 X=z[['occupancy_pp','log_volume']].to_numpy();Y=z.median_los_gap_minutes.to_numpy()
 return np.linalg.lstsq(X,Y,rcond=None)[0][0]*5

assert np.isclose(fast_beta(primary),main['minutes_per_5pp_occupancy'],atol=1e-8)
loo=[]
for code in sorted(primary.provider_code.unique()):
 loo.append({'omitted_provider':code,'minutes_per_5pp_occupancy':fast_beta(primary[primary.provider_code.ne(code)])})
pd.DataFrame(loo).to_csv(OUT/'leave_one_provider_out_estimates.csv',index=False,encoding='utf-8-sig')
variation=residuals.groupby(['provider_code','provider_name']).share_adjusted_exposure_variation_pct.sum().sort_values(ascending=False)
variation.to_csv(OUT/'provider_exposure_variation_shares.csv',encoding='utf-8-sig')

month=primary.groupby('month').agg(occupancy_pct=('occupancy_pp','mean'),admitted_median_minutes=('median_los_admitted_minutes','mean'),nonadmitted_median_minutes=('median_los_nonadmitted_minutes','mean'),gap_minutes=('median_los_gap_minutes','mean'),providers=('provider_code','nunique'))
month.to_csv(OUT/'monthly_descriptives.csv',encoding='utf-8-sig')
description=primary[['occupancy_pp','median_los_gap_minutes','median_los_admitted_minutes','median_los_nonadmitted_minutes','los_eligible_admitted_visits','ecds_to_msitae_pct']].describe()
description.to_csv(OUT/'descriptive_statistics.csv',encoding='utf-8-sig')
within_sd=primary.groupby('provider_code').occupancy_pp.std()
summary={
 'analysis_date':'2026-11-30','primary_observations':len(primary),'primary_providers':118,
 'source_observations':len(d),'source_providers':121,'complete_observations':len(full),'complete_providers':120,
 'excluded_prior_concern_providers':['RWD','RQW'],
 'pooled_pearson':float(stats.pearsonr(primary.occupancy_pp,primary.median_los_gap_minutes).statistic),
 'pooled_spearman':float(stats.spearmanr(primary.occupancy_pp,primary.median_los_gap_minutes).statistic),
 'adjusted_partial_pearson':float(stats.pearsonr(rx,ry).statistic),
 'exposure_support':{'minimum_pct':float(primary.occupancy_pp.min()),'maximum_pct':float(primary.occupancy_pp.max()),'mean_pct':float(primary.occupancy_pp.mean()),'median_within_provider_monthly_sd_pp':float(within_sd.median())},
 'negative_gap_records':int(primary.median_los_gap_minutes.lt(0).sum()),
 'admitted_eligible_below_100_records':int(primary.los_eligible_admitted_visits.lt(100).sum()),
 'all_figure2_observations_shown':len(residuals),
 'largest_provider_exposure_variation_share_pct':float(variation.iloc[0]),'largest_variation_provider':variation.index[0][0],
 'leave_one_provider_out_range_minutes_per_5pp':[float(min(r['minutes_per_5pp_occupancy'] for r in loo)),float(max(r['minutes_per_5pp_occupancy'] for r in loo))],
 'primary_model':main,'component_models':components,'sensitivity_models':models[1:],
 'input_sha256':hashlib.sha256(args.input.read_bytes()).hexdigest(),
 'versions':{'python':platform.python_version(),'numpy':np.__version__,'pandas':pd.__version__,'scipy':scipy.__version__,'statsmodels':statsmodels.__version__,'matplotlib':matplotlib.__version__},
 'interpretation_cautions':['Ecological monthly association, not a causal patient-level effect.','Difference between two published group medians, not a median of individual differences or measured boarding duration.','Trust and month effects do not control for time-varying case mix, staffing or reverse causation.','Beds and ED outcomes have different coverage; matching keys do not establish equal clinical populations.','Only one year; provider-averaged effects may differ from patient-weighted effects.']
}
(OUT/'analysis_summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
print('SUMMARY',json.dumps({k:v for k,v in summary.items() if k not in ['component_models','sensitivity_models','interpretation_cautions']}),flush=True)

plt.rcParams.update({'font.family':'Arial','font.size':11,'axes.labelsize':11,'axes.titlesize':11,'xtick.labelsize':11,'ytick.labelsize':11,'legend.fontsize':11,'text.color':'black','axes.labelcolor':'black','xtick.color':'black','ytick.color':'black','axes.edgecolor':'black','axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42})
def save(fig,stem):
 fig.savefig(FIG/(stem+'.png'),dpi=300,facecolor='white')
 fig.savefig(FIG/(stem+'.pdf'),facecolor='white')
 plt.close(fig)

fig,ax=plt.subplots(figsize=(7.1,3.25))
fig.subplots_adjust(left=.16,right=.98,bottom=.24,top=.96)
ax.scatter(primary.occupancy_pp,primary.median_los_gap_minutes,s=8,c='black',alpha=.18,linewidths=0,rasterized=True)
line=np.linspace(primary.occupancy_pp.min(),primary.occupancy_pp.max(),150)
raw_beta=np.polyfit(primary.occupancy_pp,primary.median_los_gap_minutes,1)
ax.plot(line,np.polyval(raw_beta,line),color='black',lw=1.4)
ax.set_xlabel('Monthly G&A bed occupancy (%)')
ax.set_ylabel('Admitted minus non-admitted\nmedian ED stay (minutes)')
ax.axhline(0,c='black',lw=.6,ls=':')
save(fig,'01_pooled_occupancy_gap')

fig,ax=plt.subplots(figsize=(7.1,3.25))
fig.subplots_adjust(left=.16,right=.98,bottom=.24,top=.96)
ax.scatter(rx,ry,s=8,c='black',alpha=.16,linewidths=0,rasterized=True)
line=np.linspace(rx.min(),rx.max(),150)
low,high=mainfit.conf_int().loc['occupancy_pp']
band=np.stack([line*low,line*high])
ax.fill_between(line,band.min(axis=0),band.max(axis=0),color='black',alpha=.1)
ax.plot(line,line*main['beta_minutes_per_1pp'],c='black',lw=1.5)
ax.axhline(0,c='black',lw=.6,ls=':');ax.axvline(0,c='black',lw=.6,ls=':')
ax.set_xlabel('Adjusted occupancy (percentage points)')
ax.set_ylabel('Adjusted ED stay gap\n(minutes)')
save(fig,'02_adjusted_occupancy_gap')

fig,ax=plt.subplots(figsize=(7.1,2.6))
fig.subplots_adjust(left=.4,right=.98,bottom=.27,top=.95)
for y,row in zip([2,1,0],components):
 v=row['minutes_per_5pp_occupancy'];lo=row['ci95_low_minutes'];hi=row['ci95_high_minutes']
 ax.errorbar(v,y,xerr=[[v-lo],[hi-v]],fmt='o',color='black',capsize=3,markersize=4)
ax.set_yticks([2,1,0],['Admitted median','Non-admitted median','Difference between medians'])
ax.set_ylim(-.5,2.5);ax.axvline(0,c='black',lw=.8,ls=':');ax.spines['left'].set_visible(False);ax.tick_params(axis='y',length=0)
ax.set_xlabel('Minutes per +5 percentage points occupancy')
save(fig,'03_admitted_nonadmitted_components')

selected=[baseline,main,coverage,no_volume,msitae,precision_result,lag_result]
labels=['All 120 trusts','Primary 118 trusts','Coverage 80-120%','No volume adjustment','MSitAE volume control','Admitted count >=100','Previous-month occupancy']
fig,ax=plt.subplots(figsize=(7.1,3.8))
fig.subplots_adjust(left=.4,right=.98,bottom=.19,top=.97)
y=np.arange(len(selected))[::-1]
for yy,row in zip(y,selected):
 v=row['minutes_per_5pp_occupancy'];lo=row['ci95_low_minutes'];hi=row['ci95_high_minutes']
 ax.errorbar(v,yy,xerr=[[v-lo],[hi-v]],fmt='o',color='black',capsize=3,markersize=4)
ax.set_yticks(y,labels);ax.set_ylim(-.5,len(selected)-.5)
ax.axvline(0,c='black',lw=.8,ls=':');ax.spines['left'].set_visible(False);ax.tick_params(axis='y',length=0)
ax.set_xlabel('Minutes per +5 percentage points occupancy')
save(fig,'04_sensitivity_checks')

print('Saved four PNG/PDF figure pairs.',flush=True)
