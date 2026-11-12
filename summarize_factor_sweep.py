"""Validate common test keys and export aggregate sensitivity / coefficient evidence."""
from pathlib import Path
import json,hashlib
import numpy as np
import pandas as pd
P=Path(__file__).resolve().parent
from ml_osbap import FEATURE_MAP
D=P/'docs';R=P/'results/factor_sweep'
s=json.loads((R/'summary.json').read_text());runs=sorted(s['runs'],key=lambda r:r['k'])
assert [r['k'] for r in runs]==list(range(1,11)) and all(r['status']=='completed' for r in runs)
base=pd.read_parquet(P/'results/ml_osbap/paper_predictions.parquet')
key_hash=pd.util.hash_pandas_object(base[['bond_id','date']],index=False).values.tobytes()
for r in runs:
 p=pd.read_parquet(R/f'K{r["k"]:02}/predictions.parquet')
 assert pd.util.hash_pandas_object(p[['bond_id','date']],index=False).values.tobytes()==key_hash
 assert r['test_rows']==609202 and r['test_months']==184 and r['all_converged']
p=pd.read_parquet(R/'K05/predictions.parquet');delta=float(np.max(np.abs(base.contemporaneous-p.contemporaneous)))
assert delta<1e-10
out=dict(experiment='One through ten latent IPCA factors',dataset='Existing ml_osbap adaptation; original panel and K=5 run preserved',
 signature=s['specification']['signature'],date='2026-11-12',exact_paper_replication=False,initial_training_months=36,
 data_and_dates_held_fixed=True,estimation_rows=690341,test_rows=609202,test_months=184,
 first_test='2005-09',last_test='2020-12',rows_hash=hashlib.sha256(key_hash).hexdigest(),
 metric_profile='Article-formula aggregation for main comparison; public-author-code metrics also retained',
 selection_limit='Sensitivity on an already used evaluation period. Selecting K here requires a separate untouched validation/test design.',
 k5_baseline_max_absolute_fitted_return_difference=delta,runs=runs)
(D/'factor_sweep_summary.json').write_text(json.dumps(out,indent=2)+'\n')
x=np.load(R/'K05/final_exposures.npz',allow_pickle=False);g=x['gamma'];b=x['beta'];f=x['factors'];names=x['instruments'].tolist()
assert g.shape==(30,5) and b.shape[1]==5
edges=np.linspace(-float(np.max(np.abs(g))),float(np.max(np.abs(g))),13)
counts,edges=np.histogram(g,edges)
provider_labels={r['field']:r['feature'] for r in json.loads((D/'feature_comparison.json').read_text())}
labels={name:provider_labels[field] for name,field in FEATURE_MAP.items()};labels['constant']='Constant'
quantiles=[.05,.25,.5,.75,.95]
coeff=dict(k=5,training_end=str(x['training_end']),test_date=str(x['test_date']),test_bonds=len(b),
 instrument_order=names,instrument_labels=[labels[name] for name in names],gamma=g.tolist(),
 gamma_histogram=dict(edges=edges.tolist(),counts=counts.tolist()),
 gamma_quantiles=np.quantile(g,[0,.05,.25,.5,.75,.95,1]).tolist(),
 beta_quantile_probabilities=quantiles,beta_quantiles=np.quantile(b,quantiles,axis=0).T.tolist(),
 gamma_row_norms=np.linalg.norm(g,axis=1).tolist(),
 normalized_gamma_orthogonality_max_error=float(np.max(np.abs(g.T@g-np.eye(5)))),
 interpretation='Gamma maps characteristic scores into factor exposures; beta weights factor returns. Neither is a portfolio allocation. Columns rotate/sign-normalize with factors; row norms are invariant to orthogonal rotations, not causal importance.',
 snapshot_limit='One shared training window through November 2020 and December 2020 bond cross section; no pooling of changing factor labels across windows.')
(D/'coefficient_summary.json').write_text(json.dumps(coeff,indent=2)+'\n')
print('K=1..10 common keys validated; K=5 matches baseline to',delta,'; final beta cross-section',len(b))
