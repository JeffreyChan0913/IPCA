import json
import hashlib
import inspect

import numpy as np
import pandas as pd

import config
from core import rank_characteristics


def sufficient_statistics(frame, columns):
    moments=[]
    for date,group in frame.groupby('date',sort=True):
        features=group[columns].to_numpy(float)
        target=group['return'].to_numpy(float)
        factor_columns=['mktrf','smb','hml','umd']
        observed=group[factor_columns].iloc[0].to_numpy(float) if set(factor_columns)<=set(group) else None
        moments.append(dict(date=date, gram=features.T@features, cross=features.T@target,
                            squared=float(target@target), total=float(target.sum()), count=len(group),observed=observed))
    return moments


def fit_als(moments, factors=5, initial=None, tolerance=1e-7, max_iterations=500):
    instruments=len(moments[0]['cross'])
    if instruments<factors:
        raise ValueError('Too few instruments')
    if initial is None:
        managed=np.stack([item['cross']/item['count'] for item in moments])
        _,_,rotation=np.linalg.svd(managed,full_matrices=False)
        loadings=rotation[:factors].T
    else:
        loadings=initial.copy()
    previous=np.inf
    converged=False
    for iteration in range(max_iterations):
        scores=[np.linalg.lstsq(loadings.T@item['gram']@loadings,loadings.T@item['cross'],rcond=1e-10)[0]
                for item in moments]
        normal=np.zeros((instruments*factors,instruments*factors))
        rhs=np.zeros(instruments*factors)
        for item,score in zip(moments,scores):
            normal+=np.kron(np.outer(score,score),item['gram'])
            rhs+=np.kron(score,item['cross'])
        loadings=np.linalg.lstsq(normal,rhs,rcond=1e-10)[0].reshape((instruments,factors),order='F')
        loadings,_=np.linalg.qr(loadings)
        scores=[np.linalg.lstsq(loadings.T@item['gram']@loadings,loadings.T@item['cross'],rcond=1e-10)[0]
                for item in moments]
        loss=sum(item['squared']-2*score@loadings.T@item['cross']+score@loadings.T@item['gram']@loadings@score
                 for item,score in zip(moments,scores))
        loss=max(float(loss),0.)
        if np.isfinite(previous) and abs(previous-loss)<=tolerance*max(previous,1e-9):
            converged=True
            break
        previous=loss
    scores=np.asarray(scores)
    eigenvalues,rotation=np.linalg.eigh(scores.T@scores/len(scores))
    rotation=rotation[:,np.argsort(eigenvalues)[::-1]]
    loadings=loadings@rotation
    scores=scores@rotation
    signs=np.where(scores.mean(axis=0)<0,-1.,1.)
    loadings=loadings*signs
    scores=scores*signs
    return dict(loadings=loadings,factors=scores,loss=loss,converged=converged,iterations=iteration+1)


def formation_coverage(observed,dates,columns):
    coverage=observed.groupby(dates).mean()
    counts=observed.groupby(dates).sum()
    coverage['eligible']=((coverage[columns]>=.05)&(counts[columns]>=30)).all(axis=1)
    return coverage


