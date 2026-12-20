"""ICE-derived ranked ML features with OSBAP returns: an explicit adaptation."""
import csv
import hashlib
import importlib
import io
import json
import pickle
import urllib.request
import zipfile
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

import config
import paper_config as settings
from features import CHARACTERISTICS
from paper import evaluate_paper, paper_metrics
from paper_benchmarks import compare_observable_models


FEATURE_MAP = dict(zip(CHARACTERISTICS, [
    '1_age', '2_coupon', '3_faceval', '4_book_prc', '5_debt_ebitda',
    '6_duration', 'ret_6_1', '8_ni_me', '9_me', '10_eqtyvol',
    '11_totaldebt', '12_mom6', '13_mom6ind', '14_mom6xrtg', '15_book_lev',
    '16_mkt_lev', '17_turnvol', '18_spread', '19_oper_lvg', '20_gp_at',
    '21_chg_gp_at', '22_rating', '23_D2D', '24_skew', '25_mom6mspread',
    '26_spr_to_d2d', '27_volatility', '28_VaR', '29_vixbeta']))
FF_URL = 'https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_5_Factors_2x3_CSV.zip'
PROVIDER_IMPUTATION = ('Provider states missing characteristics are replaced by the monthly cross-sectional '
    'median before ranking. Finite released scores do not identify original complete cases.')
PROVIDER_METHODS_URL = 'https://www.cesarerobotti.com/wp-content/uploads/2024/10/DNR_Bond_Anomalies.pdf'
PICKLE_GLOBALS = {
    'pandas.core.frame': {'DataFrame'},
    'pandas.core.internals.managers': {'BlockManager'},
    'pandas._libs.internals': {'_unpickle_block'},
    'pandas._libs.arrays': {'__pyx_unpickle_NDArrayBacked'},
    'pandas.core.arrays.datetimes': {'DatetimeArray'},
    'numpy': {'dtype', 'ndarray'}, 'numpy.core.multiarray': {'_reconstruct'},
    'builtins': {'slice'}, 'pandas.core.indexes.base': {'_new_Index', 'Index'},
    'pandas.core.indexes.range': {'RangeIndex'},
}


class DataFrameUnpickler(pickle.Unpickler):
    """Allow the inspected pandas/numpy serialization helpers, not arbitrary globals."""
    def find_class(self, module, name):
        if name not in PICKLE_GLOBALS.get(module, set()):
            raise pickle.UnpicklingError(f'Unsupported pickle global: {module}.{name}')
        return getattr(importlib.import_module(module), name)


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def load_features(path, directory):
    path, directory = Path(path), Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    signature = dict(path=str(path.resolve()), size=path.stat().st_size,
                     mtime_ns=path.stat().st_mtime_ns, mapping=FEATURE_MAP)
    marker, output = directory/'ml_features.checkpoint.json', directory/'ml_features.parquet'
    if marker.exists() and output.exists():
        saved = json.loads(marker.read_text())
        if saved['input'] == signature:
            audit=saved['audit']
            audit.update(provider_imputation=PROVIDER_IMPUTATION,provider_methods_url=PROVIDER_METHODS_URL)
            return pd.read_parquet(output), audit
    with path.open('rb') as stream:
        frame = DataFrameUnpickler(stream).load()
    if not isinstance(frame, pd.DataFrame):
        raise ValueError('ML pickle must contain a DataFrame')
    missing = sorted(set(['date', 'cusip', 'RATING_NUM', 'ice_idx'] + list(FEATURE_MAP.values())) - set(frame))
    if missing:
        raise ValueError(f'Missing ML input fields: {missing}')
    selected = frame[['date', 'cusip', 'RATING_NUM', 'ice_idx'] + list(FEATURE_MAP.values())].copy()
    audit = dict(rows=len(frame), columns=len(frame.columns), first_date=str(frame.date.min()),
        last_date=str(frame.date.max()), source_sha256=sha256(path), feature_map=FEATURE_MAP,
        source='https://openbondassetpricing.com/machine-learning-data/',
        provider_imputation=PROVIDER_IMPUTATION,provider_methods_url=PROVIDER_METHODS_URL,
        equity_momentum_mapping='ret_6_1 follows the authors JF2_pubdata.m WRDS map; full vendor formula audit pending',
        predictor_selection='Only explicit 29 features; all supplied ML forecasts excluded',
        source_ice_indices=frame.ice_idx.value_counts(dropna=False).to_dict(),
        finite_counts={name:int(np.isfinite(pd.to_numeric(frame[source],errors='coerce')).sum())
                       for name,source in FEATURE_MAP.items()})
    del frame
    selected = selected.rename(columns={'cusip':'bond_id', 'date':'formation_date',
        'RATING_NUM':'formation_rating', **{v:k for k,v in FEATURE_MAP.items()}})
    selected['formation_date'] = pd.to_datetime(selected.formation_date).astype('datetime64[ns]')
    selected['bond_id'] = selected.bond_id.astype(str).str.strip()
    validate_scores(selected)
    selected.to_parquet(output.with_suffix('.partial.parquet'),index=False)
    output.with_suffix('.partial.parquet').replace(output)
    marker.write_text(json.dumps(dict(input=signature,audit=audit),indent=2))
    return selected, audit


