import hashlib
import inspect
import json
from pathlib import Path

import numpy as np
import pandas as pd

import config
import paper_config as settings
from features import CHARACTERISTICS
from ipca import fit_als,sufficient_statistics
from author_als import fit_author_als,author_als_step


def validate_metadata(metadata):
    problems=[]
    expected={'duration':'years','spread':'decimal','credit_excess_return':'decimal'}
    for field,unit in expected.items():
        if metadata.get('units',{}).get(field)!=unit:
            problems.append(f'Explicit {field} unit must be {unit}; no unit guessing')
    for field in CHARACTERISTICS:
        entry=metadata.get('characteristics',{}).get(field,{})
        if entry.get('verified_against_appendix_a') is not True or not entry.get('source'):
            problems.append(f'Unverified characteristic definition/source: {field}')
    if metadata.get('formation_information_available') is not True:
        problems.append('Formation information availability is not attested')
    if metadata.get('credit_excess_return_definition_verified') is not True:
        problems.append('Credit excess return / interest-rate hedge definition is not verified')
    if metadata.get('dts_units_and_floor_verified') is not True:
        problems.append('DtS spread units and 0.25 floor convention require explicit verification')
    return problems


def input_audit(frame,metadata):
    required=['bond_id','date','credit_excess_return']+CHARACTERISTICS
    absent=[name for name in required if name not in frame]
    nonfinite={}
    for name in ['credit_excess_return']+CHARACTERISTICS:
        if name in frame:
            values=pd.to_numeric(frame[name],errors='coerce')
            nonfinite[name]=int((~np.isfinite(values)).sum())
    all_missing=[name for name,total in nonfinite.items() if total==len(frame)]
    complete=pd.Series(True,index=frame.index)
    for name in CHARACTERISTICS:
        complete &= np.isfinite(pd.to_numeric(frame[name],errors='coerce')) if name in frame else False
    dates=pd.to_datetime(frame['date'],errors='coerce') if 'date' in frame else pd.Series(dtype='datetime64[ns]')
    problems=validate_metadata(metadata)
    problems.extend(f'Missing column: {name}' for name in absent)
    problems.extend(f'Entirely missing required input: {name}' for name in all_missing)
    expected=pd.date_range(settings.SAMPLE_START,settings.SAMPLE_END,freq='M')
    absent_months=expected.difference(pd.DatetimeIndex(dates.dropna().unique()))
    return dict(rows=len(frame),missing_columns=absent,nonfinite_counts=nonfinite,
        complete_case_characteristic_rows=int(complete.sum()),
        missing_paper_calendar_months=list(absent_months.strftime('%Y-%m')),
        entirely_missing=all_missing,first_date=str(dates.min()),last_date=str(dates.max()),
        problems=problems,ready=not problems,
        exact_data_source=metadata.get('source')=='ICE' and metadata.get('universe')=='H0A0_C0A0')


