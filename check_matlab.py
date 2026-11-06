"""Export real-data fixtures and compare Python with the original MATLAB helpers."""
import os

for variable in ['OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS']:
    os.environ[variable]='1'

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.io import savemat,loadmat

import config
from author_als import author_als_step,fit_author_als
from ipca import sufficient_statistics
from paper import paper_metrics
from paper_config import instruments

DIRECTORY=config.ROOT/'results'/'implementation_check'/'matlab'


def prepare():
    DIRECTORY.mkdir(parents=True,exist_ok=True)
    panel=pd.read_parquet(config.ROOT/'data'/'ml_osbap'/'model_panel.parquet')
    dates=sorted(panel.date.unique());columns=instruments('author_code')
    for label,window in [('early',dates[:36]),('late',dates[-37:-1])]:
        sample=pd.concat([g.sample(n=min(80+j,len(g)),random_state=520)
            for j,(d,g) in enumerate(panel[panel.date.isin(window)].groupby('date'))])
        moments=sufficient_statistics(sample,columns)
        x=np.stack([m['cross']/m['count'] for m in moments],axis=1)
        w=np.stack([m['gram']/m['count'] for m in moments],axis=2)
        u,s,v=np.linalg.svd(x,full_matrices=False)
        g0=u[:,:5];f0=s[:5,None]*v[:5]
        gstep,fstep=author_als_step(g0,moments)
        model=fit_author_als(moments)
        if not model['converged']:raise ValueError('Python fixture did not converge')
        test=panel[panel.date>window[-1]]
        test=test[test.date==test.date.min()].head(120)
        z=test[columns].to_numpy(float);y=test['return'].to_numpy(float)
        beta=z@model['loadings']
        realized=np.linalg.lstsq(beta,y,rcond=None)[0]
        fixture=dict(X=x,W=w,Nts=np.array([m['count'] for m in moments],dtype=float)[None,:],
            G0=g0,F0=f0,test_z=z,test_y=y[:,None],
            test_w=z.T@z/len(z),test_x=(z.T@y/len(z))[:,None])
        expected=dict(Gamma_step=gstep,F_step=fstep,Gamma=model['loadings'],Factor=model['factors'].T,
            fitted=(beta@realized)[:,None],forecast=(beta@model['factors'].mean(axis=0))[:,None],
            iterations=model['iterations'])
        if label=='early':
            p=pd.read_parquet(config.ROOT/'results'/'ml_osbap'/'paper_predictions.parquet')
            fixture['real']=p.pivot(index='bond_id',columns='date',values='return').to_numpy(float)
            fixture['fits']=p.pivot(index='bond_id',columns='date',values='contemporaneous').to_numpy(float)
            metrics=paper_metrics(p,'author_code')
            expected['metric_values']=np.array([[metrics[k] for k in
                ['total_r2','time_series_r2','cross_section_r2','relative_pricing_error']]])
        savemat(DIRECTORY/f'{label}_input.mat',fixture,do_compression=True)
        savemat(DIRECTORY/f'{label}_python.mat',expected)
    source=str(config.ROOT/'external'/'kpp_author_source').replace("'","''")
    folder=str(DIRECTORY).replace("'","''")
    script=f"""addpath('{source}');
folder='{folder}';
for label={{'early','late'}}
    name=label{{1}};
    data=load(fullfile(folder,[name '_input.mat']));
    [Gamma_step,F_step]=num_IPCA_estimate_ALS(data.G0,data.W,data.X,data.Nts);
    Gamma_Old=data.G0; F_Old=data.F0; tol=1; iter=0;
    while iter<=2000 && tol>1e-4
        [Gamma_New,F_New]=num_IPCA_estimate_ALS(Gamma_Old,data.W,data.X,data.Nts);
        tol=max([abs(Gamma_New(:)-Gamma_Old(:));abs(F_New(:)-F_Old(:))]);
        Gamma_Old=Gamma_New; F_Old=F_New; iter=iter+1;
    end
    Gamma=Gamma_New; Factor=F_New; iterations=iter;
    realized=(Gamma'*data.test_w*Gamma)\\(Gamma'*data.test_x);
    fitted=data.test_z*Gamma*realized;
    forecast=data.test_z*Gamma*mean(Factor,2);
    save(fullfile(folder,[name '_matlab.mat']),'Gamma_step','F_step','Gamma','Factor','iterations','fitted','forecast','-v7');
    if isfield(data,'real')
        mask=isfinite(data.real+data.fits);
        metric_values=[1-sum((data.real(mask)-data.fits(mask)).^2)/sum(data.real(mask).^2), ...
            r2_ts(data.real,data.fits,mask,'obs',36), ...
            r2_cs(data.real,data.fits,mask,'obs',5), ...
            alphanorm(data.real,data.fits,mask,'obs',36)];
        save(fullfile(folder,[name '_matlab.mat']),'metric_values','-append');
    end
    fprintf('Author MATLAB checked: %s, %d iterations\\n',name,iterations);
end
"""
    (DIRECTORY/'run_author_checks.m').write_text(script)
    print(DIRECTORY/'run_author_checks.m')


def compare():
    report={}
    for label in ['early','late']:
        python=loadmat(DIRECTORY/f'{label}_python.mat')
        matlab=loadmat(DIRECTORY/f'{label}_matlab.mat')
        values={name:float(np.max(np.abs(python[name]-matlab[name]))) for name in
            ['Gamma_step','F_step','Gamma','Factor','fitted','forecast']}
        if label=='early':values['metrics']=float(np.max(np.abs(python['metric_values']-matlab['metric_values'])))
        if max(values.values())>1e-7:raise AssertionError(f'MATLAB discrepancy: {label}: {values}')
        if int(python['iterations'].item())!=int(matlab['iterations'].item()):
            raise AssertionError('Python and MATLAB stopping iteration differ')
        report[label]=dict(max_abs_differences=values,iterations=int(matlab['iterations'].item()))
    report.update(status='passed',runtime='MATLAB R2023a',
        scope='Original author functions, two unbalanced real-data fixtures, single and converged ALS, next-month fits/forecasts, full individual-bond metrics',
        limit='Identical inputs verify computations. Original proprietary ICE data equivalence is not established.')
    (DIRECTORY.parent/'matlab_check.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage',choices=['prepare','compare'],required=True)
    args=parser.parse_args()
    prepare() if args.stage=='prepare' else compare()