def validate_scores(frame):
    required = ['bond_id','formation_date','formation_rating'] + CHARACTERISTICS
    if not set(required) <= set(frame):
        raise ValueError('Missing ML identifiers, date, rating or score columns')
    if frame.bond_id.isna().any() or frame.bond_id.eq('').any():
        raise ValueError('Missing bond identifier')
    if frame.duplicated(['bond_id','formation_date']).any():
        raise ValueError('Duplicate ML bond formation month')
    dates = pd.to_datetime(frame.formation_date)
    if dates.isna().any() or not dates.eq(dates + pd.offsets.MonthEnd(0)).all():
        raise ValueError('ML formation dates must be month ends')
    scores=frame[CHARACTERISTICS].to_numpy(float)
    if (np.isinf(scores)).any() or (np.abs(scores[np.isfinite(scores)]) > 1+1e-10).any():
        raise ValueError('Expected provider-ranked scores in [-1,1], never raw characteristics')
    rating=pd.to_numeric(frame.formation_rating,errors='coerce')
    if not (rating.between(1,22) & rating.eq(np.floor(rating))).all():
        raise ValueError('Raw formation rating must be integral 1-22')


def read_monthly(path):
    required=['cusip','date','ret_vw','tret','md_dur','cs','sig_dt','dt_s','dt_e']
    with duckdb.connect() as connection:
        available={row[0] for row in connection.execute('DESCRIBE SELECT * FROM read_parquet(?)',[str(path)]).fetchall()}
        if not set(required)<=available:
            raise ValueError(f'OSBAP monthly columns missing: {set(required)-available}')
        frame=connection.execute('SELECT '+','.join(required)+' FROM read_parquet(?)',[str(path)]).fetchdf()
    for name in ['date','sig_dt','dt_s','dt_e']:
        frame[name]=pd.to_datetime(frame[name]).astype('datetime64[ns]')
    if frame.duplicated(['cusip','date']).any():
        raise ValueError('Duplicate OSBAP bond-months')
    if frame.cusip.isna().any():
        raise ValueError('Missing OSBAP bond ID')
    return frame


