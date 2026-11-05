import json

import numpy as np
import pandas as pd

import config


def r_squared(actual,forecast):
    denominator=np.sum(actual**2)
    if denominator<=0:
        raise ValueError('Zero return sum of squares')
    return float(1-np.sum((actual-forecast)**2)/denominator)


def compare_runs():
    results=config.ROOT/'results'
    report=dict(runs={})
    for name,directory in [('historical_baseline',results),('repaired_local',results/'repair_v2'),('osbap_stable',results/'osbap_stable')]:
        predictions=pd.read_parquet(directory/'oos_predictions.parquet')
        diagnostics=pd.read_csv(directory/'als_diagnostics.csv')
        report['runs'][name]=dict(metrics=json.loads((directory/'oos_metrics.json').read_text()),
            first_month=str(predictions.date.min()),last_month=str(predictions.date.max()),
            observations=len(predictions),all_converged=bool(diagnostics.converged.all()),
            max_als_iterations=int(diagnostics.iterations.max()))
    local=pd.read_parquet(results/'repair_v2'/'oos_predictions.parquet')
    vendor=pd.read_parquet(results/'osbap_stable'/'oos_predictions.parquet')
    paired=local.merge(vendor,on=['bond_id','date'],suffixes=('_local','_osbap'),validate='1:1')
    report['common_sample']=dict(rows=len(paired),first_month=str(paired.date.min()),last_month=str(paired.date.max()),
        local_forecast_scored_on_osbap_returns=r_squared(paired.return_osbap,paired.forecast_local),
        osbap_forecast_scored_on_osbap_returns=r_squared(paired.return_osbap,paired.forecast_osbap),
        warning='Common test observations only: training targets, histories and some instruments still differ; not a causal decomposition')
    report['repair_audit']=json.loads((results/'repair_v2'/'trace_cleaning_audit.json').read_text())
    report['return_comparison']=json.loads((results/'osbap_stable'/'return_comparison.json').read_text())
    report['source_audit']=json.loads((results/'osbap_stable'/'osbap_source_audit.json').read_text())
    conditioning=pd.read_csv(results/'osbap_stable'/'factor_conditioning.csv')
    report['conditioning']=dict(max_beta_condition=float(conditioning.beta_condition.max()),max_factor_norm=float(conditioning.factor_norm.max()))
    output=results/'repair_comparison.json'
    output.write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
    return report


if __name__=='__main__':
    compare_runs()
