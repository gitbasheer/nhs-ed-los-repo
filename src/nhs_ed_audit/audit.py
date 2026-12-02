"""Reproduce the 42-record audit. Run from any directory with Python 3.10+.

Dependencies: numpy, pandas, scipy, statsmodels, matplotlib.
All exclusions are sensitivity analyses, not corrections to NHS source data.
"""
from pathlib import Path
import json
import hashlib
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
FIG = ROOT / 'figures'
FIG.mkdir(exist_ok=True)
d = pd.read_csv(ROOT/'inputs/provider_month.csv', dtype={'provider_code':str})
b = d[d.complete_12_months.eq(1)].copy()
b['log_volume'] = np.log(b.visits_per_day)
b['log_msitae'] = np.log((b.msitae_visits/b.days_in_month).where(b.msitae_visits.gt(0)))
raw = pd.read_csv(ROOT/'inputs/AE2526_CQI_Open_Data_AR.csv', dtype=str).fillna('')
dept = pd.read_csv(ROOT/'inputs/annual_department_types.csv',dtype=str)
rx = smf.ols('log_volume ~ C(provider_code) + C(month)',b).fit().resid
b['adjusted_log_volume_x100'] = rx*100
b['exposure_variation_share_pct'] = rx**2/(rx**2).sum()*100
lo,hi = rx.quantile([.01,.99])
b['extreme_flag'] = ~rx.between(lo,hi)
flags = b[b.extreme_flag].copy()
assert len(flags)==42 and flags.provider_code.nunique()==11

# Each value is checked against the published source, not a separately derived file.
mapping={'ed_visits':'AEQI011','msitae_visits':'AEQI012',
 'ecds_to_msitae_pct':'AEQI013','median_los_minutes':'AEQI051',
 'p95_los_minutes':'AEQI052','los_eligible_visits':'AEQI057'}
checks=[]
for _,r in flags.iterrows():
 for field,measure in mapping.items():
  source=raw[(raw.ORG_CODE.eq(r.provider_code)) & (raw.ATTENDANCE_MONTH.eq(r.month)) & (raw.MEASURE_ID.eq(measure))]
  assert len(source)==1
  s=source.iloc[0]
  value=float(s.MEASURE_VALUE) if s.MEASURE_VALUE and s.SUPPRESSION!='Y' else np.nan
  matched=bool((pd.isna(value) and pd.isna(r[field])) or np.isclose(value,r[field],equal_nan=True))
  checks.append(dict(provider_code=r.provider_code,month=r.month,field=field,measure_id=measure,
                     source_value=s.MEASURE_VALUE,suppression=s.SUPPRESSION,prepared_value=r[field],matches=matched))
assert all(c['matches'] for c in checks)
pd.DataFrame(checks).to_csv(ROOT/'source_reconciliation_252_checks.csv',index=False,encoding='utf-8-sig')

