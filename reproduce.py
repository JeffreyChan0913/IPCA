"""Check frozen inputs, run the headline adaptation, and verify its outputs."""
import argparse
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def check_input(path, expected):
    path = Path(path)
    if not path.is_file():
        raise ValueError(f'Missing input: {path}. See README: Required input snapshots.')
    if path.stat().st_size != expected['bytes'] or sha256(path) != expected['sha256']:
        raise ValueError(f'Input snapshot mismatch: {path}. Expected SHA-256 {expected["sha256"]}. '
                         'A newer release is a different experiment; do not substitute it silently.')
    return dict(path=str(path.resolve()), sha256=expected['sha256'])


def check_environment(reference):
    if f'{sys.version_info.major}.{sys.version_info.minor}' != reference['python']:
        raise ValueError(f'Use Python {reference["python"]}; tested with {reference["tested_python"]}.')
    versions = {}
    for name, expected in reference['packages'].items():
        actual = importlib.metadata.version(name)
        if actual != expected:
            raise ValueError(f'{name}: expected {expected}, found {actual}. See requirements.txt.')
        versions[name] = actual
    return dict(python=sys.version.split()[0], packages=versions)


def compare_values(actual, expected, tolerance, prefix=''):
    """Compare full-precision values, rejecting missing, nonfinite or drifted data."""
    for key, target in expected.items():
        name = f'{prefix}.{key}' if prefix else key
        if key not in actual:
            raise ValueError(f'Missing result: {name}')
        value = actual[key]
        if isinstance(target, dict):
            compare_values(value, target, tolerance, name)
        elif isinstance(target, int):
            if value != target:
                raise ValueError(f'{name}: expected {target}, found {value}')
        elif isinstance(target, float):
            if not math.isfinite(value) or abs(value - target) > tolerance:
                raise ValueError(f'{name}: expected {target:.12g}, found {value}; tolerance {tolerance}')
        elif value != target:
            raise ValueError(f'{name}: expected {target!r}, found {value!r}')


def verify_return_dates(panel):
    import pandas as pd

    start = panel.dt_s.dt.normalize()
    end = panel.dt_e.dt.normalize()
    signal = panel.formation_signal_date.dt.normalize()
    formation = panel.formation_date
    valid = (start.gt(signal) & start.dt.to_period('M').eq(formation.dt.to_period('M'))
             & formation.dt.is_month_end & panel.date.eq(formation + pd.offsets.MonthEnd(1))
             & end.gt(formation) & end.le(panel.date))
    if not valid.all():
        raise ValueError(f'Invalid return dates in {int((~valid).sum())} prepared rows')