def prepare_paper_panel(frame,start=settings.SAMPLE_START,end=settings.SAMPLE_END,profile='paper_text'):
    rules=settings.parameters(profile)
    required=['bond_id','date','credit_excess_return']+CHARACTERISTICS
    missing=sorted(set(required)-set(frame))
    if missing:
        raise ValueError(f'Missing canonical paper inputs: {missing}')
    frame=frame.copy()
    frame['date']=pd.to_datetime(frame.date,errors='raise')
    if frame.bond_id.isna().any() or frame.duplicated(['bond_id','date']).any():
        raise ValueError('Missing bond identifier or duplicate bond-month')
    if not frame.date.eq(frame.date+pd.offsets.MonthEnd(0)).all():
        raise ValueError('Canonical input dates must be calendar month ends')
    for name in ['credit_excess_return']+CHARACTERISTICS:
        frame[name]=pd.to_numeric(frame[name],errors='coerce')
    valid_ratings=frame.rating.dropna()
    if not ((valid_ratings>=1)&(valid_ratings<=22)&(valid_ratings%1==0)).all():
        raise ValueError('Rating must use the verified 1-22 numerical scale')
    frame=frame.sort_values(['bond_id','date']).reset_index(drop=True)
    groups=frame.groupby('bond_id',sort=False)
    formation=groups[CHARACTERISTICS].shift()
    formation_date=groups.date.shift()
    month=frame.date.dt.year*12+frame.date.dt.month
    consecutive=month.groupby(frame.bond_id).diff().eq(1)
    complete=np.isfinite(formation.to_numpy(float)).all(axis=1)
    period=frame.date.between(pd.Timestamp(start),pd.Timestamp(end))
    eligible=consecutive & complete & period & np.isfinite(frame.credit_excess_return)
    spread_ok=formation.spread.between(rules['min_spread_decimal'],settings.MAX_SPREAD_DECIMAL)
    duration_ok=formation.duration.ge(settings.MIN_DURATION_YEARS)
    selected=eligible & spread_ok & duration_ok
    panel=frame.loc[selected,['bond_id','date','credit_excess_return']].copy()
    panel['formation_date']=formation_date[selected]
    panel['formation_duration']=formation.loc[selected,'duration']
    panel['formation_spread']=formation.loc[selected,'spread']
    panel['formation_face_value']=formation.loc[selected,'face_value']
    for name in ['maturity_years','ff30_industry']:
        if name in frame:
            panel[f'formation_{name}']=groups[name].shift()[selected]
    panel['dts_scale']=(panel.formation_duration*panel.formation_spread*rules['dts_multiplier']).clip(lower=settings.DTS_FLOOR)
    panel['return']=panel.credit_excess_return/panel.dts_scale
    panel[CHARACTERISTICS]=formation.loc[selected,CHARACTERISTICS]
    before_month_screen=len(panel)
    if profile=='author_code':
        counts=panel.groupby('date').bond_id.transform('size')
        panel=panel[counts>=rules['minimum_cross_section']].copy()
        for name in ['book_leverage','market_leverage','turnover_volatility']:
            panel[name]=-panel[name]
    for name in CHARACTERISTICS:
        ranks=panel.groupby('date')[name].rank(method='average')
        counts=panel.groupby('date')[name].transform('size')
        denominator=ranks.groupby(panel.date).transform('max')-1 if profile=='author_code' else counts-1
        panel[name]=((ranks-1)/denominator-.5).where(denominator>0,0.)
    panel['constant']=1.
    audit=dict(input_rows=len(frame),target_period_rows=int(period.sum()),
        missing_previous_calendar_month=int((period & ~consecutive).sum()),
        missing_formation_characteristics=int((period & consecutive & ~complete).sum()),
        missing_target_return=int((period & ~np.isfinite(frame.credit_excess_return)).sum()),
        spread_excluded=int((eligible & ~spread_ok).sum()),
        duration_excluded=int((eligible & spread_ok & ~duration_ok).sum()),
        retained_rows=len(panel),retained_months=panel.date.nunique(),
        month_size_screen_excluded=before_month_screen-len(panel),
        instruments=settings.instruments(profile),profile=profile,imputed_values=0)
    return panel.reset_index(drop=True),audit


def check_calendar(panel,start=settings.SAMPLE_START,end=settings.SAMPLE_END):
    expected=pd.date_range(start,end,freq='ME') if int(pd.__version__.split('.')[0])>=3 else pd.date_range(start,end,freq='M')
    actual=pd.DatetimeIndex(sorted(panel.date.unique()))
    absent=expected.difference(actual)
    if len(absent):
        raise ValueError(f'Paper calendar has missing model months; never compress the timeline: {list(absent.strftime("%Y-%m"))}')