def prepare_ml_panel(scores, monthly, end=config.END, dts_multiplier=4.25):
    """Join formation t to target t+1 explicitly, without row shifts or re-ranking."""
    validate_scores(scores)
    if dts_multiplier <= 0:
        raise ValueError('DtS conversion must be positive')
    source=scores.copy()
    source['date']=source.formation_date+pd.offsets.MonthEnd(1)
    source=source[source.date.le(pd.Timestamp(end))].copy()
    if monthly.duplicated(['cusip','date']).any():
        raise ValueError('Duplicate OSBAP bond-months')
    formation=monthly[['cusip','date','md_dur','cs','sig_dt']].rename(columns={
        'cusip':'bond_id','date':'formation_date','md_dur':'formation_duration',
        'cs':'formation_spread','sig_dt':'formation_signal_date'})
    target=monthly[['cusip','date','ret_vw','tret','dt_s','dt_e']].rename(columns={'cusip':'bond_id'})
    panel=source.merge(formation,on=['bond_id','formation_date'],how='left',validate='1:1',indicator='raw_join')
    panel=panel.merge(target,on=['bond_id','date'],how='left',validate='1:1',indicator='return_join')
    complete=np.isfinite(panel[CHARACTERISTICS].to_numpy(float)).all(axis=1)
    raw=np.isfinite(panel[['formation_duration','formation_spread']].to_numpy(float)).all(axis=1)
    historical=panel.formation_signal_date.notna() & panel.formation_signal_date.le(panel.formation_date)
    realized=np.isfinite(panel[['ret_vw','tret']].to_numpy(float)).all(axis=1)
    prior_month=panel.dt_s.dt.to_period('M').eq(panel.formation_date.dt.to_period('M'))
    # Dates alone cannot establish the order of two events on the same day.
    start=panel.dt_s.dt.normalize()
    signal=panel.formation_signal_date.dt.normalize()
    finish=panel.dt_e.dt.normalize()
    endpoint=finish.gt(start) & finish.le(panel.date)
    in_target_month=finish.gt(panel.formation_date)
    # Freeze eligibility before conditioning on next month's prices or returns.
    duration=panel.formation_duration.ge(settings.MIN_DURATION_YEARS)
    spread=panel.formation_spread.between(.002,.20)
    formation_filters=[('formation_rows_in_period',np.ones(len(panel),dtype=bool)),
        ('complete_29_scores',complete),('raw_formation_analytics',raw),
        ('formation_signal_available',historical),('duration_at_least_quarter_year',duration),
        ('spread_20_to_2000_bps',spread)]
    target_filters=[('return_previous_month_start',prior_month),
        ('start_strictly_after_signal',start.gt(signal)),
        ('end_in_target_month_after_start',endpoint & in_target_month),
        ('finite_target_return',realized)]
    keep=np.ones(len(panel),dtype=bool)
    attrition=[]
    def apply_filters(mask, filters):
        mask=mask.copy()
        for name,condition in filters:
            before=int(mask.sum())
            mask &= np.asarray(condition,dtype=bool)
            attrition.append(dict(step=name,retained=int(mask.sum()),removed=before-int(mask.sum())))
        return mask

    eligible=apply_filters(keep,formation_filters)
    keep=apply_filters(eligible,target_filters)

    def count(mask):
        return int((eligible & mask).sum())

    # Overlapping diagnostics, separate from the sequential attrition counts.
    weekend=panel.formation_date.dt.weekday.ge(5)
    friday=start.dt.weekday.eq(4) & (panel.formation_date-start).dt.days.between(1,2)
    timing=dict(formation_candidates=int(eligible.sum()),
        missing_next_month_row=count(panel.return_join.eq('left_only')),
        missing_start=count(start.isna()),missing_end=count(finish.isna()),
        missing_or_nonfinite_return=count(~realized),
        start_before_signal=count(start.lt(signal)),start_same_day=count(start.eq(signal)),
        end_before_signal=count(finish.lt(signal)),
        end_on_or_before_formation_month_end=count(finish.le(panel.formation_date)),
        calendar_only_rows=count(prior_month & endpoint & realized),
        rejected_by_date_guard=count(prior_month & endpoint & realized &
                                     ~(start.gt(signal) & in_target_month)),
        friday_before_weekend_month_end_retained_before_size_screen=count(friday & weekend & keep),
        stale_quote_count=None,first_executable_price_time=None,
        latest_release_time_across_29_features=None)
    panel=panel.loc[keep].copy()
    sizes=panel.groupby('date').bond_id.transform('size')
    small=int(sizes.lt(30).sum())
    panel=panel.loc[sizes.ge(30)].copy()
    for name in CHARACTERISTICS:
        panel[name]=panel[name]/2
    panel['constant']=1.
    panel['credit_excess_return']=panel.ret_vw-panel.tret
    panel['dts_scale']=(panel.formation_duration*panel.formation_spread*dts_multiplier).clip(lower=.25)
    panel['return']=panel.credit_excess_return/panel.dts_scale
    panel=panel.drop(columns=['raw_join','return_join']).sort_values(['date','bond_id']).reset_index(drop=True)
    if panel.empty:
        raise ValueError('No eligible joined observations')
    audit=dict(attrition=attrition,timing=timing,monthly_size_screen_removed=small,retained=len(panel),
        months=panel.date.nunique(),bonds=panel.bond_id.nunique(),
        first_month=str(panel.date.min()),last_month=str(panel.date.max()),
        scores_complete_after_join=int(np.isfinite(panel[CHARACTERISTICS].to_numpy(float)).all(axis=1).sum()),
        dts_floor_share=float(panel.dts_scale.eq(.25).mean()),
        target_start_before_formation_month_end=int(panel.dt_s.lt(panel.formation_date).sum()),
        target_end_before_calendar_month_end=int(panel.dt_e.lt(panel.date).sum()),
        max_absolute_unscaled_return=float(panel.credit_excess_return.abs().max()),
        imputed_values=0,reranked_values=0)
    return panel,audit


