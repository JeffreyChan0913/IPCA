import csv
import gzip
import hashlib
import json
import os
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd


def inventory(root):
    root = Path(root)
    records = []
    errors = []
    def onerror(error):
        errors.append(str(error))
    for directory, _, files in os.walk(root, onerror=onerror):
        for name in sorted(files):
            if not name.lower().endswith(('.csv', '.csv.gz')):
                continue
            path = Path(directory) / name
            opener = gzip.open if name.lower().endswith('.gz') else open
            try:
                with opener(path, 'rt', encoding='utf-8-sig', newline='') as handle:
                    sample = handle.read(65536)
                dialect = csv.Sniffer().sniff(sample, delimiters=',\t|;')
                header = next(csv.reader(sample.splitlines(), dialect))
                records.append(dict(path=str(path), bytes=path.stat().st_size,
                                    delimiter=dialect.delimiter, columns=header))
            except (OSError, csv.Error, StopIteration) as error:
                errors.append(f'{path}: {error}')
    return dict(files=records, errors=errors)


def connect(path, memory='1GB', threads=2):
    connection = duckdb.connect(str(path))
    connection.execute('SET memory_limit = ?', [memory])
    connection.execute('SET threads = ?', [threads])
    connection.execute('SET preserve_insertion_order = false')
    return connection


def identifier(value):
    return '"' + str(value).replace('"', '""') + '"'


def literal(value):
    return "'" + str(value).replace("'", "''") + "'"


def ingest(connection, files, destination):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    outputs = []
    for filename in files:
        source = Path(filename).resolve()
        metadata = source.stat()
        signature = hashlib.sha256(f'{source}:{metadata.st_size}:{metadata.st_mtime_ns}'.encode()).hexdigest()
        output = destination / f'{signature}.parquet'
        checkpoint = output.with_suffix('.json')
        if not (output.exists() and checkpoint.exists()):
            temporary = output.with_suffix('.partial')
            connection.execute(f'COPY (SELECT * FROM read_csv({literal(source)}, all_varchar=true, header=true)) TO {literal(temporary)} (FORMAT PARQUET, COMPRESSION ZSTD)')
            temporary.replace(output)
            checkpoint.write_text(json.dumps(dict(source=str(source), signature=signature)))
        outputs.append(str(output))
    return outputs


def rank_characteristics(frame, columns):
    result = frame.copy()
    for column in columns:
        groups = result.groupby('date')[column]
        count = groups.transform('count')
        result[column] = ((groups.rank(method='average') - 1) / (count - 1) - .5).where(count > 1, 0)
    return result


def validate_panel(frame, columns):
    if frame.duplicated(['date', 'bond_id']).any():
        raise ValueError('Duplicate bond-month observations')
    if not np.isfinite(frame[columns + ['return']].to_numpy(dtype=float)).all():
        raise ValueError('Nonfinite panel values; resolve missing data explicitly')


def fit_ipca(frame, columns, factors=5, max_iterations=500, tolerance=1e-8, seed=0):
    validate_panel(frame, columns)
    if len(columns) < factors:
        raise ValueError('Fewer instruments than factors')
    groups = [(group[columns].to_numpy(float), group['return'].to_numpy(float))
              for _, group in frame.groupby('date', sort=True)]
    if any(len(target) < factors or np.linalg.matrix_rank(features) < factors
           for features, target in groups):
        raise ValueError('Insufficient cross-sectional rank')
    rng = np.random.default_rng(seed)
    loadings = np.linalg.qr(rng.normal(size=(len(columns), factors)))[0]
    previous_loss = np.inf
    converged = False
    for iteration in range(max_iterations):
        scores = [np.linalg.lstsq(features @ loadings, target, rcond=None)[0]
                  for features, target in groups]
        size = len(columns) * factors
        normal = np.zeros((size, size))
        rhs = np.zeros(size)
        for (features, target), score in zip(groups, scores):
            normal += np.kron(np.outer(score, score), features.T @ features)
            rhs += np.kron(score, features.T @ target)
        loadings = np.linalg.lstsq(normal, rhs, rcond=None)[0].reshape((len(columns), factors), order='F')
        loadings, _ = np.linalg.qr(loadings)
        scores = [np.linalg.lstsq(features @ loadings, target, rcond=None)[0]
                  for features, target in groups]
        loss = sum(np.sum((target - features @ loadings @ score) ** 2)
                   for (features, target), score in zip(groups, scores))
        if np.isfinite(previous_loss) and abs(previous_loss - loss) <= tolerance * max(previous_loss, 1e-12):
            converged = True
            break
        previous_loss = loss
    return dict(loadings=loadings, factors=np.asarray(scores), loss=float(loss),
                iterations=iteration + 1, converged=converged)