def paper_metrics(predictions,profile='paper_text'):
    rules=settings.parameters(profile)
    required=['bond_id','date','return','contemporaneous']
    if not set(required)<=set(predictions) or predictions.empty:
        raise ValueError('Metrics require nonempty complete predictions')
    if not np.isfinite(predictions[['return','contemporaneous']].to_numpy(float)).all():
        raise ValueError('Nonfinite metric observations')
    output=predictions.copy()
    for name in ['return','contemporaneous','forecast']:
        if name in output:
            output[name]=output[name].astype('float64')
    output['residual']=output['return']-output.contemporaneous
    output['squared_error']=output.residual**2
    output['squared_return']=output['return']**2
    denominator=float(output.squared_return.sum())
    if denominator<=0:
        raise ValueError('Zero-return metric denominator')
    assets=output.groupby('bond_id').agg(count=('return','size'),error=('squared_error','sum'),
        squared=('squared_return','sum'),alpha=('residual','mean'),mean_return=('return','mean'))
    dates=output.groupby('date').agg(error=('squared_error','sum'),squared=('squared_return','sum'),count=('return','size'))
    assets=assets[assets['count']>rules['metric_min_asset_observations']]
    dates=dates[dates['count']>rules['metric_min_cross_section']]
    if assets.empty or dates.empty:
        raise ValueError('Insufficient observations under the profile metric minT/minN rules')
    if (assets.squared<=0).any() or (dates.squared<=0).any() or np.sum(assets.mean_return**2)<=0:
        raise ValueError('Undefined per-asset, per-month or mean-return denominator')
    result=dict(total_r2=float(1-output.squared_error.sum()/denominator),
        time_series_r2=float(np.average(1-assets.error/assets.squared,weights=assets['count'])),
        cross_section_r2=float(np.average(1-dates.error/dates.squared,
            weights=dates['count'] if rules['cs_weight']=='observations' else np.ones(len(dates)))),
        relative_pricing_error=float(np.sum(assets.alpha**2*(assets['count'] if rules['rpe_weight']=='observations' else 1))/
            np.sum(assets.mean_return**2*(assets['count'] if rules['rpe_weight']=='observations' else 1))),
        rows=len(output),months=output.date.nunique(),assets=len(assets))
    if 'forecast' in output:
        result['supplemental_forecast_r2']=float(1-np.sum((output['return']-output.forecast)**2)/denominator)
    return result


def managed_predictions(panel,predictions,profile='paper_text'):
    columns=settings.instruments(profile)
    merged=panel[['bond_id','date']+columns].merge(predictions,
        on=['bond_id','date'],how='inner',validate='1:1')
    frames=[]
    for date,group in merged.groupby('date',sort=True):
        weights=group[columns].to_numpy(float).T/len(group)
        output=pd.DataFrame(dict(bond_id=columns,date=date,
            **{'return':weights@group['return'].to_numpy(float)},
            contemporaneous=weights@group.contemporaneous.to_numpy(float),
            forecast=weights@group.forecast.to_numpy(float)))
        frames.append(output)
    return pd.concat(frames,ignore_index=True)