# Categories describe the evidence for the provider's time series, not proof that
# every flagged observation from that provider is erroneous.
reviews={
 'AGQ':('large_change_no_comparator','NEMS: ECDS ranges from 40 to 5,520 visits (138-fold). MSitAE is reported as zero throughout; no usable independent count comparator. A reporting/service-scope break is possible but not confirmed.','Exclude entire provider in concern-based sensitivity; do not label values as confirmed errors.'),
 'AD903':('large_change_no_comparator','ECDS falls from 7,285 in October to 605 in December, then returns to 7,835 in March. MSitAE reported zero throughout. Generic provider name cannot establish a particular physical site. Cause not confirmed.','Exclude entire provider in concern-based sensitivity.'),
 'RWD':('cross_source_scope_concern','ECDS/MSitAE about 68-69% in April-June, about 99% in July. The opposite change occurs at RY5 while their combined count remains stable. Consistent with attribution/scope change; no definitive correction notice located.','Exclude RWD and RY5 together in sensitivity. Never combine their published medians.'),
 'RY5':('cross_source_scope_concern','ECDS/MSitAE about 169-170% in April-June, about 97% in July. Opposite to RWD; combined totals almost cancel the break. Attribution/scope explanation remains an inference.','Exclude RWD and RY5 together in sensitivity.'),
 'RQW':('cross_source_scope_concern','ECDS declines from 9,470 in April to 5,300 in January; MSitAE rises from 10,025 to 11,988. Coverage changes from 94.46% to 44.21%. Strong time-varying reporting-comparability concern; exact cause unconfirmed.','Exclude whole provider in concern-based sensitivity. A supplementary UTC quality notice is contextual only.'),
 'AQN04':('cross_source_scope_concern','ECDS falls from 3,485 in April to 1,415 in March while MSitAE falls only from 3,309 to 3,122. Coverage changes from 105.32% to 45.32%. March especially raises comparability concerns.','Exclude whole provider in concern-based sensitivity; supplementary May/June UTC quality notice does not prove these annual CQI observations are wrong.'),
 '8J094':('mixed_corroboration','MSitAE also declines early in the year and recovers later, supporting part of the volume pattern. But ECDS/MSitAE changes from about 151-167% in April-June to about 88-99% later; comparability remains imperfect.','Retain with caution; include as an additional reporting-concern exclusion in sensitivity.'),
 'RBS':('cross_source_supported','August ECDS 4,310 and MSitAE 4,303 agree within 0.2%; both sources show the trough. No evidence that this flagged count is a reporting error.','Retain. Do not remove simply for being extreme.'),
 'RYY':('cross_source_supported','June-July decline is present in both sources: ECDS 9,150 to 6,460; MSitAE 9,813 to 6,715. ECDS-specific underreporting does not explain it. Real activity or service scope could change.','Retain with a scope caveat; two-source agreement does not rule out shared reporting changes.'),
 'DX802':('no_comparator_unresolved','ECDS ranges 1,235-2,415; MSitAE is reported zero throughout. Variation alone cannot distinguish real service activity from reporting changes.','Retain with uncertainty; exclude in all-11-provider stress test only.'),
 'NX1':('no_comparator_unresolved','August ECDS 315 is the annual minimum, versus 395 in July and 405 in September. MSitAE reported zero throughout. No demonstrated data error.','Retain with uncertainty; exclude in all-11-provider stress test only.'),
}
review=[]
for code,(category,evidence,action) in reviews.items():
 q=b[b.provider_code.eq(code)].sort_values('month')
 t=dept[dept.ORG_CODE.eq(code)]
 review.append(dict(provider_code=code,provider_name=q.provider_name.iloc[0],flagged_records=int(q.extreme_flag.sum()),
  category=category,evidence=evidence,recommended_action=action,
  all_months_exposure_variation_share_pct=q.exposure_variation_share_pct.sum(),
  flagged_exposure_variation_share_pct=q.loc[q.extreme_flag,'exposure_variation_share_pct'].sum(),
  min_ecds_visits=q.ed_visits.min(),max_ecds_visits=q.ed_visits.max(),
  positive_msitae_months=int(q.msitae_visits.gt(0).sum()),
  annual_department_types='; '.join(t.MEASURE.tolist()),
  confirmed_error=False))
review=pd.DataFrame(review).sort_values('flagged_exposure_variation_share_pct',ascending=False)
review.to_csv(ROOT/'provider_review_11.csv',index=False,encoding='utf-8-sig')
flags=flags.merge(review[['provider_code','category','evidence','recommended_action']],on='provider_code')
flags['source_values_match']=True
flags['los_eligible_share_pct']=100*flags.los_eligible_visits/flags.ed_visits
flags.sort_values(['provider_code','month']).to_csv(ROOT/'extreme_records_42_audited.csv',index=False,encoding='utf-8-sig')
timeline=b[b.provider_code.isin(reviews)].merge(review[['provider_code','category']],on='provider_code')
timeline.sort_values(['provider_code','month']).to_csv(ROOT/'flagged_providers_all_132_months.csv',index=False,encoding='utf-8-sig')
pair=b[b.provider_code.isin(['RWD','RY5'])].groupby('month')[['ed_visits','msitae_visits']].sum()
pair['ecds_to_msitae_pct']=100*pair.ed_visits/pair.msitae_visits
pair.to_csv(ROOT/'lincolnshire_combined_counts_only.csv',encoding='utf-8-sig')

def model(q,label,x='log_volume'):
 f=smf.ols('median_los_minutes ~ '+x+' + C(provider_code) + C(month)',q).fit(
   cov_type='cluster',use_t=True,cov_kwds={'groups':pd.factorize(q.provider_code)[0],'use_correction':True,'df_correction':True})
 low,high=f.conf_int().loc[x]*np.log(1.1)
 return dict(model=label,providers=q.provider_code.nunique(),observations=len(q),exposure=x,
  minutes_per_10pct_more_volume=f.params[x]*np.log(1.1),ci95_low_minutes=low,ci95_high_minutes=high,p_value=f.pvalues[x])

