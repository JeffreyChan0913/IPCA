"""Compare 1--10 latent IPCA factors on one fixed expanding-window experiment.

Uses the published-panel adaptation already prepared by ml_osbap.py. The batched
least-squares algebra matches author_als.py; no regularization or feature deletion.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import inspect
import json
import multiprocessing
import os
from pathlib import Path
import time

# One numerical thread per worker keeps six workers within the requested cores.
for thread_variable in ['OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS']:
    os.environ[thread_variable]='1'

import numpy as np
import pandas as pd

import config
import paper_config as settings
from ipca import sufficient_statistics
from paper import managed_predictions, paper_metrics


def batched_step(loadings, gram, cross):
    count, p, _ = gram.shape
    k = loadings.shape[1]
    projected = np.einsum('pa,tpq,qb->tab', loadings, gram, loadings, optimize=True)
    rhs = cross @ loadings
    scores = np.linalg.solve(projected, rhs[..., None])[..., 0]
    # Rows/columns are characteristic-major, factor-minor, matching np.kron(G,ff').
    ff = (scores[:, :, None] * scores[:, None, :]).reshape(count, k*k)
    normal = (gram.reshape(count, p*p).T @ ff).reshape(p, p, k, k)
    normal = normal.transpose(0, 2, 1, 3).reshape(p*k, p*k)
    numerator = (cross.T @ scores).reshape(p*k)
    updated = np.linalg.solve(normal, numerator).reshape(p, k)
    upper = np.linalg.cholesky(updated.T @ updated).T
    rotation, _, _ = np.linalg.svd(upper @ scores.T @ scores @ upper.T)
    updated = np.linalg.solve(upper.T, updated.T).T @ rotation
    scores = scores @ upper.T @ rotation
    signs = np.where(scores.mean(axis=0) < 0, -1., 1.)
    return updated * signs, scores * signs


def batched_fit(gram, cross, counts, squared, k, initial=None, previous_scores=None,
                tolerance=1e-4, max_iterations=2000):
    if initial is None:
        left, singular, right = np.linalg.svd((cross/counts[:, None]).T, full_matrices=False)
        loadings = left[:, :k]
        old_scores = (singular[:k, None] * right[:k]).T
    else:
        if previous_scores.shape != (len(gram)-1, k):
            raise ValueError('Warm start must use the immediately preceding expanding window')
        loadings = initial.copy()
        old_scores = np.vstack([previous_scores, previous_scores.mean(axis=0)])
    for iteration in range(max_iterations+1):
        updated, scores = batched_step(loadings, gram, cross)
        change = max(float(np.max(np.abs(updated-loadings))), float(np.max(np.abs(scores-old_scores))))
        loadings, old_scores = updated, scores
        if change <= tolerance:
            break
    loss = float(squared.sum()-2*np.einsum('ti,pi,tp->', scores, loadings, cross)
                 +np.einsum('ti,pi,tpq,qj,tj->', scores, loadings, gram, loadings, scores, optimize=True))
    return dict(loadings=loadings, factors=scores, converged=change <= tolerance,
                iterations=iteration+1, parameter_change=change, loss=max(loss, 0.))


def atomic_json(path, value):
    path = Path(path)
    temporary = path.with_suffix('.partial.json')
    temporary.write_text(json.dumps(value, indent=2)+'\n')
    temporary.replace(path)


def panel_signature(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(8*1024*1024), b''):
            digest.update(block)
    digest.update(inspect.getsource(batched_step).encode())
    digest.update(inspect.getsource(batched_fit).encode())
    for function in [fit_one, sufficient_statistics, paper_metrics, managed_predictions, settings.parameters]:
        digest.update(inspect.getsource(function).encode())
    digest.update(json.dumps(settings.instruments('author_code')).encode())
    digest.update(b'initial36_tolerance1e-4_max2001')
    return digest.hexdigest()


def fit_one(arguments):
    panel_path, destination, k, signature = arguments
    started = time.monotonic()
    directory = Path(destination)/f'K{k:02d}'
    directory.mkdir(parents=True, exist_ok=True)
    complete = directory/'summary.json'
    if complete.exists():
        saved = json.loads(complete.read_text())
        if saved.get('signature') == signature and saved.get('status') == 'completed':
            return saved
    panel = pd.read_parquet(panel_path)
    columns = settings.instruments('author_code')
    if panel.duplicated(['bond_id', 'date']).any() or not np.isfinite(panel[columns+['return']]).all().all():
        raise ValueError('Fixed panel must be unique and finite')
    moments = sufficient_statistics(panel, columns)
    gram = np.stack([m['gram'] for m in moments])
    cross = np.stack([m['cross'] for m in moments])
    counts = np.array([m['count'] for m in moments])
    squared = np.array([m['squared'] for m in moments])
    predictions, diagnostics = [], []
    initial = previous = None
    for pos in range(36, len(moments)):
        stamp = pd.Timestamp(moments[pos]['date']).strftime('%Y%m')
        checkpoint = directory/f'{stamp}.npz'
        output_file = directory/f'{stamp}.parquet'
        if checkpoint.exists() and output_file.exists():
            with np.load(checkpoint, allow_pickle=False) as old:
                valid = str(old['signature']) == signature
                if valid:
                    initial, previous = old['loadings'], old['factors']
                    diagnostic = json.loads(str(old['diagnostic']))
            if valid:
                predictions.append(pd.read_parquet(output_file));diagnostics.append(diagnostic)
                continue
        model = batched_fit(gram[:pos], cross[:pos], counts[:pos], squared[:pos], k,
                            initial, previous)
        if not model['converged']:
            raise RuntimeError(f'K={k}, {stamp}: ALS failed after {model["iterations"]} updates')
        initial, previous = model['loadings'], model['factors']
        test = panel[panel.date == moments[pos]['date']]
        beta = test[columns].to_numpy(float) @ initial
        if np.linalg.matrix_rank(beta) < k:
            raise ValueError(f'K={k}, {stamp}: rank-deficient test exposures')
        realized = np.linalg.lstsq(beta, test['return'].to_numpy(float), rcond=None)[0]
        output = test[['bond_id', 'date', 'return']].copy()
        output['contemporaneous'] = beta @ realized
        output['forecast'] = beta @ previous.mean(axis=0)
        diagnostic = dict(date=str(moments[pos]['date']), iterations=model['iterations'],
                          converged=True, parameter_change=model['parameter_change'], loss=model['loss'])
        part = output_file.with_suffix('.partial.parquet')
        output.to_parquet(part, index=False);part.replace(output_file)
        part = checkpoint.with_suffix('.partial.npz')
        np.savez(part, signature=signature, loadings=initial, factors=previous,
                 diagnostic=json.dumps(diagnostic))
        part.replace(checkpoint)
        predictions.append(output);diagnostics.append(diagnostic)
        if pos % 24 == 0:
            print(f'K={k}: {pos-35}/{len(moments)-36} test months; {model["iterations"]} iterations', flush=True)
    predictions = pd.concat(predictions, ignore_index=True)
    managed = managed_predictions(panel, predictions, 'author_code')
    metrics = {profile:dict(individual_bonds=paper_metrics(predictions, profile),
                           managed_portfolios=paper_metrics(managed, profile))
               for profile in ['paper_text', 'author_code']}
    summary = dict(k=k, status='completed', signature=signature,
        training_months=36, estimation_rows=len(panel), test_rows=len(predictions),
        test_months=predictions.date.nunique(), first_test=str(predictions.date.min()),
        last_test=str(predictions.date.max()), metrics=metrics,
        all_converged=True, maximum_iterations=max(d['iterations'] for d in diagnostics),
        elapsed_seconds=time.monotonic()-started)
    predictions.to_parquet(directory/'predictions.parquet', index=False)
    pd.DataFrame(diagnostics).to_csv(directory/'diagnostics.csv', index=False)
    # One common training window avoids pooling rotating factor labels over time.
    pd.DataFrame(initial, index=columns, columns=[f'factor_{j+1}' for j in range(k)]).to_csv(directory/'final_gamma.csv')
    final = panel[panel.date == panel.date.max()]
    beta = final[columns].to_numpy(float) @ initial
    np.savez(directory/'final_exposures.npz', beta=beta, gamma=initial, factors=previous,
             instruments=np.array(columns), test_date=str(final.date.iloc[0]),
             training_end=str(moments[-2]['date']))
    atomic_json(complete, summary)
    print(f'K={k} completed: Total R2={metrics["paper_text"]["individual_bonds"]["total_r2"]:.6f}', flush=True)
    return summary


def run(panel_path, directory, factors, workers):
    panel_path, directory = Path(panel_path), Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    signature = panel_signature(panel_path)
    specification = dict(signature=signature, panel=str(panel_path), factors=factors,
        workers=workers, initial_training_months=36, same_rows_and_dates=True,
        solver='Batched equivalent of original author ALS; tolerance 1e-4; up to 2001 updates',
        selection_note='Sensitivity analysis on the existing test sample; not untouched validation for choosing K',
        importance_note='Gamma entries are normalized exposure-map coefficients, not portfolio weights or causal feature importance')
    atomic_json(directory/'specification.json', specification)
    outcomes = []
    with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context('spawn')) as pool:
        jobs = {pool.submit(fit_one, (str(panel_path), str(directory), k, signature)): k for k in factors}
        for job in as_completed(jobs):
            k = jobs[job]
            try:
                outcomes.append(job.result())
            except Exception as error:
                outcomes.append(dict(k=k, status='failed', error=str(error), signature=signature))
                print(f'K={k} failed: {error}', flush=True)
            atomic_json(directory/'summary.json', dict(specification=specification,
                        runs=sorted(outcomes, key=lambda r:r['k'])))
    return outcomes


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--panel', type=Path, default=config.ROOT/'data/ml_osbap/model_panel.parquet')
    parser.add_argument('--output', type=Path, default=config.ROOT/'results/factor_sweep')
    parser.add_argument('--factors', type=int, nargs='+', default=list(range(1, 11)))
    parser.add_argument('--workers', type=int, default=6)
    args = parser.parse_args()
    if any(k < 1 or k > 10 for k in args.factors):
        parser.error('Use factors 1 through 10')
    outcomes = run(args.panel, args.output, args.factors, args.workers)
    raise SystemExit(0 if all(r['status']=='completed' for r in outcomes) else 1)