def evaluate_paper(panel,directory,profile='paper_text',experiment_specification=None):
    directory=Path(directory)
    directory.mkdir(parents=True,exist_ok=True)
    columns=settings.instruments(profile)
    specification=settings.specification(profile)
    if experiment_specification is not None:
        specification.update(experiment_specification)
    if panel.duplicated(['bond_id','date']).any() or not np.isfinite(panel[columns+['return']].to_numpy(float)).all():
        raise ValueError('Paper model requires unique, finite complete-case observations')
    moments=sufficient_statistics(panel,columns)
    if len(moments)<=settings.INITIAL_TRAIN_MONTHS:
        raise ValueError('At least 36 training calendar months and one test month required')
    dates=pd.DatetimeIndex([item['date'] for item in moments])
    if profile=='paper_text' and not dates.equals(pd.date_range(dates[0],dates[-1],freq='M')):
        raise ValueError('Missing calendar month in paper model panel')
    fingerprint=hashlib.sha256(pd.util.hash_pandas_object(panel,index=False).values.tobytes()
        +json.dumps(specification,sort_keys=True).encode()
        +inspect.getsource(evaluate_paper).encode()+inspect.getsource(fit_als).encode()
        +inspect.getsource(paper_metrics).encode()+inspect.getsource(managed_predictions).encode()
        +inspect.getsource(fit_author_als).encode()+inspect.getsource(author_als_step).encode()).hexdigest()
    checkpoint=directory/'paper_model.checkpoint.json'
    outputs=['paper_predictions.parquet','paper_metrics.json','managed_predictions.parquet','als_diagnostics.csv']
    if checkpoint.exists() and all((directory/name).exists() for name in outputs):
        if json.loads(checkpoint.read_text())['signature']==fingerprint:
            print('Paper model checkpoint reused',flush=True)
            return json.loads((directory/'paper_metrics.json').read_text())
    predictions=[]
    diagnostics=[]
    initial=None
    previous_scores=None
    for position in range(settings.INITIAL_TRAIN_MONTHS,len(moments)):
        train=moments[:position]
        for item in train:
            if np.linalg.matrix_rank(item['gram'])<settings.FACTORS:
                raise ValueError(f'Fewer than five identified instrument directions at {item["date"]}; no column deletion permitted')
        model=fit_author_als(train,factors=settings.FACTORS,initial=initial,previous_scores=previous_scores)
        diagnostics.append(dict(date=str(moments[position]['date']),iterations=model['iterations'],converged=model['converged'],loss=model['loss']))
        pd.DataFrame(diagnostics).to_csv(directory/'als_diagnostics.csv',index=False)
        if not model['converged']:
            raise RuntimeError('Paper ALS did not converge; no automatic data exclusion or regularization')
        initial=model['loadings']
        previous_scores=model['factors']
        test=panel[panel.date==moments[position]['date']]
        beta=test[columns].to_numpy(float)@initial
        if np.linalg.matrix_rank(beta)<settings.FACTORS:
            raise ValueError('Test-month betas do not identify five factors')
        realized=np.linalg.lstsq(beta,test['return'].to_numpy(float),rcond=None)[0]
        output=test[['bond_id','date','return']].copy()
        output['contemporaneous']=beta@realized
        output['forecast']=beta@model['factors'].mean(axis=0)
        predictions.append(output)
        if position%12==0:
            print(f'Paper K=5: {position}/{len(moments)} months',flush=True)
    predictions=pd.concat(predictions,ignore_index=True)
    managed=managed_predictions(panel,predictions,profile)
    metrics=dict(individual_bonds=paper_metrics(predictions,profile),managed_portfolios=paper_metrics(managed,profile),
        first_oos_month=str(predictions.date.min()),last_oos_month=str(predictions.date.max()),
        specification=specification,
        solver=specification['solver'],
        missing_exhibits=['25 size/maturity portfolios','28 industry portfolios','MKT/BBW/FF rolling-benchmark comparison','Tangency portfolio and transaction-cost tables'])
    predictions.to_parquet(directory/'paper_predictions.parquet',index=False)
    managed.to_parquet(directory/'managed_predictions.parquet',index=False)
    (directory/'paper_metrics.json').write_text(json.dumps(metrics,indent=2))
    checkpoint.write_text(json.dumps(dict(signature=fingerprint),indent=2))
    return metrics


