import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from core import (connect, date_valid_link, fit_ipca, expanding_evaluation,
                  ingest, inventory, monthly_returns, rank_characteristics)


def synthetic():
    rng = np.random.default_rng(42)
    loadings = rng.normal(size=(8, 5))
    frames = []
    columns = [f'z{index}' for index in range(8)]
    for date in range(14):
        features = rng.normal(size=(60, 8))
        frame = pd.DataFrame(features, columns=columns)
        frame['return'] = features @ loadings @ rng.normal(size=5)
        frame['date'] = date
        frame['bond_id'] = np.arange(60)
        frames.append(frame)
    return pd.concat(frames, ignore_index=True), columns


class CoreTests(unittest.TestCase):
    def test_recovery(self):
        frame, columns = synthetic()
        model = fit_ipca(frame, columns)
        self.assertLess(model['loss'], 1e-9)
        self.assertTrue(model['converged'])

    def test_forecast_no_future_leak(self):
        frame, columns = synthetic()
        original, _ = expanding_evaluation(frame, columns, minimum_months=13)
        frame.loc[frame.date == 13, 'return'] += 100
        changed, _ = expanding_evaluation(frame, columns, minimum_months=13)
        np.testing.assert_allclose(original.forecast, changed.forecast)

    def test_link_dates_and_ambiguity(self):
        observations = pd.DataFrame(dict(bond=['A', 'A'], date=['2020-01-01', '2022-01-01']))
        links = pd.DataFrame(dict(bond=['A'], start=['2019-01-01'], end=['2021-01-01'], permno=[1]))
        self.assertEqual(len(date_valid_link(observations, links, 'bond')), 1)
        with self.assertRaises(ValueError):
            date_valid_link(observations, pd.concat([links, links]), 'bond')

    def test_gap_and_cash_returns(self):
        prices = pd.DataFrame(dict(bond_id=['A'] * 3, date=['2020-01-31', '2020-02-29', '2020-04-30'], clean_price=[100, 101, 102], accrued_interest=[0, 0, 0], coupon_cash=[0, 2, 0], principal_cash=[0, 0, 0], matched_treasury_return=[0, .01, 0]))
        result = monthly_returns(prices)
        self.assertAlmostEqual(result.total_return.iloc[1], .03)
        self.assertAlmostEqual(result.credit_excess_return.iloc[1], .02)
        self.assertTrue(pd.isna(result.price_return_proxy.iloc[2]))

    def test_ingestion_restart_and_headers(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'raw.csv'
            source.write_text('cusip,value\n001234567,2\n')
            self.assertEqual(inventory(directory)['files'][0]['columns'], ['cusip', 'value'])
            with connect(':memory:') as connection:
                first = ingest(connection, [source], Path(directory) / 'out')
                timestamp = Path(first[0]).stat().st_mtime_ns
                second = ingest(connection, [source], Path(directory) / 'out')
                self.assertEqual(first, second)
                self.assertEqual(timestamp, Path(second[0]).stat().st_mtime_ns)
                self.assertEqual(pd.read_parquet(first[0]).cusip.iloc[0], '001234567')

    def test_rank_ties(self):
        frame = pd.DataFrame(dict(date=[1, 1, 1], value=[1., 1., 3.]))
        result = rank_characteristics(frame, ['value'])
        np.testing.assert_allclose(result.value, [-.25, -.25, .5])


if __name__ == '__main__':
    unittest.main()
