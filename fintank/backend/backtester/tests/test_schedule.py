"""The weight-schedule simulator.

Synthetic price frames only: nothing touches S3, FMP or Redis, and every
expected number is computable on paper.
"""
from unittest import TestCase

import numpy as np
import pandas as pd

from backtester.engine.metrics import compute_metrics
from backtester.engine.schedule import (
    ScheduleRequest,
    drift,
    run_weight_schedule,
)


def _frame(prices: dict, periods: int | None = None) -> pd.DataFrame:
    length = periods or len(next(iter(prices.values())))
    dates = pd.bdate_range('2021-01-04', periods=length)
    return pd.DataFrame(prices, index=dates, dtype=float)


class CashTests(TestCase):

    def test_cash_earns_zero(self):
        prices = _frame({'A': [100.0, 110.0, 121.0, 133.1]})
        result = run_weight_schedule(prices, {prices.index[0]: {'A': 0.5}},
                                     cost_bps=0)
        self.assertAlmostEqual(result.returns[1], 0.05, places=12)

    def test_empty_target_is_all_cash(self):
        prices = _frame({'A': [100.0, 110.0, 121.0]})
        result = run_weight_schedule(prices, {prices.index[0]: {}}, cost_bps=0)
        np.testing.assert_allclose(result.index, [1.0, 1.0, 1.0])


class TimingTests(TestCase):

    def test_target_day_return_uses_previous_weights(self):
        # A is flat, jumps 50% on day 2, then rises 10% on day 3.
        prices = _frame({'A': [100.0, 100.0, 150.0, 165.0]})
        dates = prices.index
        result = run_weight_schedule(
            prices, {dates[0]: {}, dates[2]: {'A': 1.0}}, cost_bps=0)

        # Day 2's jump is realised on the previous (all-cash) weights.
        self.assertEqual(result.index[2], 1.0)
        self.assertAlmostEqual(result.returns[3], 0.10, places=12)
        self.assertAlmostEqual(result.index[3], 1.10, places=12)

    def test_series_starts_at_first_target_date(self):
        prices = _frame({'A': [100.0, 50.0, 60.0, 66.0]})
        dates = prices.index
        result = run_weight_schedule(prices, {dates[1]: {'A': 1.0}}, cost_bps=0)
        self.assertEqual(result.dates[0], dates[1].strftime('%Y-%m-%d'))
        self.assertEqual(len(result.dates), 3)
        np.testing.assert_allclose(result.index, [1.0, 1.2, 1.32])


class CostTests(TestCase):

    def test_cost_charged_on_seed(self):
        prices = _frame({'A': [100.0, 100.0, 100.0]})
        result = run_weight_schedule(prices, {prices.index[0]: {'A': 1.0}},
                                     cost_bps=25)
        self.assertAlmostEqual(result.index[0], 0.9975, places=12)
        self.assertAlmostEqual(result.nav[0], 10_000 * 0.9975, places=8)
        self.assertEqual(result.rebalance_events[0]['trigger'], 'schedule')

    def test_turnover_is_measured_against_drifted_weights(self):
        # A doubles on day 1: 0.5 A / 0.5 cash drifts to 2/3 A. Resetting to
        # 0.5 trades 1/6 of the book.
        prices = _frame({'A': [100.0, 200.0, 200.0]})
        dates = prices.index
        result = run_weight_schedule(
            prices, {dates[0]: {'A': 0.5}, dates[1]: {'A': 0.5}}, cost_bps=25)
        event = result.rebalance_events[1]
        self.assertAlmostEqual(event['turnover'], 1 / 6, places=12)
        self.assertAlmostEqual(event['cost'], (1 / 6) * 25 / 10_000, places=12)
        self.assertEqual(event['trigger'], 'schedule')


