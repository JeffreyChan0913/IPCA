"""Independent numeric checks and controlled feature/return swaps on local data."""
import os

for variable in ['OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS']:
    os.environ.setdefault(variable,'6')

import argparse
import hashlib
import inspect
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.linalg import lstsq

import config
from author_als import author_als_step, fit_author_als
from features import CHARACTERISTICS
from ipca import sufficient_statistics
from paper import paper_metrics

DIRECTORY=config.ROOT/'results'/'implementation_check'


def matrix_metrics(predictions):
    """Recalculate author-code metrics using asset-by-date arrays, not groupby."""
    actual=predictions.pivot(index='bond_id',columns='date',values='return').to_numpy(float)
    fitted=predictions.pivot(index='bond_id',columns='date',values='contemporaneous').to_numpy(float)
    mask=np.isfinite(actual)&np.isfinite(fitted)
    r=np.where(mask,actual,np.nan)
    errors=np.where(mask,actual-fitted,np.nan)
    count_i=mask.sum(axis=1);count_t=mask.sum(axis=0)
    asset=count_i>36;month=count_t>5
    alpha=np.nansum(errors,axis=1)/count_i
    mean=np.nansum(r,axis=1)/count_i
    individual=1-np.nansum(errors**2,axis=1)/np.nansum(r**2,axis=1)
    cross_section=1-np.nansum(errors**2,axis=0)/np.nansum(r**2,axis=0)
    return dict(total_r2=float(1-np.nansum(errors**2)/np.nansum(r**2)),
        time_series_r2=float(np.sum(count_i[asset]*individual[asset])/np.sum(count_i[asset])),
        cross_section_r2=float(np.sum(count_t[month]*cross_section[month])/np.sum(count_t[month])),
        relative_pricing_error=float(np.sum(count_i[asset]*alpha[asset]**2)/np.sum(count_i[asset]*mean[asset]**2)))


def observation_step(loadings, blocks):
    """Independent ALS reference: micro regressions and pooled QR least squares."""
    scores=np.array([lstsq(z@loadings,y,lapack_driver='gelsy')[0] for z,y in blocks])
    design=np.vstack([np.einsum('nl,k->nlk',z,f).reshape(len(z),-1) for (z,y),f in zip(blocks,scores)])
    target=np.concatenate([y for z,y in blocks])
    updated=lstsq(design,target,lapack_driver='gelsy')[0].reshape(loadings.shape)
    q,r=np.linalg.qr(updated)
    rotation,_,_=np.linalg.svd(r@scores.T@scores@r.T)
    updated=q@rotation
    scores=(rotation.T@r@scores.T).T
    signs=np.where(scores.mean(axis=0)<0,-1.,1.)
    return updated*signs,scores*signs


def observation_fit(blocks,tolerance=1e-4,max_updates=2001):
    managed=np.stack([z.T@y/len(z) for z,y in blocks],axis=1)
    u,s,v=np.linalg.svd(managed,full_matrices=False)
    loadings=u[:,:5];scores=(s[:5,None]*v[:5]).T
    for iteration in range(max_updates):
        updated,new_scores=observation_step(loadings,blocks)
        change=max(np.max(np.abs(updated-loadings)),np.max(np.abs(new_scores-scores)))
        loadings,scores=updated,new_scores
        if change<=tolerance:
            break
    else:
        raise RuntimeError('Observation-level reference did not converge')
    return loadings,scores,iteration+1