concern6=['AGQ','AD903','RWD','RY5','RQW','AQN04']
concern7=concern6+['8J094']
positive=b.groupby('provider_code').msitae_visits.min().gt(0)
stable=b.ecds_to_msitae_pct.between(80,120).groupby(b.provider_code).all()
major=dept[(dept.MEASURE.eq('01 Major A&E Consultant Led')) & pd.to_numeric(dept.MEASURE_VALUE,errors='coerce').gt(0)].ORG_CODE
specs=[(b,'All 170 providers','log_volume'),
 (b[~b.provider_code.eq('AGQ')],'Exclude NEMS','log_volume'),
 (b[~b.provider_code.isin(['AGQ','AD903'])],'Exclude 2 unexplained large-change providers','log_volume'),
 (b[~b.provider_code.isin(concern6)],'Exclude 6 providers with strongest concerns','log_volume'),
 (b[~b.provider_code.isin(concern7)],'Exclude 7 providers including mixed coverage','log_volume'),
 (b[~b.provider_code.isin(reviews)],'Stress test: exclude all 11 flagged providers','log_volume'),
 (b[b.provider_code.isin(positive[positive].index)],'Use MSitAE volume (positive all 12 months)','log_msitae'),
 (b[b.provider_code.isin(stable[stable].index)],'Coverage 80-120% in every month','log_volume'),
 (b[b.provider_code.isin(major) & ~b.provider_code.isin(concern7)],'Type 1 present; exclude 7 concern providers','log_volume')]
results=[]
for q,label,x in specs:
 row=model(q,label,x)
 results.append(row)
 print(json.dumps(row),flush=True)
results=pd.DataFrame(results)
results.to_csv(ROOT/'audit_sensitivity_models.csv',index=False,encoding='utf-8-sig')
clean=b[~b.provider_code.isin(concern7)][d.columns]
clean.to_csv(ROOT/'project_candidate_excluding_7_providers.csv',index=False,encoding='utf-8-sig')
stable_data=b[b.provider_code.isin(stable[stable].index)][d.columns]
stable_data.to_csv(ROOT/'project_candidate_coverage_80_120.csv',index=False,encoding='utf-8-sig')
summary=dict(flagged_records=len(flags),flagged_providers=11,source_checks=len(checks),source_mismatches=0,
 extreme_flag_rule='Outside the 1st/99th percentiles of provider/month-adjusted log daily ECDS volume; not a data-error rule.',
 cutoffs_log_volume_x100=[lo*100,hi*100],flagged_exposure_variation_share_pct=float(flags.exposure_variation_share_pct.sum()),
 category_counts=flags.category.value_counts().to_dict(),confirmed_errors=0,
 interpretation='No copying/transformation errors found. Several series have substantial reporting/scope concerns. No record-specific official correction was located; confirmed_errors=0 does not mean all records are valid.',
 raw_source_sha256=hashlib.sha256((ROOT/'inputs/AE2526_CQI_Open_Data_AR.csv').read_bytes()).hexdigest(),
 input_sha256=hashlib.sha256((ROOT/'inputs/provider_month.csv').read_bytes()).hexdigest(),
 sensitivity_results=results.to_dict('records'))
(ROOT/'audit_summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')

plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42})
BLUE,ORANGE='#2166A5','#D46C30'
months=sorted(b.month.unique()); xx=np.arange(12)
labels=['Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec','Jan','Feb','Mar']
def save(fig,name):
 fig.savefig(FIG/(name+'.png'),dpi=250,bbox_inches='tight')
 fig.savefig(FIG/(name+'.pdf'),bbox_inches='tight')
 plt.close(fig)

fig,axes=plt.subplots(4,3,figsize=(13,12.5))
fig.subplots_adjust(top=.86,bottom=.1,hspace=.63,wspace=.3)
for ax,code in zip(axes.flat,reviews):
 q=b[b.provider_code.eq(code)].sort_values('month')
 ax.plot(xx,q.ed_visits,'o-',ms=3,lw=1.6,color=BLUE,label='ECDS')
 if q.msitae_visits.gt(0).any():
  ax.plot(xx,q.msitae_visits.where(q.msitae_visits.gt(0)),'s--',ms=3,lw=1.3,color=ORANGE,label='MSitAE')
 else:
  ax.text(0,1.025,'MSitAE reported 0: comparator unavailable',transform=ax.transAxes,fontsize=7,va='bottom')
 flagged=q.extreme_flag.to_numpy()
 ax.scatter(xx[flagged],q.ed_visits.to_numpy()[flagged],s=55,facecolors='none',edgecolors='#B21C33',lw=1.3,zorder=5)
 short={'AGQ':'NEMS','AD903':'Urgent Care Centre','RWD':'United Lincolnshire','RY5':'Lincolnshire Community','RQW':'Princess Alexandra','AQN04':'PHL Lymington','8J094':'BADGER','RBS':'Alder Hey','RYY':'Kent Community','DX802':'Erdington','NX1':'Operose'}[code]
 ax.set_title(code+' | '+short,fontsize=11,loc='left',weight='bold',pad=23)
 ax.set_xticks([0,3,6,9,11],[labels[i] for i in [0,3,6,9,11]])
 ax.grid(axis='y',alpha=.15); ax.set_ylim(bottom=0)