def prepare_panel(frame):
    instruments=['coupon','book_to_price','debt_to_ebitda','equity_momentum',
                 'earnings_to_price','equity_market_cap','equity_volatility',
                 'firm_total_debt','bond_momentum','industry_momentum','turnover_volatility',
                 'operating_leverage','profitability','profitability_change',
                 'bond_skewness','spread_momentum','bond_volatility',
                 'duration_proxy','spread_proxy','value_at_risk_proxy',
                 'naive_distance_to_default_proxy','spread_to_d2d_proxy',
                 'book_leverage_no_minority_proxy','market_leverage_no_minority_proxy']
    instruments.extend(name for name in ['bond_age','face_value'] if name in frame)
    frame=frame.sort_values(['bond_id','date']).copy()
    month=frame.date.dt.year*12+frame.date.dt.month
    consecutive=month.groupby(frame.bond_id).diff().eq(1)
    lagged=frame.groupby('bond_id')[instruments].shift()
    panel=frame[['date','bond_id','return','mktrf','smb','hml','umd']].copy()
    panel[instruments]=lagged
    panel=panel[consecutive & np.isfinite(panel['return'])].copy()
    observed=panel[instruments].notna() & np.isfinite(panel[instruments])
    panel=rank_characteristics(panel,instruments)
    panel[instruments]=panel[instruments].replace([np.inf,-np.inf],np.nan).fillna(0.)
    panel['constant']=1.
    instruments.append('constant')
    initial_dates=sorted(panel.date.unique())[:config.MINIMUM_TRAIN_MONTHS]
    initial=panel[panel.date.isin(initial_dates)]
    keep=[]
    rank=0
    for column in ['constant']+[name for name in instruments if name!='constant']:
        candidate=initial[keep+[column]].to_numpy(float)
        new_rank=np.linalg.matrix_rank(candidate)
        if new_rank>rank:
            keep.append(column)
            rank=new_rank
    if getattr(config,'STABLE_HISTORY',False):
        retained=[name for name in keep if name!='constant']
        coverage=formation_coverage(observed,panel.date,retained)
        eligible=coverage.eligible
        coverage.to_csv(config.RESULTS/'formation_history_coverage.csv')
        panel=panel[panel.date.isin(eligible[eligible].index)].copy()
        if panel.date.nunique()<=config.MINIMUM_TRAIN_MONTHS:
            raise ValueError('Insufficient history after formation-date coverage checks')
    (config.RESULTS/'model_instruments.json').write_text(json.dumps(dict(
        selected=keep,excluded=[name for name in instruments if name not in keep],
        selection='Training-prefix rank only',missing='Within-month ranks then neutral zero',
        history_rule='Each selected characteristic observed for >=30 bonds and >=5% of formation cross-section' if getattr(config,'STABLE_HISTORY',False) else 'No monthly history screen',
        target=getattr(config,'RETURN_LABEL','UNSCALED local approximate credit excess returns; not ICE')),indent=2))
    panel.to_parquet(config.PROCESSED/'model_panel.parquet',index=False)
    return panel,keep