class ValidationTests(TestCase):

    def test_target_on_missing_price_raises(self):
        # B has no price on the target date, and none before it to carry
        # forward (an interior gap is a holiday; see the holiday test below).
        prices = _frame({'A': [100.0, 101.0, 102.0],
                         'B': [np.nan, 51.0, 52.0]})
        with self.assertRaises(ValueError) as caught:
            run_weight_schedule(prices, {prices.index[0]: {'A': 0.5, 'B': 0.5}})
        self.assertIn('B', str(caught.exception))

    def test_targets_above_one_raise(self):
        prices = _frame({'A': [100.0, 101.0], 'B': [50.0, 51.0]})
        with self.assertRaises(ValueError):
            run_weight_schedule(prices, {prices.index[0]: {'A': 0.7, 'B': 0.4}})

    def test_held_symbol_with_missing_return_earns_zero(self):
        # Day 1 is a holiday for A's market: no move that day, and the +10%
        # across the gap lands on day 2 when prices resume.
        prices = _frame({'A': [100.0, np.nan, 110.0, 110.0]})
        result = run_weight_schedule(prices, {prices.index[0]: {'A': 1.0}},
                                     cost_bps=0)
        np.testing.assert_allclose(result.returns, [0.0, 0.0, 0.10, 0.0], atol=1e-15)
        self.assertAlmostEqual(result.index[-1], 1.10, places=12)

    def test_held_symbol_earns_zero_after_its_last_price(self):
        prices = _frame({'A': [100.0, 110.0, np.nan, np.nan],
                         'B': [50.0, 50.0, 50.0, 50.0]})
        result = run_weight_schedule(prices, {prices.index[0]: {'A': 1.0}},
                                     cost_bps=0)
        np.testing.assert_allclose(result.returns, [0.0, 0.10, 0.0, 0.0], atol=1e-15)

    def test_target_on_a_holiday_inside_the_span_is_valid(self):
        prices = _frame({'A': [100.0, np.nan, 110.0],
                         'B': [50.0, 51.0, 52.0]})
        dates = prices.index
        result = run_weight_schedule(prices, {dates[0]: {'B': 1.0},
                                              dates[1]: {'A': 0.5, 'B': 0.5}},
                                     cost_bps=0)
        self.assertAlmostEqual(result.returns[2], 0.5 * 0.10 + 0.5 * (52 / 51 - 1),
                               places=12)

    def test_target_before_first_price_raises(self):
        prices = _frame({'A': [100.0, 101.0, 102.0],
                         'C': [np.nan, np.nan, 30.0]})
        with self.assertRaises(ValueError) as caught:
            run_weight_schedule(prices, {prices.index[1]: {'A': 0.5, 'C': 0.5}})
        self.assertIn('C', str(caught.exception))

    def test_target_after_last_price_raises(self):
        prices = _frame({'A': [100.0, 101.0, 102.0],
                         'D': [30.0, np.nan, np.nan]})
        with self.assertRaises(ValueError) as caught:
            run_weight_schedule(prices, {prices.index[0]: {'A': 1.0},
                                         prices.index[2]: {'A': 0.5, 'D': 0.5}})
        self.assertIn('D', str(caught.exception))

    def test_non_finite_target_raises(self):
        prices = _frame({'A': [100.0, 101.0]})
        for bad in (float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                run_weight_schedule(prices, {prices.index[0]: {'A': bad}})


class ResultShapeTests(TestCase):

    def setUp(self):
        rng = np.random.default_rng(7)
        walk = 100 * np.cumprod(1 + rng.normal(0, 0.01, size=(60, 2)), axis=0)
        self.prices = _frame({'A': walk[:, 0], 'B': walk[:, 1]})
        dates = self.prices.index
        self.result = run_weight_schedule(
            self.prices,
            {dates[0]: {'A': 0.4, 'B': 0.4}, dates[30]: {'A': 0.6}},
            initial_amount=5_000.0)

    def test_metrics_accept_result(self):
        metrics = compute_metrics(self.result, ScheduleRequest(initial_amount=5_000.0))
        self.assertIsNotNone(metrics['cagr'])
        self.assertIsNotNone(metrics['max_drawdown'])

    def test_bookkeeping_fields(self):
        result = self.result
        self.assertEqual(result.composition_events, [])
        self.assertEqual(result.cash_flows[0], (result.dates[0], -5_000.0))
        self.assertEqual(result.cash_flows[-1], (result.dates[-1], float(result.nav[-1])))
        self.assertEqual(len(result.rebalance_events), 2)
        self.assertEqual(list(result.weights_over_time.columns), ['A', 'B'])
        np.testing.assert_allclose(result.nav, result.index * 5_000.0)
        np.testing.assert_allclose(result.drawdown,
                                   np.minimum(result.index / np.maximum.accumulate(result.index) - 1, 0))

    def test_drift_matches_loop(self):
        returns = self.prices.pct_change(fill_method=None)
        weights = {'A': 0.4, 'B': 0.4}
        for day in range(1, 4):
            weights, _ = drift(weights, returns.iloc[day].to_dict())
        loop = self.result.weights_over_time.iloc[3]
        for symbol in ('A', 'B'):
            self.assertAlmostEqual(weights[symbol], loop[symbol], places=12)


class DriftTests(TestCase):

    def test_drift_with_cash_and_missing_symbols(self):
        weights, portfolio_return = drift({'A': 0.5, 'B': 0.25},
                                          {'A': 0.10, 'C': 0.3})
        # B is absent from the row: it earns 0. Cash (0.25) earns 0.
        self.assertAlmostEqual(portfolio_return, 0.05, places=12)
        self.assertAlmostEqual(weights['A'], 0.55 / 1.05, places=12)
        self.assertAlmostEqual(weights['B'], 0.25 / 1.05, places=12)
        self.assertNotIn('C', weights)

    def test_drift_nan_return_earns_zero(self):
        weights, portfolio_return = drift({'A': 1.0}, {'A': float('nan')})
        self.assertEqual(portfolio_return, 0.0)
        self.assertEqual(weights, {'A': 1.0})
