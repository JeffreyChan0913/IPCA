"""Apply Engel et al. uncertainty selection to past-only IPCA estimates."""
import json

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.special import logsumexp

from selection_forecasts import ROOT, OUT, SWEEP, read_window

METHODS = ['bootstrap', 'boost', 'chronos']


def uncertainty(center, quantiles):
    return np.abs(quantiles-center).mean(axis=0)


def choose_count(trailing, theta, k=10):
    if len(trailing) < 12:
        return k//2, np.log(k/2)
    r = np.asarray(trailing[-12:])
    downside = np.sqrt((np.minimum(r, 0)**2).mean(axis=0))
    sortino = r.mean(axis=0)/(downside+1e-8)
    grid = np.log(np.arange(1, k+1))

    def loss(x):
        return (x-theta)**2-logsumexp(sortino-(x-grid)**2)

    # Search all local minima on a coarse grid before refining.
    x = np.linspace(0, np.log(k), 101)
    y = (x-theta)**2-logsumexp(sortino-(x[:, None]-grid)**2, axis=1)
    candidates = [0., np.log(k)]
    for i in np.where((y[1:-1] <= y[:-2]) & (y[1:-1] <= y[2:]))[0]+1:
        candidates.append(minimize_scalar(loss, bounds=(x[i-1], x[i+1]), method='bounded').x)
    best = min(candidates, key=loss)
    return int(np.rint(np.exp(best))), best


def portfolio_map(beta, scale):
    # Full regression map, then restrict to the selected factor coordinates.
    if np.linalg.matrix_rank(beta) != beta.shape[1]:
        raise ValueError('Rank deficient exposures')
    return np.linalg.pinv(beta).T / scale[:, None]


def weights(mapping, cov, center, selected):
    direction = np.linalg.solve(cov[np.ix_(selected, selected)], center[selected])
    total = direction.sum()
    if abs(total) < 1e-12:
        return np.zeros(len(mapping))
    raw = mapping[:, selected] @ (direction/total)
    if len(raw) > 300:
        raw[np.argpartition(np.abs(raw), -300)[:-300]] = 0.
    gross = np.abs(raw).sum()
    return raw/gross if gross else raw


def expected_random_error(parts, y, n):
    # Exact mean squared-error sum over all equally likely subsets of size n.
    k = parts.shape[1]
    p, q = n/k, n*(n-1)/(k*(k-1))
    full = parts.sum(axis=1)
    return y@y-2*p*(y@full)+q*(full@full)+(p-q)*np.sum(parts**2)


def record(rows, previous, label, date, ids, w, raw, y, prediction, n):
    now = pd.Series(w, index=ids)
    old = previous.get(label, pd.Series(dtype=float))
    turnover = now.subtract(old, fill_value=0).abs().sum()
    gross = w@raw
    previous[label] = now*(1+raw)/(1+gross)
    rows.append(dict(date=date, strategy=label, count=n, sse=np.sum((y-prediction)**2),
                     energy=y@y, gross=gross, turnover=turnover,
                     net=(1-.001*turnover)*(1+gross)-1))


def summarize(frame):
    result = {}
    for name, g in frame.groupby('strategy', sort=False):
        net = g.net.to_numpy()
        wealth = np.r_[1., np.cumprod(1+net)]
        vol = net.std(ddof=1)
        downside = np.sqrt(np.mean(np.minimum(net, 0)**2))
        result[name] = dict(forecast=1-g.sse.sum()/g.energy.sum(), count=g['count'].mean(),
            gross_growth=(1+g.gross).prod()**(12/len(g))-1,
            growth=wealth[-1]**(12/len(g))-1, volatility=vol*np.sqrt(12),
            sharpe=net.mean()/vol*np.sqrt(12), sortino=net.mean()/(downside+1e-8)*np.sqrt(12),
            drawdown=(wealth/np.maximum.accumulate(wealth)-1).min(), turnover=g.turnover.mean())
    return result


