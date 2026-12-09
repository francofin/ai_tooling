"""Simulate a precomputed schedule of target weights, with cash.

`run_backtest` decides its own weights from a holdings list. This module takes
the weights as given -- a dated schedule built elsewhere -- and only does the
accounting. It must stay free of Django: code outside the web app imports it.

Contract:

* `prices` are adjusted closes in one currency, dates x symbols, NaN outside a
  symbol's span.
* The series starts at the first target date. Earlier rows are ignored.
* On a target date `d`, the day's return is realised on the **previous**
  weights first, then weights are set to `targets[d]` at `d`'s close. This is
  the same R_t = w_{t-1}^T r_t ordering as `backtest.py`; drift happens after
  the return is taken, never before.
* Sum of a target's weights <= 1. The remainder is cash, which earns 0.
* Turnover = sum over symbols of |target - drifted|; cost = turnover x bps /
  10,000, taken off both `nav` and `index`. The first target is charged too:
  the account opens in cash.
* Inside a symbol's span (first to last valid price) a NaN is a market
  holiday: the last price carries forward, so a move across the gap lands on
  the day prices resume and a target on the holiday is valid.
* A target with positive weight on a symbol with no price on `d` even after
  that carry-forward (before its first or after its last price) raises
  `ValueError` naming the symbol. Non-finite target weights raise too.
* A held symbol with a NaN (or missing) return on a day earns 0 that day; after
  its last price that is every day.
* `rebalance_events` carry `trigger="schedule"`; `composition_events` is empty;
  `cash_flows` is `[(start, -initial), (end, nav)]`.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .backtest import WEIGHT_EPSILON, BacktestResult, drawdown_series

SUM_TOLERANCE = 1e-9


@dataclass
class ScheduleRequest:
    """The request fields `compute_metrics` reads, for a schedule result."""
    initial_amount: float = 10_000.0
    risk_free_rate: float = 0.0
    covariance_method: str = 'ledoit_wolf'


def drift(weights: dict[str, float],
          returns_row: dict[str, float]) -> tuple[dict[str, float], float]:
    """One day of price drift.

    Returns (weights after the day's moves, the day's portfolio return). Cash,
    the 1 - sum(weights) remainder, earns 0. A symbol absent from `returns_row`
    or with a NaN return earns 0.
    """
    def day_return(symbol):
        value = returns_row.get(symbol)
        if value is None or math.isnan(value):
            return 0.0
        return float(value)

    moves = {symbol: day_return(symbol) for symbol in weights}
    portfolio_return = sum(weight * moves[symbol] for symbol, weight in weights.items())
    growth = 1.0 + portfolio_return
    if abs(growth) < 1e-12:
        return dict(weights), portfolio_return
    drifted = {symbol: weight * (1.0 + moves[symbol]) / growth
               for symbol, weight in weights.items()}
    return drifted, portfolio_return


def _span_filled(prices: pd.DataFrame) -> pd.DataFrame:
    """Forward-fill each symbol inside its own span; NaN stays outside it."""
    inside = prices.ffill().notna() & prices.bfill().notna()
    return prices.ffill().where(inside)


def _validated_targets(targets, prices: pd.DataFrame) -> dict:
    """Targets keyed by Timestamp, checked against the price frame."""
    checked = {}
    for raw_date, weights in targets.items():
        date = pd.Timestamp(raw_date)
        if date not in prices.index:
            raise ValueError(f"Target date {date.date()} is not a price date.")
        for symbol, weight in weights.items():
            if not math.isfinite(weight):
                raise ValueError(f"Non-finite target {weight} for {symbol} on {date.date()}.")
            if weight < 0:
                raise ValueError(f"Negative target {weight} for {symbol} on {date.date()}.")
            if weight <= WEIGHT_EPSILON:
                continue
            if symbol not in prices.columns or pd.isna(prices.at[date, symbol]):
                raise ValueError(f"No price for {symbol} on {date.date()}, "
                                 f"but the target holds it.")
        total = sum(weights.values())
        if total > 1.0 + SUM_TOLERANCE:
            raise ValueError(f"Targets on {date.date()} sum to {total:.6f}, above 1.")
        checked[date] = {s: float(w) for s, w in weights.items() if w > WEIGHT_EPSILON}
    return checked


def _turnover(targets: dict, drifted: dict) -> float:
    symbols = set(targets) | set(drifted)
    return sum(abs(targets.get(s, 0.0) - drifted.get(s, 0.0)) for s in symbols)


def run_weight_schedule(prices: pd.DataFrame,
                        targets: dict[pd.Timestamp, dict[str, float]],
                        cost_bps: float = 25.0,
                        initial_amount: float = 10_000.0) -> BacktestResult:
    """Simulate `targets` over `prices` per the module contract; `result.returns` are before costs on rebalance days, as in backtest.py."""
    if not targets:
        raise ValueError('The schedule has no target dates.')
    prices = _span_filled(prices.sort_index())
    schedule = _validated_targets(targets, prices)
    start = min(schedule)
    window = prices.loc[start:]
    returns = window.pct_change(fill_method=None)
    symbols = list(window.columns)
    cost_rate = cost_bps / 10_000.0

    nav_value = float(initial_amount)
    index_value = 1.0
    weights: dict[str, float] = {}
    nav_series, index_series, return_series, weight_rows = [], [], [], []
    rebalance_events = []

    for position, today in enumerate(window.index):
        portfolio_return = 0.0
        if position > 0:
            weights, portfolio_return = drift(weights, returns.iloc[position].to_dict())
            index_value *= 1.0 + portfolio_return
            nav_value *= 1.0 + portfolio_return

        if today in schedule:
            target = schedule[today]
            turnover = _turnover(target, weights)
            cost = turnover * cost_rate
            index_value *= 1.0 - cost
            nav_value *= 1.0 - cost
            rebalance_events.append({
                'date': today.strftime('%Y-%m-%d'),
                'turnover': turnover,
                'cost': cost,
                'trigger': 'schedule',
                'weights': dict(target),
            })
            weights = dict(target)

        nav_series.append(nav_value)
        index_series.append(index_value)
        return_series.append(portfolio_return)
        weight_rows.append([weights.get(s, 0.0) for s in symbols])

    dates = [d.strftime('%Y-%m-%d') for d in window.index]
    weights_over_time = pd.DataFrame(weight_rows, index=window.index, columns=symbols)
    index_values = np.asarray(index_series, dtype=float)

    return BacktestResult(
        dates=dates,
        nav=np.asarray(nav_series, dtype=float),
        index=index_values,
        drawdown=drawdown_series(index_values),
        returns=np.asarray(return_series, dtype=float),
        weights_over_time=weights_over_time,
        effective_asset_count=(weights_over_time > WEIGHT_EPSILON).sum(axis=1).to_numpy(),
        rebalance_events=rebalance_events,
        composition_events=[],
        cash_flows=[(dates[0], -float(initial_amount)), (dates[-1], float(nav_value))],
        symbols=symbols,
        effective_start=dates[0],
        effective_end=dates[-1],
    )
