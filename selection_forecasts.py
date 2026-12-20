"""One-step factor forecasts. Each checkpoint supplies its own past-only basis."""
import hashlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
SWEEP = ROOT/'results/factor_sweep'
OUT = ROOT/'results/selection'
MODEL = ROOT/'external/chronos-bolt-base'


def bootstrap(history, seed):
    rng = np.random.default_rng(seed)
    draws = rng.choice(history, 4096, axis=0)
    return history.mean(axis=0), np.quantile(draws, [.05, .95], axis=0)


def tree_inputs(history):
    """Rows ending at s predict s+1. Only lagged and trailing statistics."""
    x = pd.DataFrame(history)
    features = []
    for lag in (1, 3, 5, 10):
        old = x.shift(lag)
        features.extend([old, x / old.replace(0, np.nan) - 1])
    for span in (3, 5, 10, 20):
        w = x.rolling(span)
        features.extend([w.mean(), w.std(), w.min(), w.max()])
    for span in (30, 60, 90):
        w = x.rolling(span)
        features.append((x-w.mean())/w.std().replace(0, np.nan))
    features.append(x.rolling(5).mean()-x.rolling(20).mean())
    # Expanding correlations prevent later observations changing earlier peer choices.
    for lag in (1, 3, 5):
        peers = np.full((*history.shape, 3), np.nan)
        for t in range(max(5, lag), len(x)):
            corr = np.abs(np.corrcoef(history[:t+1].T))
            np.fill_diagonal(corr, -1)
            peers[t] = history[t-lag, np.argsort(-corr, axis=1)[:, :3]]
        features.extend(peers.transpose(2, 0, 1))
    return np.stack(features, axis=-1)


def boost(job):
    from xgboost import XGBRegressor
    seed, history = job
    inputs = tree_inputs(history)
    rng = np.random.default_rng(seed)
    predictions = []
    for k, features in enumerate(inputs.transpose(1, 0, 2)):
        model = XGBRegressor(objective='reg:quantileerror', quantile_alpha=[.05, .5, .95],
                             n_estimators=50, learning_rate=.05, max_depth=3,
                             tree_method='hist', n_jobs=1, random_state=seed)
        model.fit(features[:-1], history[1:, k], sample_weight=rng.exponential(size=len(history)-1))
        predictions.append(model.predict(features[-1:])[0])
    q = np.asarray(predictions, dtype=float).T
    return q[1], q


def chronos(histories):
    import torch
    from chronos import ChronosBoltPipeline
    torch.set_num_threads(6)
    model = ChronosBoltPipeline.from_pretrained(str(MODEL), device_map='cpu',
                                               torch_dtype=torch.float32, local_files_only=True)
    for h in histories:
        quantiles, _ = model.predict_quantiles(torch.tensor(h.T.copy(), dtype=torch.float32),
                                              prediction_length=1, quantile_levels=[i/10 for i in range(1, 10)])
        q = quantiles[:, 0, :].numpy().astype(float).T
        yield q[4], q


def read_window(path, n, k, signature):
    with np.load(path, allow_pickle=False) as data:
        if str(data['signature']) != signature:
            raise ValueError(f'Wrong panel or solver version in {path}')
        h, gamma = data['factors'], data['loadings']
    if h.shape != (n, k) or gamma.shape != (30, k) or not np.isfinite(h).all():
        raise ValueError(f'Invalid training history: {path}')
    return h, gamma


def generate():
    from factor_sweep import panel_signature
    signature = panel_signature(ROOT/'data/ml_osbap/model_panel.parquet')
    dates = pd.date_range('2005-09-30', '2020-12-31', freq='M')
    histories = [read_window(SWEEP/f'K10/{d:%Y%m}.npz', 36+i, 10, signature)[0]
                 for i, d in enumerate(dates)]
    OUT.mkdir(exist_ok=True, parents=True)
    digest = hashlib.sha256(Path(__file__).read_bytes())
    for h in histories:
        digest.update(h.tobytes())
    tag = digest.hexdigest()
    jobs = [(int(d.strftime('%Y%m')), h) for d, h in zip(dates, histories)]
    for name in ['bootstrap', 'boost', 'chronos']:
        path = OUT/f'{name}.npz'
        if path.exists() and str(np.load(path)['tag']) == tag:
            continue
        print('Forecasting', name, flush=True)
        if name == 'boost':
            with ProcessPoolExecutor(max_workers=6) as pool:
                estimates = list(pool.map(boost, jobs))
        elif name == 'bootstrap':
            estimates = [bootstrap(h, seed) for seed, h in jobs]
        else:
            estimates = list(chronos(histories))
        centers, quantiles = map(np.stack, zip(*estimates))
        if centers.shape != (len(dates), 10) or quantiles.shape[1:] != ({'boost':3,'bootstrap':2,'chronos':9}[name],10):
            raise ValueError('Expected one quantile vector per factor')
        if not np.isfinite(centers).all() or not np.isfinite(quantiles).all():
            raise ValueError('Nonfinite forecasts')
        tmp = path.with_suffix('.partial.npz')
        np.savez(tmp, centers=centers, quantiles=quantiles, dates=dates.values,
                 tag=tag, signature=signature)
        tmp.replace(path)


if __name__ == '__main__':
    generate()
