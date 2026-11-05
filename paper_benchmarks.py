import numpy as np
import pandas as pd

import paper_config as settings


FACTOR_COLUMNS={
    'MKT':['mkt_bond'],
    'BBW':['bbw_mkt','bbw_drf','bbw_crf','bbw_lrf'],
    'FF':['mktrf','smb','hml','rmw','cma'],
}


def rolling_factor_predictions(panel,factors,columns):
    if factors.duplicated('date').any() or not set(['date']+columns)<=set(factors):
        raise ValueError('Unique monthly canonical factor columns required')
    factors=factors[['date']+columns].copy()
    factors['date']=pd.to_datetime(factors.date)
    factors=factors[np.isfinite(factors[columns]).all(axis=1)]
    dates=sorted(set(panel.date)&set(factors.date))
    aligned=panel[['bond_id','date','return']].merge(factors,on='date',how='inner',validate='m:1')
    factors=factors.set_index('date').loc[dates]
    outputs=[]
    for position in range(settings.INITIAL_TRAIN_MONTHS,len(dates)):
        past=dates[max(0,position-settings.BENCHMARK_WINDOW_MONTHS):position]
        train=aligned[aligned.date.isin(past)]
        test=aligned[aligned.date==dates[position]].set_index('bond_id')
        risk_price=factors.iloc[:position].mean().to_numpy(float)
        current=factors.loc[dates[position]].to_numpy(float)
        for bond,history in train.groupby('bond_id'):
            history=history[np.isfinite(history['return'])]
            if len(history)<=24 or bond not in test.index:
                continue
            design=np.column_stack([np.ones(len(history)),history[columns].to_numpy(float)])
            if np.linalg.matrix_rank(design)<len(columns)+1:
                raise ValueError('Rolling factor design is rank deficient')
            coefficients=np.linalg.lstsq(design,history['return'].to_numpy(float),rcond=None)[0]
            beta=coefficients[1:]
            outputs.append(dict(bond_id=bond,date=dates[position],
                **{'return':float(test.loc[bond,'return'])},
                contemporaneous=float(beta@current),forecast=float(beta@risk_price)))
    return pd.DataFrame(outputs,columns=['bond_id','date','return','contemporaneous','forecast'])


def compare_observable_models(panel,ipca_predictions,factor_frame,models=None):
    models=list(FACTOR_COLUMNS) if models is None else list(models)
    if not models or any(name not in FACTOR_COLUMNS for name in models):
        raise ValueError('Choose explicit observable benchmark models')
    required=list(dict.fromkeys(column for name in models for column in FACTOR_COLUMNS[name] if column!='mkt_bond'))
    missing=sorted(set(required)-set(factor_frame))
    if missing:
        raise ValueError(f'Missing benchmark factors; FF3+UMD is not FF5: {missing}')
    market=panel.groupby('date',as_index=False)['return'].mean().rename(columns={'return':'mkt_bond'})
    factors=market.merge(factor_frame[['date']+required],on='date',how='inner',validate='1:1')
    outputs={name:rolling_factor_predictions(panel,factors,FACTOR_COLUMNS[name]) for name in models}
    common=ipca_predictions[['bond_id','date']].drop_duplicates()
    for predictions in outputs.values():
        common=common.merge(predictions[['bond_id','date']],on=['bond_id','date'],how='inner',validate='1:1')
    common=common[common.date.between(pd.Timestamp(settings.COMPARISON_START),pd.Timestamp(settings.COMPARISON_END))]
    outputs['IPCA']=ipca_predictions
    return {name:common.merge(predictions,on=['bond_id','date'],how='inner',validate='1:1') for name,predictions in outputs.items()}
