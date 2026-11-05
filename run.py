import argparse
import json
import os
import traceback
from pathlib import Path

os.environ.setdefault('OPENBLAS_NUM_THREADS','6')
os.environ.setdefault('OMP_NUM_THREADS','6')
os.environ.setdefault('VECLIB_MAXIMUM_THREADS','6')

import pandas as pd

import config
from core import inventory
from etl import open_database,trace_ingest,clean_trace,bond_months
from features import stock_features,accounting_features,macro_features,build_linked_panel,build_characteristics
from ipca import prepare_panel,evaluate
from repair_trace import clean_trace_event_scope
from osbap import build_vendor_features,compare_returns
from paper import run_paper


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--stage',choices=['inventory','audit','trace','features','model','all'],default='all')
    parser.add_argument('--revision',choices=['paper','author_code','baseline','repair_v2','osbap_v1','osbap_stable','ml_osbap'],default='paper')
    parser.add_argument('--ml-input',type=Path,default=config.RAW/'OSBAP_ML_Panel_Oct_2024.pkl')
    parser.add_argument('--paper-input',type=Path,default=config.ROOT/'data'/'paper_input.parquet')
    parser.add_argument('--paper-metadata',type=Path,default=config.ROOT/'data'/'paper_input.metadata.json')
    parser.add_argument('--paper-factors',type=Path,default=config.ROOT/'data'/'paper_factors.parquet')
    args=parser.parse_args()
    if args.revision=='ml_osbap':
        if args.stage in ['trace','inventory']:
            parser.error('ML route accepts audit, features, model or all')
        from ml_osbap import run_ml
        config.PROCESSED=config.ROOT/'data'/'ml_osbap'
        config.RESULTS=config.ROOT/'results'/'ml_osbap'
        print(json.dumps(run_ml(args.ml_input,args.stage),indent=2))
        return
    if args.revision in ['paper','author_code']:
        if args.stage in ['trace','features']:
            parser.error('Paper mode requires a canonical verified input; use legacy revisions explicitly for exploratory ETL')
        config.PROCESSED=config.ROOT/'data'/args.revision
        config.RESULTS=config.ROOT/'results'/args.revision
        config.PROCESSED.mkdir(parents=True,exist_ok=True)
        result=run_paper(args.paper_input,args.paper_metadata,audit_only=args.stage in ['audit','inventory'],
            profile='author_code' if args.revision=='author_code' else 'paper_text',factor_path=args.paper_factors)
        print(json.dumps(result,indent=2))
        return
    if args.stage=='audit':
        parser.error('--stage audit is for --revision paper')
    if args.revision.startswith('osbap') and args.stage=='trace':
        parser.error('Use --revision repair_v2 --stage trace for local TRACE reconciliation')
    if args.revision!='baseline':
        config.PROCESSED=config.PROCESSED/args.revision
        config.RESULTS=config.RESULTS/args.revision
    config.RETURN_LABEL='OSBAP published ret_vw minus published duration-matched tret; not ICE' if args.revision.startswith('osbap') else 'Unscaled local approximate credit excess return; not ICE'
    config.STABLE_HISTORY=args.revision in ['repair_v2','osbap_stable']
    config.RESULTS.mkdir(parents=True,exist_ok=True)
    config.PROCESSED.mkdir(parents=True,exist_ok=True)
    report=inventory(config.RAW)
    (config.RESULTS/'inventory.json').write_text(json.dumps(report,indent=2))
    if report['errors']:
        raise RuntimeError(report['errors'])
    if args.stage=='inventory':
        print(f'{len(report["files"])} files inspected')
        return
    with open_database() as connection:
        if args.stage in ['trace','all'] and not args.revision.startswith('osbap'):
            paths=trace_ingest(connection)
            cleaner=clean_trace_event_scope if args.revision=='repair_v2' else clean_trace
            prices=bond_months(connection,cleaner(connection,paths))
        else:
            prices=config.PROCESSED/'bond_month_prices.parquet'
        if args.stage in ['features','all']:
            if args.revision.startswith('osbap'):
                print(compare_returns(connection))
                frame=build_vendor_features(connection)
            else:
                stock=stock_features(connection)
                annual,quarterly=accounting_features(connection)
                macro=macro_features(connection)
                frame=build_linked_panel(connection,prices,stock,annual,quarterly,macro)
                frame=build_characteristics(frame)
        elif args.stage=='model':
            frame=pd.read_parquet(config.PROCESSED/'characteristics_unlagged.parquet')
        if args.stage in ['model','all']:
            panel,columns=prepare_panel(frame)
            print(evaluate(panel,columns))
    (config.RESULTS/'run_status.json').write_text(json.dumps(dict(stage=args.stage,status='completed',
        revision=args.revision,data=config.RETURN_LABEL),indent=2))


if __name__=='__main__':
    try:
        main()
    except Exception:
        config.RESULTS.mkdir(exist_ok=True)
        (config.RESULTS/'last_failure.txt').write_text(traceback.format_exc())
        raise
