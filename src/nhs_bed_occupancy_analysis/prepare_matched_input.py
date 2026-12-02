"""Recreate the matched input from the included source snapshots."""
from pathlib import Path
import csv

ROOT=Path(__file__).resolve().parent
bed={}
fields={'G&A occupancy rate':'ga_occupancy_rate','G&A beds available':'ga_beds_available','G&A beds occupied':'ga_beds_occupied'}
for path in sorted((ROOT/'inputs').glob('beds_20????.csv')):
 date=path.stem[-6:];month=date[:4]+'-'+date[4:]
 for r in csv.DictReader(path.open(encoding='utf-8-sig')):
  if r.get('Level')!='Provider' or r.get('Type')!='Type 1' or r.get('Metric') not in fields:continue
  key=(r['Org Code'].strip(),month)
  row=bed.setdefault(key,{'bed_provider_name':r['Org Name']})
  name=fields[r['Metric']];assert name not in row
  try:row[name]=float(r['Value'])
  except ValueError:row[name]=None

rows=[]
for r in csv.DictReader((ROOT/'inputs/original_provider_month_2085.csv').open(encoding='utf-8-sig')):
 if r['complete_12_months']!='1':continue
 b=bed.get((r['provider_code'],r['month']))
 if not b or b.get('ga_occupancy_rate') is None or not 0<b['ga_occupancy_rate']<=1:continue
 try:a=float(r['median_los_admitted_minutes']);n=float(r['median_los_nonadmitted_minutes'])
 except ValueError:continue
 rows.append({**r,**b,'median_los_gap_minutes':a-n})
assert len(rows)==1451
dest=ROOT/'reconstructed_matched_input.csv'
with dest.open('w',encoding='utf-8-sig',newline='') as handle:
 writer=csv.DictWriter(handle,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
print('Reconstructed',len(rows),'provider-months:',dest)
