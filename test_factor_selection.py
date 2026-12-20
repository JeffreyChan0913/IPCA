import itertools
import unittest

import numpy as np
import pandas as pd

from factor_selection import (choose_count, expected_random_error, portfolio_map, record,
                              uncertainty, weights)
from selection_forecasts import bootstrap, tree_inputs


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.x = np.random.default_rng(5).normal(size=(100, 10))

    def test_bootstrap_one_score_per_column(self):
        mean, q = bootstrap(self.x, 44)
        self.assertEqual(q.shape, (2, 10))
        np.testing.assert_array_equal(mean, self.x.mean(axis=0))
        np.testing.assert_allclose(uncertainty(mean, q), (q[1]-q[0])/2)

    def test_no_future_peer_or_rolling_inputs(self):
        features = tree_inputs(self.x)
        self.assertEqual(features.shape, (100, 10, 37))
        np.testing.assert_allclose(features[:60], tree_inputs(self.x[:60]), equal_nan=True)

    def test_random_control_matches_enumeration(self):
        x = self.x[:, :5]
        y = self.x[:, 6]
        for n in [1, 3, 5]:
            errors = [np.sum((y-x[:, c].sum(axis=1))**2)
                      for c in itertools.combinations(range(5), n)]
            self.assertAlmostEqual(np.mean(errors), expected_random_error(x, y, n))

    def test_count_uses_only_previous_twelve(self):
        self.assertEqual(choose_count(self.x[:11], 1)[0], 5)
        self.assertEqual(choose_count(self.x, 1), choose_count(self.x[-12:], 1))
        self.assertGreater(choose_count(np.tile(np.arange(-9, 1), (12, 1))+.01, 1.6)[0], 5)

    def test_projection_recovers_factor_returns_before_truncation(self):
        beta, scale = self.x[:, :5], np.arange(1, 101)
        y = self.x[:, 6]
        np.testing.assert_allclose(portfolio_map(beta, scale).T@(y*scale),
                                   np.linalg.lstsq(beta, y, rcond=None)[0])

    def test_gross_limit_and_top_300(self):
        w = weights(np.tile(self.x, (5, 1)), np.eye(10), np.ones(10), np.array([2, 4]))
        self.assertEqual(np.count_nonzero(w), 300)
        self.assertAlmostEqual(np.abs(w).sum(), 1.)

    def test_turnover_includes_exit_entry_and_drift(self):
        rows, previous = [], {}
        for ids in [['a','b'], ['b','c']]:
            record(rows, previous, 'test', 1, pd.Index(ids), np.array([.5,.5]),
                   np.array([.2,0]), np.ones(2), np.ones(2), 2)
        self.assertAlmostEqual(rows[1]['turnover'], .6/1.1+(.5-.5/1.1)+.5)
        self.assertAlmostEqual(rows[0]['net'], .999*1.1-1)