def load_ff5(directory):
    directory=Path(directory)
    path=directory/'F-F_Research_Data_5_Factors_2x3_CSV.zip'
    if not path.exists():
        with urllib.request.urlopen(FF_URL,timeout=60) as response:
            content=response.read()
        path.write_bytes(content)
    with zipfile.ZipFile(path) as archive:
        member=next(name for name in archive.namelist() if name.lower().endswith('.csv'))
        text=archive.read(member).decode('utf-8-sig')
    rows=[]
    for row in csv.reader(io.StringIO(text)):
        if len(row)>=7 and row[0].strip().isdigit() and len(row[0].strip())==6:
            rows.append([row[0].strip()]+[float(v)/100 for v in row[1:7]])
    factors=pd.DataFrame(rows,columns=['month','mktrf','smb','hml','rmw','cma','rf'])
    factors['date']=pd.to_datetime(factors.month,format='%Y%m')+pd.offsets.MonthEnd(0)
    if factors.empty or factors.duplicated('date').any():
        raise ValueError('Invalid official FF5 monthly data')
    provenance=dict(url=FF_URL,archive_sha256=sha256(path),units='Published percent divided by 100',
        vintage_note='Downloaded current official history; not a frozen 2023 paper vintage')
    return factors.drop(columns='month'),provenance