def numeric_checks():
    DIRECTORY.mkdir(parents=True,exist_ok=True)
    results={}
    for label,file in [('individual','paper_predictions.parquet'),('managed','managed_predictions.parquet')]:
        predictions=pd.read_parquet(config.ROOT/'results'/'ml_osbap'/file)
        direct=matrix_metrics(predictions)
        production=paper_metrics(predictions,'author_code')
        differences={name:abs(value-production[name]) for name,value in direct.items()}
        if max(differences.values())>1e-12:
            raise AssertionError(f'Metric discrepancy: {differences}')
        results[label+'_metrics']=dict(reference=direct,max_abs_difference=max(differences.values()))
    panel=pd.read_parquet(config.ROOT/'data'/'ml_osbap'/'model_panel.parquet')
    columns=CHARACTERISTICS+['constant']
    dates=sorted(panel.date.unique())
    solver=[]
    for label,window in [('early',dates[:36]),('late',dates[-36:])]:
        subset=pd.concat([g.sample(n=min(100,len(g)),random_state=520) for d,g in panel[panel.date.isin(window)].groupby('date')])
        blocks=[(g[columns].to_numpy(float),g['return'].to_numpy(float)) for d,g in subset.groupby('date')]
        moments=sufficient_statistics(subset,columns)
        managed=np.stack([z.T@y/len(z) for z,y in blocks],axis=1)
        initial=np.linalg.svd(managed,full_matrices=False)[0][:,:5]
        gamma,factors=author_als_step(initial,moments)
        ref_gamma,ref_factors=observation_step(initial,blocks)
        micro_difference=max(float(np.max(np.abs(z@gamma@factors[:,j]-z@ref_gamma@ref_factors[j])))
            for j,(z,y) in enumerate(blocks))
        model=fit_author_als(moments)
        ref_gamma,ref_factors,ref_iterations=observation_fit(blocks)
        fitted=np.concatenate([z@model['loadings']@model['factors'][j] for j,(z,y) in enumerate(blocks)])
        reference=np.concatenate([z@ref_gamma@ref_factors[j] for j,(z,y) in enumerate(blocks)])
        rmse=float(np.sqrt(np.mean((fitted-reference)**2)))
        target=np.concatenate([y for z,y in blocks])
        relative_rmse=rmse/float(np.sqrt(np.mean(target**2)))
        if not model['converged'] or micro_difference>1e-8 or relative_rmse>1e-5:
            raise AssertionError(f'ALS reference mismatch: {label}, {micro_difference}, {relative_rmse}')
        solver.append(dict(window=label,months=36,observations=len(subset),
            step_max_fit_difference=micro_difference,converged_fit_rmse=rmse,
            converged_fit_relative_rmse=relative_rmse,production_iterations=model['iterations'],reference_iterations=ref_iterations))
        print('Independent observation-level ALS checked:',label,flush=True)
    source=pd.read_parquet(config.ROOT/'data'/'ml_osbap'/'ml_features.parquet')
    paired=panel[['bond_id','formation_date','date']+CHARACTERISTICS].merge(source[['bond_id','formation_date']+CHARACTERISTICS],
        on=['bond_id','formation_date'],validate='1:1',suffixes=('_used','_source'))
    score_difference=max(float(np.max(np.abs(paired[name+'_used']-paired[name+'_source']/2))) for name in CHARACTERISTICS)
    if len(paired)!=len(panel) or score_difference>1e-12 or not panel.date.eq(panel.formation_date+pd.offsets.MonthEnd(1)).all():
        raise AssertionError('Formation timing or score mismatch')
    scale=(panel.formation_duration*panel.formation_spread*4.25).clip(lower=.25)
    expected=(panel.ret_vw-panel.tret)/scale
    target_difference=float(np.max(np.abs(expected-panel['return'])))
    if target_difference>1e-12:
        raise AssertionError('Return scaling mismatch')
    results.update(solver=solver,timing=dict(rows=len(panel),score_max_abs_difference=score_difference,
        return_max_abs_difference=target_difference,next_calendar_month=True),
        validation_limit='Independent NumPy/SciPy numeric checks; see matlab_check.json for the separate author-runtime validation status',
        source_preprocessing='Provider median-imputation remains; zero values are not classified as missing')
    (DIRECTORY/'numeric_checks.json').write_text(json.dumps(results,indent=2))
    return results