def run():
    from factor_sweep import panel_signature
    from paper_config import instruments
    from reproduce import verify_return_dates
    path = ROOT/'data/ml_osbap/model_panel.parquet'
    panel = pd.read_parquet(path)
    verify_return_dates(panel)
    signature = panel_signature(path)
    dates = np.sort(panel.date.unique())[36:]
    models = {}
    for name in METHODS:
        with np.load(OUT/f'{name}.npz') as data:
            if str(data['signature']) != signature or not np.array_equal(data['dates'], dates):
                raise ValueError('Forecast alignment failed')
            models[name] = data['centers'], data['quantiles']
    past = {m: [] for m in METHODS}
    theta = dict.fromkeys(METHODS, np.log(5.))
    rows, detail, previous, controls = [], [], {}, []
    groups = panel[panel.date.isin(dates)].groupby('date', sort=True)
    for i, (date, g) in enumerate(groups):
        z = g[instruments('author_code')].to_numpy(float)
        scale = g.dts_scale.to_numpy(float)
        y = g['return'].to_numpy(float)
        raw = g.credit_excess_return.to_numpy(float)
        np.testing.assert_allclose(raw/scale, y, atol=1e-10)
        for k in [5, 10]:
            h, gamma = read_window(SWEEP/f'K{k:02}/{date:%Y%m}.npz', 36+i, k, signature)
            beta = z@gamma
            cov = np.cov(h.T)
            mapping = portfolio_map(beta, scale)
            if k == 5:
                w = weights(mapping, cov, h.mean(axis=0), np.arange(k))
                record(rows, previous, 'original5', date, g.bond_id, w, raw, y, beta@h.mean(axis=0), k)
        for name, (centers, qs) in models.items():
            mu = centers[i]
            u = uncertainty(mu, qs[i])
            order = np.argsort(u, kind='stable')
            n, theta[name] = choose_count(past[name], theta[name])
            chosen = order[:n]
            # Today's realized returns enter only after the decision.
            portfolios = [weights(mapping, cov, mu, order[:j]) for j in range(1, 11)]
            parts = beta*mu
            for label, count in [('all', 10), ('fixed', 5), ('adaptive', n)]:
                record(rows, previous, name+'_'+label, date, g.bond_id, portfolios[count-1],
                       raw, y, parts[:, order[:count]].sum(axis=1), count)
            past[name].append(np.array(portfolios)@raw)
            controls.append(dict(date=date, method=name, energy=y@y,
                fixed_random=expected_random_error(parts, y, 5),
                fixed_vol=np.sum((y-parts[:, np.argsort(h.std(axis=0))[:5]].sum(axis=1))**2),
                random_sse=expected_random_error(parts, y, n),
                low_vol_sse=np.sum((y-parts[:, np.argsort(h.std(axis=0))[:n]].sum(axis=1))**2)))
            residual = y-parts.sum(axis=1)
            contribution = 2*(residual@parts)+(parts**2).sum(axis=0)
            fixed_resid = y-parts[:, order[:5]].sum(axis=1)
            fixed_delta = 2*(fixed_resid@parts)+(parts**2).sum(axis=0)
            for j in range(10):
                detail.append(dict(date=date, method=name, slot=j+1, forecast=mu[j],
                                   uncertainty=u[j], selected=j in chosen, delta=contribution[j],
                                   fixed=j in order[:5], fixed_delta=fixed_delta[j] if j in order[:5] else 0.))
    frame = pd.DataFrame(rows)
    stats = summarize(frame)
    for name in METHODS:
        ref = pd.DataFrame(controls).query('method == @name')
        entry = stats[name+'_adaptive']
        for field in ['random', 'low_vol']:
            entry[field] = 1-ref[field+'_sse'].sum()/ref.energy.sum()
    for k, label in [(5, 'original5'), (10, 'bootstrap_all')]:
        original = json.loads((SWEEP/f'K{k:02}/summary.json').read_text())
        ref = original['metrics']['paper_text']['individual_bonds']['supplemental_forecast_r2']
        np.testing.assert_allclose(stats[label]['forecast'], ref, atol=1e-10)
    frame.to_csv(OUT/'monthly.csv', index=False)
    pd.DataFrame(detail).to_csv(OUT/'slots.csv', index=False)
    pd.DataFrame(controls).to_csv(OUT/'controls.csv', index=False)
    (OUT/'metrics.json').write_text(json.dumps(stats, indent=2, allow_nan=False))
    print(pd.DataFrame(stats).T.round(6).to_string())


if __name__ == '__main__':
    run()