def run_ml(input_path, stage='all'):
    processed, results=config.PROCESSED,config.RESULTS
    processed.mkdir(parents=True,exist_ok=True)
    results.mkdir(parents=True,exist_ok=True)
    (results/'run_status.json').write_text(json.dumps(dict(status='running',revision='ml_osbap')))
    try:
        scores,source_audit=load_features(input_path,processed)
        monthly=read_monthly(config.ROOT/'external'/'main_panel_2025.parquet')
        panel,sample_audit=prepare_ml_panel(scores,monthly)
        specification=dict(experiment='ml_osbap',exact_paper_replication=False,
            sample_start=sample_audit['first_month'],sample_end=sample_audit['last_month'],
            source_feature_calendar=[source_audit['first_date'],source_audit['last_date']],
            instruments=settings.instruments('author_code'),feature_map=FEATURE_MAP,
            rank='Preserve provider scores, divide [-1,1] by two; do not rank again or flip signs',
            sign_flips=[],missing='Require finite released scores; provider already median-imputed. No further imputation or instrument deletion.',
            provider_imputation=PROVIDER_IMPUTATION,provider_methods_url=PROVIDER_METHODS_URL,
            target='OSBAP (ret_vw - tret) / max(formation md_dur * formation cs * 4.25, 0.25)',
            formation='Start strictly after recorded signal day in formation month. End in next month.',
            raw_analytics='OSBAP modified duration and Treasury credit spread; not ICE spread duration/OAS',
            universe='Provider ICE-index feature sample intersected with OSBAP returns and analytics screens',
            calendar='Available joint 2002+ sample, ending 2020-12 to match the paper end date',
            initial_train_months=36,factors=5,alpha=False,
            solver=settings.specification('author_code')['solver'],
            metrics_profile='author_code observation weights and minimum-history rules',
            known_feature_definition_differences={
                'bond_age':'Provider 1_age is years since issuance divided by original tenor; KPP Appendix A specifies years',
                'industry_momentum':'Provider 13_mom6ind is FF17 portfolio momentum, not the article industry-adjusted bond momentum'},
            limitations=['Different ICE-feature/OSBAP-return vintages and source-defined ranks',
                'Known age and industry-momentum definition differences; same column labels do not establish equivalence',
                'Provider median-imputed characteristics; original raw complete-case mask is unavailable',
                'Exact per-feature original-paper formula equivalence not certified',
                'Raw OSBAP analytics substituted for proprietary ICE analytics',
                'Stale transaction endpoints may precede formation/end month dates; forecast is not a certified executable strategy',
                'No 1999-2002 early paper history; no original ICE target returns'])
        for name,report in [('source_audit',source_audit),('sample_audit',sample_audit),('experiment_specification',specification)]:
            (results/f'{name}.json').write_text(json.dumps(report,indent=2))
        panel.to_parquet(processed/'model_panel.parquet',index=False)
        panel.groupby('date').size().rename('bonds').to_csv(results/'monthly_sample_counts.csv')
        if stage in ['audit','features']:
            output=dict(status='prepared',sample=sample_audit)
        else:
            metrics=evaluate_paper(panel,results,profile='author_code',experiment_specification=specification)
            predictions=pd.read_parquet(results/'paper_predictions.parquet')
            factors,provenance=load_ff5(config.ROOT/'external')
            comparisons=compare_observable_models(panel,predictions,factors,models=['MKT','FF'])
            benchmark_metrics={name:paper_metrics(frame,'author_code') for name,frame in comparisons.items()}
            for name,frame in comparisons.items():
                frame.to_parquet(results/f'benchmark_{name}.parquet',index=False)
            report=dict(models=benchmark_metrics,factor_provenance=provenance,
                scope='Individual bonds on common observations, comparison period ending 2019-12',
                missing=['Original-vintage BBW four-factor series','Managed/size-maturity/industry benchmark comparisons'])
            (results/'benchmark_metrics.json').write_text(json.dumps(report,indent=2))
            metrics['benchmark_status']=dict(status='partial',completed=['MKT','FF5','IPCA'],missing=['BBW'])
            metrics['missing_exhibits']=['Original BBW comparison','Managed-portfolio observable benchmarks',
                '25 size/maturity and industry test assets','K sweep, alpha bootstrap and investment/cost tables']
            (results/'paper_metrics.json').write_text(json.dumps(metrics,indent=2))
            output=dict(status='completed',revision='ml_osbap',exact_paper_replication=False,
                sample=sample_audit,individual_bonds=metrics['individual_bonds'],benchmarks=benchmark_metrics)
        (results/'run_status.json').write_text(json.dumps(output,indent=2))
        return output
    except Exception as error:
        (results/'run_status.json').write_text(json.dumps(dict(status='failed',revision='ml_osbap',reason=str(error)),indent=2))
        raise