def expanding_evaluation(frame, columns, minimum_months=60, factors=5):
    validate_panel(frame, columns)
    dates = sorted(frame.date.unique())
    rows = []
    for position in range(minimum_months, len(dates)):
        train = frame[frame.date < dates[position]]
        test = frame[frame.date == dates[position]]
        model = fit_ipca(train, columns, factors=factors)
        if not model['converged']:
            raise RuntimeError('ALS did not converge')
        instruments = test[columns].to_numpy(float)
        expected = instruments @ model['loadings'] @ model['factors'].mean(axis=0)
        target = test['return'].to_numpy(float)
        realized = np.linalg.lstsq(instruments @ model['loadings'], target, rcond=None)[0]
        fitted = instruments @ model['loadings'] @ realized
        for bond, actual, forecast, contemporaneous in zip(test.bond_id, target, expected, fitted):
            rows.append(dict(date=str(dates[position]), bond_id=bond, actual=actual,
                             forecast=float(forecast), contemporaneous=float(contemporaneous),
                             historical_mean=float(train['return'].mean())))
    output = pd.DataFrame(rows)
    if output.empty:
        raise ValueError('Not enough months for evaluation')
    denominator = np.sum(output.actual ** 2)
    if denominator == 0:
        raise ValueError('Zero return sum of squares')
    metrics = {name: float(1 - np.sum((output.actual - output[name]) ** 2) / denominator)
               for name in ['forecast', 'contemporaneous', 'historical_mean']}
    return output, metrics


def date_valid_link(observations, links, key, start='start', end='end'):
    links = links.copy()
    links[start] = pd.to_datetime(links[start])
    links[end] = pd.to_datetime(links[end]).fillna(pd.Timestamp.max.normalize())
    observations = observations.copy()
    observations['date'] = pd.to_datetime(observations['date'])
    observations['_observation'] = np.arange(len(observations))
    merged = observations.merge(links, on=key, how='left')
    valid = merged[merged.date.between(merged[start], merged[end])]
    if valid['_observation'].duplicated().any():
        raise ValueError('Ambiguous overlapping links; resolve explicitly')
    return valid.drop(columns='_observation')


def monthly_returns(prices):
    prices = prices.sort_values(['bond_id', 'date']).copy()
    prices['date'] = pd.to_datetime(prices.date)
    if prices.duplicated(['bond_id', 'date']).any():
        raise ValueError('Duplicate monthly prices')
    month = prices.date.dt.year * 12 + prices.date.dt.month
    previous = prices.groupby('bond_id')['clean_price'].shift()
    consecutive = month.groupby(prices.bond_id).diff().eq(1)
    prices['price_return_proxy'] = (prices.clean_price / previous - 1).where(consecutive)
    required = {'accrued_interest', 'coupon_cash', 'principal_cash'}
    if required <= set(prices):
        dirty = prices.clean_price + prices.accrued_interest
        previous_dirty = dirty.groupby(prices.bond_id).shift()
        prices['total_return'] = ((dirty + prices.coupon_cash + prices.principal_cash) / previous_dirty - 1).where(consecutive)
        if 'matched_treasury_return' in prices:
            prices['credit_excess_return'] = prices.total_return - prices.matched_treasury_return
    return prices