def controlled_panel():
    ml=pd.read_parquet(config.ROOT/'data'/'ml_osbap'/'model_panel.parquet')
    old=pd.read_parquet(config.ROOT/'data'/'osbap_stable'/'characteristics_unlagged.parquet')
    shared=[name for name in CHARACTERISTICS if old[name].notna().any()]
    old=old[['bond_id','date']+shared].rename(columns={'date':'formation_date',**{c:'local_'+c for c in shared}})
    frame=ml.merge(old,on=['bond_id','formation_date'],how='inner',validate='1:1')
    frame=frame[np.isfinite(frame[['local_'+c for c in shared]]).all(axis=1)].copy()
    local_return=pd.read_parquet(config.ROOT/'data'/'repair_v2'/'characteristics_unlagged.parquet',
        columns=['bond_id','date','credit_excess_return_proxy'])
    frame=frame.merge(local_return,on=['bond_id','date'],how='inner',validate='1:1')
    frame=frame[np.isfinite(frame.credit_excess_return_proxy)].copy()
    counts=frame.groupby('date').bond_id.transform('size')
    before=len(frame)
    frame=frame.loc[counts>=30].sort_values(['date','bond_id']).reset_index(drop=True)
    maturity=pd.read_parquet(config.ROOT/'external'/'main_panel_2025.parquet',columns=['cusip','date','tmat'])
    maturity=maturity.rename(columns={'cusip':'bond_id','date':'formation_date','tmat':'formation_maturity'})
    frame=frame.merge(maturity,on=['bond_id','formation_date'],how='left',validate='1:1')
    dates=sorted(frame.date.unique())
    if len(dates)<=72 or not pd.DatetimeIndex(dates).equals(pd.date_range(dates[0],dates[-1],freq='M')):
        raise ValueError('Controlled sample needs consecutive months and sufficient OOS metric history')
    correlations=[]
    for name in shared:
        monthly=[]
        for date,g in frame.groupby('date'):
            a=g[name].rank(method='average');b=g['local_'+name].rank(method='average')
            monthly.append(a.corr(b))
        correlations.append(dict(feature=name,mean_monthly_rank_correlation=float(np.nanmean(monthly))))
    pd.DataFrame(correlations).to_csv(DIRECTORY/'feature_rank_correlations.csv',index=False)
    age_fraction=frame.local_bond_age/(frame.local_bond_age+frame.formation_maturity)
    age_correlations=[]
    for date,index in frame.groupby('date').groups.items():
        provider=frame.loc[index,'bond_age'].rank()
        age_correlations.append(dict(date=str(date),years=provider.corr(frame.loc[index,'local_bond_age'].rank()),
            age_over_tenor=provider.corr(age_fraction.loc[index].rank())))
    definition=dict(age=dict(
        provider_definition='Years since issuance divided by original tenor, DNR October 2024 Table A.5',
        kpp_definition='Bond age in years, KPP Appendix A',
        mean_monthly_rank_correlation_years=float(np.nanmean([x['years'] for x in age_correlations])),
        mean_monthly_rank_correlation_age_over_tenor=float(np.nanmean([x['age_over_tenor'] for x in age_correlations]))),
        industry_momentum=dict(provider='FF17 industry portfolio momentum, DNR Table A.5',
            local='Bond momentum minus same-month mean within SIC2 industry',
            kpp='Industry-adjusted 6-2 bond momentum, Appendix A; public WRDS map differs',
            conclusion='Definitions are not interchangeable. Exact article/author-code feature construction remains unresolved.'),
        source='https://www.cesarerobotti.com/wp-content/uploads/2024/10/DNR_Bond_Anomalies.pdf#page=83')
    (DIRECTORY/'feature_definition_checks.json').write_text(json.dumps(definition,indent=2))
    raw_correlation=float(frame.credit_excess_return.corr(frame.credit_excess_return_proxy))
    report=dict(rows=len(frame),months=len(dates),bonds=frame.bond_id.nunique(),
        first_month=str(dates[0]),last_month=str(dates[-1]),initial_training_months=36,
        first_oos_month=str(dates[36]),min_cross_section=int(frame.groupby('date').size().min()),
        small_month_removed_rows=before-len(frame),shared_features=shared,
        credit_return_correlation=raw_correlation,
        mean_absolute_unscaled_return_difference=float((frame.credit_excess_return-frame.credit_excess_return_proxy).abs().mean()),
        normalization='Same monthly average-rank/(N-1)-0.5 transformation in every controlled case',
        scale='Same OSBAP formation raw DtS denominator in every case',
        interpretation='Controlled data-source swaps; not a reproduction of the original ICE experiment')
    (DIRECTORY/'controlled_sample.json').write_text(json.dumps(report,indent=2))
    return frame,shared,report


def rerank(frame,names):
    result=frame[['bond_id','date']].copy()
    for name in names:
        ranks=frame.groupby('date')[name].rank(method='average')
        count=frame.groupby('date')[name].transform('size')
        result[name]=(ranks-1)/(count-1)-.5
    result['constant']=1.
    return result