def evaluate(panel,columns):
    checkpoint=config.RESULTS/'model_evaluation.checkpoint.json'
    fingerprint_columns=['date','bond_id','return']+columns+[name for name in ['mktrf','smb','hml','umd'] if name in panel]
    fingerprint_columns=list(dict.fromkeys(fingerprint_columns))
    digest=hashlib.sha256(pd.util.hash_pandas_object(panel[fingerprint_columns],index=False).values.tobytes()
        +inspect.getsource(fit_als).encode()+inspect.getsource(evaluate).encode()
        +json.dumps([columns,config.MINIMUM_TRAIN_MONTHS,config.FACTORS]).encode()).hexdigest()
    required=['oos_predictions.parquet','oos_metrics.json','als_diagnostics.csv','oos_proxy_portfolios.csv','ipca_k5.npz']
    if checkpoint.exists() and all((config.RESULTS/name).exists() for name in required):
        if json.loads(checkpoint.read_text())['signature']==digest:
            print('Model evaluation: checkpoint reused',flush=True)
            return json.loads((config.RESULTS/'oos_metrics.json').read_text())
    moments=sufficient_statistics(panel,columns)
    if len(moments)<=config.MINIMUM_TRAIN_MONTHS:
        raise ValueError('Insufficient months for out-of-sample estimation')
    initial=None
    results=[]
    diagnostics=[]
    for position in range(config.MINIMUM_TRAIN_MONTHS,len(moments)):
        train=moments[:position]
        model=fit_als(train,factors=config.FACTORS,initial=initial)
        diagnostics.append(dict(date=str(moments[position]['date']),converged=model['converged'],iterations=model['iterations'],loss=model['loss']))
        if not model['converged']:
            pd.DataFrame(diagnostics).to_csv(config.RESULTS/'als_diagnostics.csv',index=False)
            raise RuntimeError('ALS did not converge; see als_diagnostics.csv')
        initial=model['loadings']
        current=moments[position]
        test=panel[panel.date==current['date']]
        features=test[columns].to_numpy(float)
        target=test['return'].to_numpy(float)
        betas=features@initial
        realized=np.linalg.lstsq(betas,target,rcond=None)[0]
        predicted=betas@model['factors'].mean(axis=0)
        historical_mean=sum(item['total'] for item in train)/sum(item['count'] for item in train)
        benchmark_coefficients=np.linalg.lstsq(sum(item['gram'] for item in train),sum(item['cross'] for item in train),rcond=1e-10)[0]
        output=test[['date','bond_id','return']].copy()
        output['forecast']=predicted
        output['contemporaneous']=betas@realized
        output['historical_mean']=historical_mean
        output['pooled_characteristic_regression']=features@benchmark_coefficients
        if all(item['observed'] is not None and np.isfinite(item['observed']).all() for item in train+[current]):
            dimension=len(columns)*4
            observed_normal=np.zeros((dimension,dimension))
            observed_rhs=np.zeros(dimension)
            for item in train:
                observed_normal+=np.kron(np.outer(item['observed'],item['observed']),item['gram'])
                observed_rhs+=np.kron(item['observed'],item['cross'])
            observed_loadings=np.linalg.lstsq(observed_normal,observed_rhs,rcond=1e-10)[0].reshape((len(columns),4),order='F')
            output['ff3_umd_forecast']=features@observed_loadings@np.mean([item['observed'] for item in train],axis=0)
            output['ff3_umd_contemporaneous']=features@observed_loadings@current['observed']
        results.append(output)
        if position%12==0:
            print(f'IPCA OOS {position}/{len(moments)} months; ALS {model["iterations"]} iterations',flush=True)
    predictions=pd.concat(results,ignore_index=True)
    predictions.to_parquet(config.RESULTS/'oos_predictions.parquet',index=False)
    pd.DataFrame(diagnostics).to_csv(config.RESULTS/'als_diagnostics.csv',index=False)
    denominator=np.sum(predictions['return']**2)
    metrics={name:float(1-np.sum((predictions['return']-predictions[name])**2)/denominator)
             for name in ['forecast','contemporaneous','historical_mean','pooled_characteristic_regression']}
    for name in ['ff3_umd_forecast','ff3_umd_contemporaneous']:
        if name in predictions and predictions[name].notna().all():
            metrics[name]=float(1-np.sum((predictions['return']-predictions[name])**2)/denominator)
    portfolios=[]
    for date,group in predictions.groupby('date'):
        count=max(1,len(group)//5)
        ordered=group.sort_values('forecast')
        portfolios.append(dict(date=str(date),equal_weight=float(group['return'].mean()),
                               top_minus_bottom=float(ordered.tail(count)['return'].mean()-ordered.head(count)['return'].mean())))
    portfolios=pd.DataFrame(portfolios)
    portfolios.to_csv(config.RESULTS/'oos_proxy_portfolios.csv',index=False)
    metrics['gross_proxy_long_short_sharpe']=float(np.sqrt(12)*portfolios.top_minus_bottom.mean()/portfolios.top_minus_bottom.std())
    metrics['test_rows']=len(predictions)
    metrics['test_months']=len(portfolios)
    metrics['label']=getattr(config,'RETURN_LABEL','Exploratory local proxy returns; not paper replication')
    (config.RESULTS/'oos_metrics.json').write_text(json.dumps(metrics,indent=2))
    full=fit_als(moments,factors=config.FACTORS,initial=initial)
    if not full['converged']:
        raise RuntimeError('Full-sample ALS did not converge')
    np.savez(config.RESULTS/'ipca_k5.npz',loadings=full['loadings'],factors=full['factors'],columns=np.asarray(columns))
    conditioning=[]
    for item,score in zip(moments,full['factors']):
        eigenvalues=np.linalg.eigvalsh(full['loadings'].T@item['gram']@full['loadings'])
        conditioning.append(dict(date=str(item['date']),observations=item['count'],
            beta_condition=float(np.sqrt(max(eigenvalues[-1],0)/max(eigenvalues[0],1e-30))),
            factor_norm=float(np.linalg.norm(score))))
    pd.DataFrame(conditioning).to_csv(config.RESULTS/'factor_conditioning.csv',index=False)
    checkpoint.write_text(json.dumps(dict(signature=digest),indent=2))
    return metrics