def run_paper(input_path,metadata_path,audit_only=False,profile='paper_text',factor_path=None):
    revision='author_code' if profile=='author_code' else 'paper'
    config.RESULTS.mkdir(parents=True,exist_ok=True)
    (config.RESULTS/'paper_specification.json').write_text(json.dumps(settings.specification(profile),indent=2))
    input_path=Path(input_path)
    metadata_path=Path(metadata_path)
    metadata=json.loads(metadata_path.read_text()) if metadata_path.exists() else {}
    if not input_path.exists():
        report=dict(status='blocked',input=str(input_path),reason='Canonical paper input is absent; no proxy fallback',specification=settings.specification(profile))
        candidates={}
        for candidate_revision in ['osbap_stable','repair_v2']:
            path=config.ROOT/'data'/candidate_revision/'characteristics_unlagged.parquet'
            if path.exists():
                candidates[candidate_revision]=input_audit(pd.read_parquet(path),{})
        report['available_input_audits']=candidates
    else:
        frame=pd.read_parquet(input_path)
        report=input_audit(frame,metadata)
        report.update(status='ready' if report['ready'] else 'blocked',input=str(input_path),metadata=str(metadata_path))
    audit_path=config.RESULTS/'paper_input_audit.json'
    audit_path.write_text(json.dumps(report,indent=2))
    if report['status']=='blocked':
        (config.RESULTS/'run_status.json').write_text(json.dumps(dict(status='blocked',revision=revision,audit=str(audit_path)),indent=2))
        if audit_only:
            return report
        raise ValueError(f'Paper data contract not satisfied. See {audit_path}')
    if audit_only:
        return report
    panel,sample_audit=prepare_paper_panel(frame,profile=profile)
    (config.RESULTS/'paper_sample_audit.json').write_text(json.dumps(sample_audit,indent=2))
    try:
        if profile=='paper_text':
            check_calendar(panel)
    except ValueError as error:
        report.update(status='blocked',reason=str(error))
        audit_path.write_text(json.dumps(report,indent=2))
        (config.RESULTS/'run_status.json').write_text(json.dumps(dict(status='blocked',revision=revision,audit=str(audit_path)),indent=2))
        raise
    (config.RESULTS/'run_status.json').write_text(json.dumps(dict(status='running',revision=revision),indent=2))
    panel.to_parquet(config.PROCESSED/'paper_model_panel.parquet',index=False)
    metrics=evaluate_paper(panel,config.RESULTS,profile)
    factor_path=Path(factor_path) if factor_path is not None else config.ROOT/'data'/'paper_factors.parquet'
    if factor_path.exists() and metadata.get('benchmark_factors_verified') is True:
        from paper_benchmarks import compare_observable_models,FACTOR_COLUMNS
        factors=pd.read_parquet(factor_path)
        factor_columns=FACTOR_COLUMNS['BBW']+FACTOR_COLUMNS['FF']
        if not set(['date']+factor_columns)<=set(factors):
            raise ValueError('Verified BBW and FF5 columns required; no benchmark substitution')
        factors['date']=pd.to_datetime(factors.date)
        factor_dates=factors.loc[np.isfinite(factors[factor_columns]).all(axis=1),'date']
        comparison_panel=panel[panel.date.isin(factor_dates)]
        comparison_directory=config.RESULTS/'comparison_refit'
        evaluate_paper(comparison_panel,comparison_directory,profile)
        predictions=pd.read_parquet(comparison_directory/'paper_predictions.parquet')
        comparisons=compare_observable_models(comparison_panel,predictions,factors)
        benchmark_metrics={}
        for name,output in comparisons.items():
            output.to_parquet(config.RESULTS/f'benchmark_{name}.parquet',index=False)
            benchmark_metrics[name]=paper_metrics(output,profile)
        (config.RESULTS/'benchmark_metrics.json').write_text(json.dumps(benchmark_metrics,indent=2))
        benchmark_status=dict(status='completed',scope='Individual bonds; IPCA refit on shared factor-date estimation window',
            models=list(comparisons),comparison_start=settings.COMPARISON_START,comparison_end=settings.COMPARISON_END)
    else:
        benchmark_status=dict(status='blocked',reason='Verified FF5 and original BBW monthly factor data required; no FF3+UMD substitution',input=str(factor_path))
    (config.RESULTS/'benchmark_status.json').write_text(json.dumps(benchmark_status,indent=2))
    if benchmark_status['status']=='completed':
        metrics['missing_exhibits']=[item for item in metrics['missing_exhibits'] if item!='MKT/BBW/FF rolling-benchmark comparison']
        metrics['missing_exhibits'].append('Managed-portfolio benchmark comparisons')
    metrics['benchmark_status']=benchmark_status
    (config.RESULTS/'paper_metrics.json').write_text(json.dumps(metrics,indent=2))
    (config.RESULTS/'run_status.json').write_text(json.dumps(dict(status='completed',revision=revision,
        configuration='Table IV individual/managed zero-alpha K=5',exact_data_match=report['exact_data_source'],
        benchmark_status=benchmark_status,
        remaining_exhibits=metrics['missing_exhibits']),indent=2))
    return metrics