def evaluate_case(frame,columns,case):
    directory=DIRECTORY/case
    directory.mkdir(parents=True,exist_ok=True)
    signature=hashlib.sha256(pd.util.hash_pandas_object(frame,index=False).values.tobytes()
        +inspect.getsource(evaluate_case).encode()+inspect.getsource(fit_author_als).encode()
        +inspect.getsource(author_als_step).encode()).hexdigest()
    marker=directory/'checkpoint.json'
    if marker.exists() and (directory/'metrics.json').exists() and (directory/'predictions.parquet').exists():
        if json.loads(marker.read_text())['signature']==signature:
            print('Controlled case checkpoint reused:',case,flush=True)
            return json.loads((directory/'metrics.json').read_text())
    moments=sufficient_statistics(frame,columns)
    predictions=[];diagnostics=[];initial=None;scores=None
    for position in range(36,len(moments)):
        model=fit_author_als(moments[:position],initial=initial,previous_scores=scores)
        if not model['converged']:
            raise RuntimeError(f'Controlled case did not converge: {case}, {position}')
        initial=model['loadings'];scores=model['factors']
        test=frame[frame.date==moments[position]['date']]
        betas=test[columns].to_numpy(float)@initial
        if np.linalg.matrix_rank(betas)<5:
            raise ValueError('Unidentified test-month factors; no automatic instrument deletion')
        realized=lstsq(betas,test['return'].to_numpy(float),lapack_driver='gelsy')[0]
        output=test[['bond_id','date','return']].copy()
        output['contemporaneous']=betas@realized
        output['forecast']=betas@scores.mean(axis=0)
        predictions.append(output)
        diagnostics.append(dict(date=str(moments[position]['date']),iterations=model['iterations'],loss=model['loss']))
        if position%24==0:
            print(case,position,'/',len(moments),flush=True)
    predictions=pd.concat(predictions,ignore_index=True)
    metrics=paper_metrics(predictions,'author_code')
    independent=matrix_metrics(predictions)
    if max(abs(independent[k]-metrics[k]) for k in independent)>1e-12:
        raise AssertionError('Controlled-case metric discrepancy')
    metrics.update(case=case,features=len(columns)-1,first_oos_month=str(predictions.date.min()),
        last_oos_month=str(predictions.date.max()),all_converged=True)
    predictions.to_parquet(directory/'predictions.parquet',index=False)
    pd.DataFrame(diagnostics).to_csv(directory/'als_diagnostics.csv',index=False)
    (directory/'metrics.json').write_text(json.dumps(metrics,indent=2))
    marker.write_text(json.dumps(dict(signature=signature)))
    return metrics


def controlled_experiments():
    DIRECTORY.mkdir(parents=True,exist_ok=True)
    frame,shared,sample=controlled_panel()
    provider=rerank(frame,shared)
    local=rerank(frame,['local_'+c for c in shared]).rename(columns={'local_'+c:c for c in shared})
    all_features=rerank(frame,CHARACTERISTICS)
    age_years=all_features.copy()
    age_years['bond_age']=local.bond_age
    cases=[('ml19_osbap',provider,'credit_excess_return'),('local19_osbap',local,'credit_excess_return'),
        ('ml19_local_return',provider,'credit_excess_return_proxy'),('local19_local_return',local,'credit_excess_return_proxy'),
        ('ml29_osbap',all_features,'credit_excess_return'),
        ('ml29_age_years_osbap',age_years,'credit_excess_return')]
    results={}
    for name,design,target in cases:
        design=design.copy()
        design['return']=frame[target]/frame.dts_scale
        columns=[c for c in design if c not in ['bond_id','date','return']]
        results[name]=evaluate_case(design,columns,name)
        print(name,results[name]['total_r2'],flush=True)
    expected={tuple(pd.read_parquet(DIRECTORY/name/'predictions.parquet',columns=['bond_id','date']).itertuples(index=False,name=None)) for name in results}
    if len(expected)!=1:
        raise AssertionError('Controlled cases do not share identical test observations')
    def delta(a,b):return float(results[a]['total_r2']-results[b]['total_r2'])
    report=dict(sample=sample,cases=results,differences=dict(
        local_to_ml_features_osbap_target=delta('ml19_osbap','local19_osbap'),
        local_to_ml_features_local_target=delta('ml19_local_return','local19_local_return'),
        local_to_osbap_return_ml_features=delta('ml19_osbap','ml19_local_return'),
        local_to_osbap_return_local_features=delta('local19_osbap','local19_local_return'),
        add_ten_ml_features=delta('ml29_osbap','ml19_osbap'),
        replace_relative_age_with_years=delta('ml29_age_years_osbap','ml29_osbap')),
        test_observations_identical=True,
        limitation='Neither target is the original ICE target. These swaps cannot explain the exact paper-result gap.')
    (DIRECTORY/'controlled_results.json').write_text(json.dumps(report,indent=2))
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage',choices=['numeric','controlled','all'],default='all')
    args=parser.parse_args()
    if args.stage in ['numeric','all']:numeric_checks()
    if args.stage in ['controlled','all']:controlled_experiments()