axes.flat[-1].axis('off')
axes.flat[-1].text(0,1,'Blue: ECDS monthly visits\nOrange: MSitAE monthly visits\nRed rings: the 42 flagged records\n\nEach panel has its own y-axis.\nA flag does not establish an error.\nTwo sources can differ in scope.',va='top',linespacing=1.8)
fig.suptitle('Auditing the 42 extreme volume records',x=.07,y=.97,ha='left',fontsize=20,weight='bold')
fig.text(.07,.935,'11 providers | April 2025-March 2026 | Monthly counts, not unique patients',fontsize=11)
fig.text(.07,.035,'Source: NHS England 2025-26 annual CQI open data. Extreme flag uses adjusted daily volume; panels show monthly counts.',fontsize=9)
save(fig,'01_provider_count_crosschecks')

fig,axes=plt.subplots(1,3,figsize=(13,4.6))
fig.subplots_adjust(top=.76,bottom=.23,wspace=.3)
for ax,code,title in zip(axes,['RWD','RY5','combined'],['United Lincolnshire (RWD)','Lincolnshire Community (RY5)','Both providers combined']):
 q=pair if code=='combined' else b[b.provider_code.eq(code)].sort_values('month').set_index('month')
 ax.plot(xx,q.ed_visits,color=BLUE,lw=2,label='ECDS')
 ax.plot(xx,q.msitae_visits,color=ORANGE,lw=2,ls='--',label='MSitAE')
 ax.axvline(2.5,color='gray',ls=':',lw=1)
 ax.set_title(title,fontsize=11);ax.set_xticks([0,3,6,9,11],[labels[i] for i in [0,3,6,9,11]])
 ax.grid(axis='y',alpha=.15);ax.set_ylim(bottom=0)
axes[0].set_ylabel('Monthly visits');axes[-1].legend(frameon=False,fontsize=9)
fig.suptitle('Opposite provider changes largely cancel in the combined count',x=.07,y=.97,ha='left',fontsize=16,weight='bold')
fig.text(.07,.84,'Pattern is consistent with an attribution/scope change; the exact cause is unconfirmed.',fontsize=11)
fig.text(.07,.055,'Counts only are combined. Published medians cannot be added or averaged to obtain a combined median.',fontsize=10)
fig.text(.07,.005,'Source: NHS England 2025-26 annual CQI open data. Dotted line: July 2025.',fontsize=8)
save(fig,'02_lincolnshire_opposite_changes')

fig,ax=plt.subplots(figsize=(12,7))
fig.subplots_adjust(left=.44,right=.8,top=.82,bottom=.2)
y=np.arange(len(results))[::-1]
v=results.minutes_per_10pct_more_volume.to_numpy();l=results.ci95_low_minutes.to_numpy();h=results.ci95_high_minutes.to_numpy()
ax.errorbar(v,y,xerr=np.vstack([v-l,h-v]),fmt='o',color=BLUE,ecolor=BLUE,capsize=3)
ax.axvline(0,color='gray',ls='--',lw=1);ax.set_yticks(y,results.model,fontsize=9)
ax.set_xlabel('Minutes per 10% higher visit volume (95% confidence interval)')
ax.grid(axis='x',alpha=.15)
for yy,row in zip(y,results.itertuples()):
 ax.text(1.03,yy,f'{row.minutes_per_10pct_more_volume:+.2f} [{row.ci95_low_minutes:+.2f}, {row.ci95_high_minutes:+.2f}]\nn={row.observations}, providers={row.providers}',transform=ax.get_yaxis_transform(),va='center',fontsize=8)
fig.suptitle('No clear adjusted monthly association across audit checks',x=.05,y=.96,ha='left',fontsize=19,weight='bold')
fig.text(.05,.895,'Provider and month effects; equal provider-month weights; standard errors clustered by provider',fontsize=10)
fig.text(.05,.07,'Exclusions are exploratory sensitivity analyses. The 80-120% band is analyst-selected, not an NHS quality standard.',fontsize=9)
fig.text(.05,.025,'Type 1 present uses annual provider-level department mix; outcomes still include all department types at that provider.',fontsize=8)
save(fig,'03_audit_sensitivity')
print('AUDIT COMPLETE',json.dumps({k:v for k,v in summary.items() if k!='sensitivity_results'}),flush=True)