def verify_outputs(root, reference, include_benchmarks=False):
    import numpy as np
    import pandas as pd
    import paper_config as settings
    from paper import managed_predictions, paper_metrics

    directory = root / 'results/ml_osbap'
    required = [root / 'data/ml_osbap/model_panel.parquet'] + [
        directory / name for name in ['paper_predictions.parquet', 'managed_predictions.parquet',
                                     'als_diagnostics.csv']]
    for path in required:
        if not path.is_file():
            raise ValueError(f'Missing output: {path}. Run python reproduce.py --run first.')
    panel = pd.read_parquet(required[0])
    verify_return_dates(panel)
    predictions = pd.read_parquet(required[1])
    managed = pd.read_parquet(required[2])
    diagnostics = pd.read_csv(required[3])
    for name, frame in [('panel', panel), ('predictions', predictions), ('managed', managed)]:
        if frame.duplicated(['bond_id', 'date']).any():
            raise ValueError(f'Duplicate keys in {name}')
    dates = pd.DatetimeIndex(sorted(panel.date.unique()))
    if not dates.equals(pd.date_range(dates[0], dates[-1], freq='M')):
        raise ValueError('Prepared panel has missing calendar months')
    initial = reference['sample']['initial_training_months']
    expected_test = panel[panel.date.isin(dates[initial:])]
    keys = ['date', 'bond_id']
    left = expected_test.sort_values(keys).reset_index(drop=True)
    right = predictions.sort_values(keys).reset_index(drop=True)
    pd.testing.assert_frame_equal(left[keys], right[keys])
    np.testing.assert_allclose(left['return'], right['return'], rtol=0, atol=1e-12)
    instruments = settings.instruments('author_code')
    if len(instruments) != 30 or not np.isfinite(panel[instruments].to_numpy(float)).all():
        raise ValueError('Expected 29 finite characteristic scores plus a constant')
    if not panel['constant'].eq(1).all():
        raise ValueError('The constant instrument must equal one')
    sample = dict(panel_rows=len(panel), panel_bonds=panel.bond_id.nunique(),
                  panel_months=len(dates), first_panel_month=dates[0].strftime('%Y-%m-%d'),
                  last_panel_month=dates[-1].strftime('%Y-%m-%d'),
                  initial_training_rows=int(panel.date.isin(dates[:initial]).sum()),
                  initial_training_months=initial, test_rows=len(predictions),
                  test_months=predictions.date.nunique(),
                  first_test_month=predictions.date.min().strftime('%Y-%m-%d'),
                  last_test_month=predictions.date.max().strftime('%Y-%m-%d'),
                  managed_rows=len(managed), managed_series=managed.bond_id.nunique())
    compare_values(sample, reference['sample'], 0)
    if (len(diagnostics) != sample['test_months']
            or not diagnostics.converged.eq(True).all()
            or not pd.to_datetime(diagnostics.date).equals(
                pd.Series(dates[initial:], name='date'))):
        raise ValueError('Expected a converged ALS fit for every test month')
    rebuilt = managed_predictions(panel, predictions, 'author_code').sort_values(keys).reset_index(drop=True)
    saved = managed.sort_values(keys).reset_index(drop=True)
    pd.testing.assert_frame_equal(rebuilt[keys], saved[keys])
    np.testing.assert_allclose(rebuilt[['return', 'contemporaneous', 'forecast']],
                               saved[['return', 'contemporaneous', 'forecast']],
                               rtol=0, atol=1e-12)
    metrics = {profile: dict(individual_bonds=paper_metrics(predictions, profile),
                            managed_portfolios=paper_metrics(managed, profile))
               for profile in ['paper_text', 'author_code']}
    compare_values(metrics, reference['metrics'], reference['absolute_metric_tolerance'])
    # Recalculate benchmark metrics from predictions rather than trusting a saved summary.
    benchmarks = {}
    common_keys = None
    for name in reference['benchmarks'] if include_benchmarks else []:
        frame = pd.read_parquet(directory / f'benchmark_{name}.parquet')
        if frame.duplicated(['bond_id', 'date']).any():
            raise ValueError(f'Duplicate benchmark keys: {name}')
        current = frame[keys].sort_values(keys).reset_index(drop=True)
        if common_keys is None:
            common_keys = current
        else:
            pd.testing.assert_frame_equal(current, common_keys)
        benchmarks[name] = paper_metrics(frame, 'author_code')
    if include_benchmarks:
        compare_values(benchmarks, reference['benchmarks'], reference['absolute_metric_tolerance'])
    return dict(sample=sample, metrics=metrics, benchmarks=benchmarks,
                all_months_converged=True, managed_returns_recalculated=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check-inputs', action='store_true', help='Check versions and required input hashes')
    mode.add_argument('--run', action='store_true', help='Check inputs, prepare data, fit models, verify results')
    mode.add_argument('--verify', action='store_true', help='Recalculate/check existing outputs without rerunning')
    parser.add_argument('--ml-input', type=Path, help='Override the location of the October 2024 feature pickle')
    parser.add_argument('--include-benchmarks', action='store_true',
                        help='Also reproduce MKT/FF5 comparisons; requires the frozen FF5 archive')
    args = parser.parse_args()
    reference = json.loads((ROOT / 'reproduction_reference.json').read_text())
    for variable in ['OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS']:
        os.environ.setdefault(variable, '6')
    report = dict(status='running', mode='run' if args.run else 'check-inputs' if args.check_inputs else 'verify',
                  provenance_checked=False, reference='reproduction_reference.json',
                  scope='headline_and_benchmarks' if args.include_benchmarks else 'headline',
                  absolute_metric_tolerance=reference['absolute_metric_tolerance'])
    try:
        report['environment'] = check_environment(reference)
        if args.run or args.check_inputs:
            report['inputs'] = {}
            for name, expected in reference['inputs'].items():
                if name == 'ff5' and not args.include_benchmarks:
                    continue
                path = args.ml_input if name == 'ml_features' and args.ml_input else ROOT / expected['path']
                report['inputs'][name] = check_input(path, expected)
            report['provenance_checked'] = True
        if args.run:
            ml_input = report['inputs']['ml_features']['path']
            subprocess.run([sys.executable, str(ROOT / 'run.py'), '--revision', 'ml_osbap',
                            '--stage', 'all' if args.include_benchmarks else 'features',
                            '--ml-input', ml_input], cwd=ROOT, check=True)
            if not args.include_benchmarks:
                import config
                import pandas as pd
                from paper import evaluate_paper
                config.PROCESSED = ROOT / 'data/ml_osbap'
                config.RESULTS = ROOT / 'results/ml_osbap'
                specification = json.loads((config.RESULTS / 'experiment_specification.json').read_text())
                panel = pd.read_parquet(config.PROCESSED / 'model_panel.parquet')
                evaluate_paper(panel, config.RESULTS, profile='author_code',
                               experiment_specification=specification)
                (config.RESULTS / 'run_status.json').write_text(json.dumps(
                    dict(status='completed', revision='ml_osbap', scope='headline',
                         benchmarks='not run', exact_paper_replication=False), indent=2) + '\n')
        if args.run or args.verify:
            report['outputs'] = verify_outputs(ROOT, reference, args.include_benchmarks)
        report['status'] = 'passed'
    except Exception as error:
        report['status'] = 'failed'
        report['error'] = f'{type(error).__name__}: {error}'
    destination = ROOT / 'results/ml_osbap/reproduction_check.json'
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2) + '\n')
    print(f'Reproduction {report["status"].upper()}: {destination}', flush=True)
    if 'error' in report:
        print(report['error'], file=sys.stderr)
    if args.verify:
        print('Existing-output check only; input hashes were not checked in this mode.')
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
