from pathlib import Path
import csv,json
import numpy as np
import pandas as pd

OUT=Path(__file__).resolve().parent
d=pd.read_csv(OUT/'primary_118_trusts.csv')
result=json.loads((OUT/'analysis_summary.json').read_text(encoding='utf-8'))['primary_model']
cols=['occupancy_pp','log_volume','median_los_gap_minutes']
z=d[cols]-d.groupby('provider_code')[cols].transform('mean')-d.groupby('month')[cols].transform('mean')+d[cols].mean()
X=z[cols[:2]].to_numpy();Y=z[cols[2]].to_numpy()
inv=np.linalg.inv(X.T@X);beta=inv@X.T@Y;err=Y-X@beta
scores=[]
for code in d.provider_code.unique():
 idx=d.provider_code.eq(code).to_numpy();scores.append(X[idx].T@err[idx])
scores=np.stack(scores);N,G,M=len(d),d.provider_code.nunique(),d.month.nunique();K=G+M+X.shape[1]-1
cov=(G/(G-1))*((N-1)/(N-K))*inv@(scores.T@scores)@inv
assert np.isclose(beta[0],result['beta_minutes_per_1pp'],rtol=1e-8,atol=1e-8)
assert np.isclose(np.sqrt(cov[0,0]),result['cluster_se_per_1pp'],rtol=1e-8,atol=1e-8)

raw=pd.read_csv(OUT/'inputs/AE2526_CQI_Open_Data_AR.csv',dtype=str).fillna('')
assert not raw.duplicated(['ORG_CODE','ATTENDANCE_MONTH','MEASURE_ID']).any()
source=raw.set_index(['ORG_CODE','ATTENDANCE_MONTH','MEASURE_ID'])
fields={'ed_visits':'AEQI011','median_los_admitted_minutes':'AEQI053','median_los_nonadmitted_minutes':'AEQI055',
 'los_eligible_admitted_visits':'AEQI058','los_eligible_nonadmitted_visits':'AEQI059','msitae_visits':'AEQI012'}
checks=0
for row in d.itertuples():
 for field,code in fields.items():
  r=source.loc[(row.provider_code,row.month,code)]
  assert r.SUPPRESSION!='Y'
  assert np.isclose(getattr(row,field),float(r.MEASURE_VALUE)),(row.provider_code,row.month,field)
  checks+=1
bedlookup={}
for path in (OUT/'inputs').glob('beds_20????.csv'):
 for row in csv.DictReader(path.open(encoding='utf-8-sig')):
  if row['Level']=='Provider' and row['Type']=='Type 1' and row['Metric']=='G&A occupancy rate':
   month=path.stem[-6:];key=(row['Org Code'],month[:4]+'-'+month[4:])
   assert key not in bedlookup
   bedlookup[key]=float(row['Value'])
for row in d.itertuples():
 assert np.isclose(row.ga_occupancy_rate,bedlookup[row.provider_code,row.month])
 assert np.isclose(row.visits_per_day,row.ed_visits/row.days_in_month)
 checks+=2
report={'independent_numpy_coefficient_check':'passed','independent_numpy_provider_clustered_se_check':'passed',
 'primary_source_numeric_checks':checks,'primary_source_mismatches':0,'duplicate_source_keys':0,
 'source_bed_provider_months':len(bedlookup),'primary_rows':N,'primary_trusts':G,'full_regression_parameter_count':K,
 'negative_gaps_retained':int(d.median_los_gap_minutes.lt(0).sum()),
 'interpretation':'Negative gaps compare distinct group medians and are not treated as impossible values.'}
(OUT/'validation_report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report))
