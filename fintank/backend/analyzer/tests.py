from unittest.mock import patch

import numpy as np
import pandas as pd
from django.test import SimpleTestCase, override_settings

from analyzer.analyzer_utils import index_tools

# The configured cache points at Redis db 15; these cases exercise the
# transforms, so they run against locmem and clear between tests.
LOCMEM_CACHE = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'index-tools-tests',
    }
}


def _price_frame(dates, base=100.0, step=1.0):
    """Minimal stand-in for a metric parquet: every column the tools read."""
    n = len(dates)
    frame = pd.DataFrame({'date': dates})
    frame['adjClose'] = [base + step * i for i in range(n)]
    frame['volume'] = [1_000_000 + i for i in range(n)]
    frame['returns'] = np.linspace(0.001, 0.01, n)
    for column in index_tools.MA_COLUMNS.values():
        frame[column] = frame['adjClose'].rolling(2, min_periods=1).mean()
    for mapping in (index_tools.RETURN_COLUMNS, index_tools.VOLATILITY_COLUMNS,
                    index_tools.RETURN_TO_RISK_COLUMNS):
        for i, column in enumerate(mapping.values(), start=1):
            frame[column] = np.linspace(0.01 * i, 0.02 * i, n)
    return frame


def _dates(count, start='2020-01-01'):
    return [d.strftime('%Y-%m-%d') for d in pd.bdate_range(start, periods=count)]


@override_settings(CACHES=LOCMEM_CACHE)
class IndexPageConfigTests(SimpleTestCase):
    """The old page shipped peer lists half of which had no data behind them."""

    def test_every_slug_declares_the_required_fields(self):
        required = {'title', 'price_key', 'price_source', 'constituent_key',
                    'risk_key', 'peers'}
        for slug, config in index_tools.INDEX_PAGES.items():
            with self.subTest(slug=slug):
                self.assertTrue(required.issubset(config), f"{slug} is missing fields")
                self.assertIn(config['price_source'], ('index', 'etf'))
                self.assertTrue(config['peers'], f"{slug} has no peers")

    def test_every_peer_key_resolves_to_a_real_index(self):
        for slug, config in index_tools.INDEX_PAGES.items():
            for peer_key in config['peers']:
                with self.subTest(slug=slug, peer=peer_key):
                    self.assertIn(peer_key, index_tools.index_mappers)

    def test_no_slug_lists_itself_or_repeats_a_peer(self):
        for slug, config in index_tools.INDEX_PAGES.items():
            with self.subTest(slug=slug):
                self.assertEqual(len(config['peers']), len(set(config['peers'])))
                self.assertNotIn(config['price_key'], config['peers'])

    def test_constituent_keys_are_known_to_the_data_getter(self):
        valid = set(index_tools.data_getter.constituent_maps)
        for slug, config in index_tools.INDEX_PAGES.items():
            with self.subTest(slug=slug):
                self.assertIn(config['constituent_key'], valid)

    def test_unknown_slug_raises_key_error(self):
        with self.assertRaises(KeyError):
            index_tools.get_index_page_config('dow')

    def test_peers_drop_keys_with_no_parquet(self):
        with patch.dict(index_tools.INDEX_PAGES['sp500'],
                        {'peers': ['vix', 'not_a_real_index']}):
            keys = [peer['key'] for peer in index_tools.get_index_peers('sp500')]
        self.assertEqual(keys, ['vix'])


class SeriesHelperTests(SimpleTestCase):

    def test_nan_becomes_none_and_values_are_rounded(self):
        column = pd.Series([1.123456789, float('nan'), 2.0])
        self.assertEqual(index_tools._series_to_json(column), [1.123457, None, 2.0])

    def test_trim_keeps_only_the_requested_years(self):
        frame = pd.DataFrame({'date': _dates(1200, start='2015-01-01')})
        trimmed = index_tools._trim_to_years(frame, 1)
        span = (pd.to_datetime(trimmed['date'].iloc[-1])
                - pd.to_datetime(trimmed['date'].iloc[0])).days
        self.assertLessEqual(span, 366)
        self.assertEqual(trimmed['date'].iloc[-1], frame['date'].iloc[-1])

    def test_available_drops_columns_the_parquet_lacks(self):
        frame = pd.DataFrame({'10_day_ma': [1.0], '20_day_ma': [1.0]})
        self.assertEqual(index_tools._available(frame, index_tools.MA_COLUMNS),
                         {'ma_10': '10_day_ma', 'ma_20': '20_day_ma'})

    def test_symbol_batches_stay_under_the_limit_and_lose_nothing(self):
        symbols = [f'SYM{i}' for i in range(500)]
        batches = index_tools._batch_symbols(symbols, max_length=100)
        self.assertTrue(all(len(batch) <= 100 for batch in batches))
        self.assertEqual(','.join(batches).split(','), symbols)


class PeriodPerformanceTests(SimpleTestCase):
    """Header ribbon, derived from the price series instead of a browser-side
    FMP call with the API key in the bundle."""

    def test_percent_change_over_each_window(self):
        dates = _dates(300)
        closes = [100.0] * 299 + [110.0]
        performance = index_tools._period_performance(dates, closes)
        self.assertAlmostEqual(performance['1D'], 10.0, places=4)
        self.assertAlmostEqual(performance['1Y'], 10.0, places=4)

    def test_ytd_uses_last_close_of_the_prior_year(self):
        dates = ['2025-12-30', '2025-12-31', '2026-01-02', '2026-01-05']
        closes = [50.0, 100.0, 105.0, 120.0]
        performance = index_tools._period_performance(dates, closes)
        self.assertAlmostEqual(performance['YTD'], 20.0, places=4)

    def test_windows_longer_than_the_history_are_omitted(self):
        dates = _dates(10)
        performance = index_tools._period_performance(dates, [100.0] * 10)
        self.assertIn('5D', performance)
        self.assertNotIn('1Y', performance)

    def test_too_short_a_series_returns_nothing(self):
        self.assertEqual(index_tools._period_performance(['2026-01-02'], [100.0]), {})


class RollingBetaTests(SimpleTestCase):

    def test_beta_of_a_doubled_series_is_two(self):
        rng = np.random.default_rng(7)
        peer = pd.Series(rng.normal(0, 0.01, 300))
        base = peer * 2
        beta = index_tools._rolling_beta(base, peer, 30)
        self.assertAlmostEqual(beta.iloc[-1], 2.0, places=6)

    def test_beta_is_null_before_the_window_fills(self):
        rng = np.random.default_rng(7)
        peer = pd.Series(rng.normal(0, 0.01, 100))
        beta = index_tools._rolling_beta(peer, peer, 30)
        self.assertTrue(beta.iloc[:29].isna().all())
        self.assertAlmostEqual(beta.iloc[-1], 1.0, places=6)

    def test_flat_peer_gives_null_not_infinity(self):
        peer = pd.Series([0.0] * 60)
        base = pd.Series(np.linspace(0, 0.01, 60))
        beta = index_tools._rolling_beta(base, peer, 30)
        self.assertTrue(beta.isna().all())


@override_settings(CACHES=LOCMEM_CACHE)
class ComparisonTests(SimpleTestCase):

    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def _run(self, base_frame, peer_frame, slug='sp500', peer_key='vix', years=5):
        with patch.object(index_tools, '_load_price_frame', return_value=base_frame), \
             patch.object(index_tools.data_getter, 'load_index_parquet', return_value=peer_frame):
            return index_tools.get_index_comparison(slug, peer_key, years=years)

    def test_spreads_are_base_minus_peer(self):
        dates = _dates(400)
        base, peer = _price_frame(dates), _price_frame(dates)
        peer[index_tools.RETURN_COLUMNS['ret_30']] = (
            peer[index_tools.RETURN_COLUMNS['ret_30']] - 0.005)

        payload = self._run(base, peer)
        spread = payload['metrics']['return_spread']['ret_30']
        self.assertTrue(all(abs(v - 0.005) < 1e-6 for v in spread))

    def test_only_overlapping_dates_survive(self):
        base = _price_frame(_dates(300, start='2020-01-01'))
        peer = _price_frame(_dates(300, start='2020-06-01'))

        payload = self._run(base, peer)
        overlap = set(base['date']) & set(peer['date'])
        self.assertEqual(len(payload['dates']), len(overlap))
        self.assertTrue(set(payload['dates']).issubset(overlap))

    def test_price_levels_carry_both_sides_for_the_vix_chart(self):
        dates = _dates(300)
        payload = self._run(_price_frame(dates), _price_frame(dates, base=20.0))
        price = payload['metrics']['price']['adjClose']
        self.assertEqual(set(price), {'base', 'peer'})
        self.assertEqual(len(price['peer']), len(payload['dates']))
        self.assertNotEqual(price['base'][-1], price['peer'][-1])

    def test_moving_averages_carry_both_sides(self):
        dates = _dates(300)
        payload = self._run(_price_frame(dates), _price_frame(dates, base=50.0))
        ma = payload['metrics']['moving_average']['ma_10']
        self.assertEqual(set(ma), {'base', 'peer'})
        self.assertEqual(len(ma['base']), len(payload['dates']))
        self.assertNotEqual(ma['base'][-1], ma['peer'][-1])

    def test_every_series_is_the_same_length_as_dates(self):
        dates = _dates(800)
        payload = self._run(_price_frame(dates), _price_frame(dates), years=1)
        expected = len(payload['dates'])
        for family, series_map in payload['metrics'].items():
            for key, values in series_map.items():
                with self.subTest(family=family, metric=key):
                    if isinstance(values, dict):
                        self.assertEqual(len(values['base']), expected)
                        self.assertEqual(len(values['peer']), expected)
                    else:
                        self.assertEqual(len(values), expected)

    def test_beta_survives_trimming_with_values_at_the_first_visible_date(self):
        """Rolling maths runs on full history, so a trimmed window is not null
        at its left edge -- the reason trimming happens last."""
        dates = _dates(900)
        payload = self._run(_price_frame(dates), _price_frame(dates, base=80.0), years=1)
        beta = payload['metrics']['beta']['beta_120']
        self.assertIsNotNone(beta[0])

    def test_missing_columns_are_skipped_not_nulled(self):
        dates = _dates(300)
        base = _price_frame(dates).drop(columns=[index_tools.RETURN_COLUMNS['ret_3y']])
        payload = self._run(base, _price_frame(dates))
        self.assertNotIn('ret_3y', payload['metrics']['return_spread'])
        self.assertIn('ret_30', payload['metrics']['return_spread'])

    def test_unknown_peer_raises_key_error(self):
        dates = _dates(50)
        with self.assertRaises(KeyError):
            self._run(_price_frame(dates), _price_frame(dates), peer_key='not_an_index')

    def test_no_overlap_raises_key_error(self):
        base = _price_frame(_dates(50, start='2010-01-01'))
        peer = _price_frame(_dates(50, start='2020-01-01'))
        with self.assertRaises(KeyError):
            self._run(base, peer)

    def test_result_is_served_from_cache_on_the_second_call(self):
        dates = _dates(200)
        base, peer = _price_frame(dates), _price_frame(dates)
        with patch.object(index_tools, '_load_price_frame', return_value=base) as loader, \
             patch.object(index_tools.data_getter, 'load_index_parquet', return_value=peer):
            index_tools.get_index_comparison('sp500', 'vix')
            index_tools.get_index_comparison('sp500', 'vix')
        self.assertEqual(loader.call_count, 1)


@override_settings(CACHES=LOCMEM_CACHE)
class RiskTests(SimpleTestCase):

    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    @staticmethod
    def _frame():
        return pd.DataFrame({
            'symbol': ['AAA', 'BBB', 'CCC'],
            'weight': [0.05, 0.03, 0.01],
            'annualized_vol': [0.4, 0.3, 0.2],
            'contr_to_vol': [0.02, 0.01, 0.005],
            'pct_contr_to_vol': [0.10, 0.05, 0.02],
            'period_return': [0.2, 0.4, 0.1],
            'contr_to_return': [0.01, 0.012, 0.001],
            'window_days': [90, 90, 90],
            'as_of': ['2026-07-31'] * 3,
        })

    def test_sections_are_sorted_independently(self):
        with patch.object(index_tools.data_getter, 'load_contr_to_var', return_value=self._frame()):
            payload = index_tools.get_index_risk('sp500')

        self.assertEqual([r['symbol'] for r in payload['contribution_to_volatility']],
                         ['AAA', 'BBB', 'CCC'])
        self.assertEqual([r['symbol'] for r in payload['period_return']],
                         ['BBB', 'AAA', 'CCC'])
        self.assertEqual(payload['as_of'], '2026-07-31')
        self.assertEqual(payload['window_days'], 90)
        self.assertEqual(payload['constituent_count'], 3)

    def test_limit_is_honoured(self):
        with patch.object(index_tools.data_getter, 'load_contr_to_var', return_value=self._frame()):
            payload = index_tools.get_index_risk('sp500', limit=2)
        self.assertEqual(len(payload['contribution_to_volatility']), 2)

    def test_empty_snapshot_raises_key_error(self):
        with patch.object(index_tools.data_getter, 'load_contr_to_var', return_value=pd.DataFrame()):
            with self.assertRaises(KeyError):
                index_tools.get_index_risk('sp500')


@override_settings(CACHES=LOCMEM_CACHE)
class QuotesTests(SimpleTestCase):

    CONSTITUENTS = [{'asset': 'AAA'}, {'asset': 'BBB'}, {'asset': 'CCC'}, {'asset': None}]
    QUOTES = [
        {'symbol': 'AAA', 'name': 'Alpha', 'changePercentage': -1.5, 'price': 60.0, 'marketCap': 1e9},
        {'symbol': 'BBB', 'name': 'Beta', 'changePercentage': 3.2, 'price': 50.0, 'marketCap': 2e9},
        {'symbol': 'CCC', 'name': 'Gamma', 'changePercentage': 0.4, 'price': 10.0, 'marketCap': 3e8},
        {'symbol': 'DDD', 'name': 'Delta', 'changePercentage': 1.0, 'price': 5.0, 'marketCap': 1e8},
    ]

    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    METRICS = pd.DataFrame({'symbol': ['AAA', 'BBB', 'DDD'], 'pe': [30.0, 10.0, -500.0]})

    def _run(self, quotes=None, metrics=None):
        class _Response:
            def __init__(self, payload):
                self._payload = payload

            def raise_for_status(self):
                return None

            def json(self):
                return self._payload

        with patch.object(index_tools.data_getter, 'get_index_constituents',
                          return_value=self.CONSTITUENTS), \
             patch.object(index_tools.data_getter, 'load_factor_metrics',
                          **({'side_effect': metrics} if isinstance(metrics, Exception)
                             else {'return_value': self.METRICS if metrics is None else metrics})), \
             patch('utils.fmp_stable.requests.get',
                   return_value=_Response(self.QUOTES if quotes is None else quotes)), \
             patch.object(index_tools, 'is_market_open_now', return_value=False):
            return index_tools.get_index_quotes('sp500')

    def test_movers_are_ranked_by_change(self):
        payload = self._run()
        self.assertEqual(payload['top_performers'][0]['symbol'], 'BBB')
        self.assertEqual(payload['bottom_performers'][0]['symbol'], 'AAA')

    def test_valuations_are_pe_ascending_and_exclude_null_and_negative_pe(self):
        """A negative multiple is no earnings, not a bargain -- the old view
        sorted it to the top of the table."""
        payload = self._run()
        self.assertEqual([r['symbol'] for r in payload['valuations']], ['BBB', 'AAA'])

    def test_payload_carries_the_fields_the_table_renders(self):
        payload = self._run()
        self.assertEqual(set(payload['valuations'][0]),
                         {'symbol', 'name', 'pe', 'eps', 'changesPercentage',
                          'price', 'marketCap'})

    def test_eps_is_price_over_positive_pe(self):
        payload = self._run()
        by_symbol = {r['symbol']: r for r in payload['top_performers']}
        self.assertEqual(by_symbol['BBB']['eps'], 5.0)
        self.assertIsNone(by_symbol['DDD']['eps'])
        self.assertIsNone(by_symbol['CCC']['eps'])

    def test_missing_factor_metrics_still_returns_movers(self):
        payload = self._run(metrics=FileNotFoundError('nope'))
        self.assertTrue(payload['top_performers'])
        self.assertEqual(payload['valuations'], [])

    def test_no_quotes_raises_key_error(self):
        with self.assertRaises(KeyError):
            self._run(quotes=[])

    def test_bad_pe_values_drop_only_their_own_row(self):
        metrics = pd.DataFrame({'symbol': ['AAA', 'BBB', 'CCC', 'DDD'],
                                'pe': ['x', np.nan, np.inf, 12.0]})
        self.assertEqual(self._pe_map(metrics), {'DDD': 12.0})

    def _pe_map(self, metrics):
        with patch.object(index_tools.data_getter, 'load_factor_metrics',
                          return_value=metrics):
            return index_tools._pe_by_symbol('sp500_risk')

    def _quotes_timeout(self, metrics):
        with patch.object(index_tools.cache, 'set') as cache_set:
            self._run(metrics=metrics)
        return [c for c in cache_set.call_args_list
                if not str(c.args[0]).startswith('index:pe_map')][-1]

    def test_payload_is_cached_briefly_when_pe_map_is_empty(self):
        call = self._quotes_timeout(FileNotFoundError('nope'))
        self.assertEqual(call.kwargs['timeout'], 900)

    def test_payload_is_cached_for_full_ttl_with_pe_map(self):
        call = self._quotes_timeout(None)
        self.assertEqual(call.kwargs['timeout'], index_tools.CACHE_TTL)


@override_settings(CACHES=LOCMEM_CACHE)
class FactorRankTests(SimpleTestCase):
    """Decile packs for /factor-performance, from the factor_metrics parquet."""

    SECTORS = ['Technology', 'Energy', 'Utilities']

    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    @classmethod
    def _frame(cls, n=120):
        rng = np.random.default_rng(3)
        return pd.DataFrame({
            'symbol': [f'S{i:04d}' for i in range(n)],
            'name': [f'Name {i}' for i in range(n)],
            'sector': [cls.SECTORS[i % len(cls.SECTORS)] for i in range(n)],
            'as_of': ['2026-08-05'] * n,
            '1M': rng.normal(0, 5, n), '3M': rng.normal(0, 8, n),
            '6M': rng.normal(0, 12, n), 'ytd': rng.normal(0, 15, n),
            '1MSTD': rng.uniform(0.005, 0.03, n),
            '3MSTD': rng.uniform(0.005, 0.03, n),
            '6MSTD': rng.uniform(0.005, 0.03, n),
            'YTDSTD': rng.uniform(0.005, 0.03, n),
            'beta': rng.uniform(0.4, 2.0, n),
            'div_yield': rng.uniform(0, 6, n), 'pe': rng.uniform(5, 60, n),
            'pb': rng.uniform(0.5, 20, n), 'psales': rng.uniform(0.5, 15, n),
            'pcf': rng.uniform(2, 40, n), 'roe': rng.uniform(-0.2, 1.5, n),
            'cfd': rng.uniform(0, 3, n), 'debt_equity': rng.uniform(0, 4, n),
            'fcf': rng.uniform(-5, 20, n),
        })

    def _run(self, frame=None, frequency='1M', universe='sp500'):
        from analyzer.analyzer_utils import factor_tools
        with patch.object(factor_tools.data_getter, 'load_factor_metrics',
                          return_value=self._frame() if frame is None else frame):
            return factor_tools.get_factor_ranks(frequency, universe)

    def test_pack_carries_every_key_the_page_reads_and_no_interest_coverage(self):
        from analyzer.analyzer_utils import factor_tools
        payload = self._run()
        expected = {'pe', 'ps', 'pb', 'pcf', 'div', 'fcf', 'roe', 'de', 'cfd',
                    'beta', 'stdevone', 'stdevthree', 'stdevsix', 'stdevytd',
                    'sectors'}
        self.assertEqual(set(payload['data']), expected)
        self.assertNotIn('int_cov', payload['data'])
        self.assertEqual(set(factor_tools.FACTOR_COLUMNS), expected)

    def test_each_pack_has_the_four_fields_the_charter_reads(self):
        for key, pack in self._run()['data'].items():
            with self.subTest(metric=key):
                self.assertEqual(set(pack),
                                 {'buckets', 'values', 'bucket_holdings', 'bucket_keys'})
                self.assertEqual(len(pack['buckets']), len(pack['values']))
                self.assertEqual(pack['bucket_keys'], pack['buckets'])

    def test_no_stock_is_dropped_from_the_last_bucket(self):
        """The legacy loop sliced before deciding to jump i to len(data), so a
        remainder tail landed in no bucket at all."""
        frame = self._frame(n=205)
        pack = self._run(frame=frame)['data']['pe']
        total = sum(len(v) for v in pack['bucket_holdings'].values())
        self.assertEqual(total, 205)

    def test_ten_buckets_above_a_hundred_rows_and_five_at_or_below(self):
        """Two universes, so the second call cannot hit the first's cache entry."""
        self.assertEqual(
            len(self._run(frame=self._frame(n=205), universe='sp500')['data']['pe']['buckets']), 10)
        self.assertEqual(
            len(self._run(frame=self._frame(n=80), universe='nas')['data']['pe']['buckets']), 5)

    def test_beta_buckets_rank_on_beta_not_price_to_cash_flow(self):
        """Every legacy frequency method read beta = self.get_pcf_metrics(...)."""
        frame = self._frame()
        payload = self._run(frame=frame)['data']
        beta_top = [s['metric'] for s in payload['beta']['bucket_holdings']['Q1']]
        pcf_top = [s['metric'] for s in payload['pcf']['bucket_holdings']['Q1']]
        self.assertNotEqual(beta_top, pcf_top)
        self.assertAlmostEqual(max(beta_top), frame['beta'].max(), places=6)

    def test_bucket_value_is_the_equal_weighted_mean_return(self):
        """prod(1 + w*r) - 1 compounds one asset across time; aggregating many
        assets within one period is a weighted sum."""
        frame = self._frame(n=20)
        pack = self._run(frame=frame)['data']['pe']
        top = pack['bucket_holdings']['Q1']
        expected = sum(s['return'] for s in top) / len(top) / 100
        self.assertAlmostEqual(pack['values'][0], round(expected * 100, 2), places=2)

    def test_buckets_are_ordered_by_the_metric_descending(self):
        pack = self._run()['data']['pe']
        first = [s['metric'] for s in pack['bucket_holdings']['Q1']]
        last = [s['metric'] for s in pack['bucket_holdings'][pack['buckets'][-1]]]
        self.assertGreater(min(first), max(last))

    def test_nulls_are_dropped_per_metric_not_per_row(self):
        """One null pe must not remove the stock from the roe chart."""
        frame = self._frame(n=120)
        frame.loc[0, 'pe'] = np.nan
        payload = self._run(frame=frame)['data']
        pe_count = sum(len(v) for v in payload['pe']['bucket_holdings'].values())
        roe_count = sum(len(v) for v in payload['roe']['bucket_holdings'].values())
        self.assertEqual(pe_count, 119)
        self.assertEqual(roe_count, 120)

    def test_a_column_too_sparse_to_bucket_returns_an_empty_pack(self):
        """The legacy int(len/5) == 0 path raised ZeroDivisionError."""
        frame = self._frame(n=120)
        frame['cfd'] = np.nan
        frame.loc[:1, 'cfd'] = [1.0, 2.0]
        pack = self._run(frame=frame)['data']['cfd']
        self.assertEqual(pack['buckets'], [])
        self.assertEqual(pack['bucket_holdings'], {})

    def test_sectors_are_grouped_not_bucketed(self):
        pack = self._run()['data']['sectors']
        self.assertEqual(sorted(pack['buckets']), sorted(self.SECTORS))

    def test_unknown_universe_and_frequency_raise_key_error(self):
        from analyzer.analyzer_utils import factor_tools
        with self.assertRaises(KeyError):
            factor_tools.get_factor_ranks('1M', 'not_a_universe')
        with self.assertRaises(KeyError):
            factor_tools.get_factor_ranks('9M', 'sp500')

    def test_empty_snapshot_raises_key_error(self):
        with self.assertRaises(KeyError):
            self._run(frame=pd.DataFrame())

    def test_result_is_served_from_cache_on_the_second_call(self):
        from analyzer.analyzer_utils import factor_tools
        with patch.object(factor_tools.data_getter, 'load_factor_metrics',
                          return_value=self._frame()) as loader:
            factor_tools.get_factor_ranks('1M', 'sp500')
            factor_tools.get_factor_ranks('1M', 'sp500')
        self.assertEqual(loader.call_count, 1)

    def test_every_metric_pack_ranks_on_its_own_column(self):
        """A swapped entry in FACTOR_COLUMNS would leave every other test green."""
        from analyzer.analyzer_utils import factor_tools
        frame = self._frame()
        payload = self._run(frame=frame)['data']
        for key, column in factor_tools.FACTOR_COLUMNS.items():
            if key == 'sectors':
                continue
            with self.subTest(metric=key):
                top = [s['metric'] for s in payload[key]['bucket_holdings']['Q1']]
                self.assertAlmostEqual(max(top), frame[column].max(), places=6)

    def test_endpoint_routes_and_maps_unknown_universe_to_404(self):
        from django.test import Client
        from django.urls import reverse
        self.assertEqual(reverse('stock_quintiles', args=['1M', 'sp500']),
                         '/api/getstockquintiles/1M/sp500/')
        self.assertEqual(Client().get('/api/getstockquintiles/1M/not_a_universe/').status_code, 404)


@override_settings(CACHES=LOCMEM_CACHE)
class JsonSafeFloatTests(SimpleTestCase):
    """DRF's JSON renderer rejects NaN *and* ±inf. The guards only caught NaN.

    `v != v` is true for NaN only -- inf compares equal to itself, so it slid
    past every normaliser and blew up in the renderer, after the view had
    already returned 200. RQP.TO (a target-maturity bond ETF) carries an inf in
    its return-to-risk series, which is what made that one symbol 500.
    """

    def test_series_to_json_nulls_out_infinities_as_well_as_nan(self):
        from analyzer.analyzer_utils.CorePerformanceTools import _series_to_json
        column = pd.Series([1.0, float('nan'), float('inf'), float('-inf'), 2.5])
        self.assertEqual(_series_to_json(column), [1.0, None, None, None, 2.5])

    def test_series_to_json_output_survives_the_drf_renderer(self):
        from rest_framework.renderers import JSONRenderer
        from analyzer.analyzer_utils.CorePerformanceTools import _series_to_json
        payload = _series_to_json(pd.Series([float('inf'), 1.0]))
        JSONRenderer().render({'series': payload})

    def test_json_safe_recurses_through_nested_containers(self):
        from analyzer.analyzer_utils.CorePerformanceTools import json_safe
        payload = {'a': float('inf'), 'b': [float('nan'), {'c': float('-inf')}]}
        self.assertEqual(json_safe(payload), {'a': None, 'b': [None, {'c': None}]})

    def test_json_safe_leaves_finite_values_and_non_numbers_alone(self):
        from analyzer.analyzer_utils.CorePerformanceTools import json_safe
        payload = {'sym': 'SPY', 'beta': 1.0, 'n': 3, 'flag': True, 'gone': None}
        self.assertEqual(json_safe(payload), payload)


@override_settings(CACHES=LOCMEM_CACHE)
class CompanyProfileRenderTests(SimpleTestCase):
    """ETF records carry NaN in equity-only fields, so every ETF 500'd here."""

    def _fetch(self, record):
        from django.test import Client
        from analyzer import views
        with patch('analyzer.views.cache.get', return_value=b'ignored'), \
             patch.object(views.data_getter, 'file_decompressor', return_value=record):
            return Client().get('/api/company-profiles/SPY/')

    def test_profile_with_nan_and_inf_fields_still_renders(self):
        import json as _json
        response = self._fetch({'SPY': {
            'symbol': 'SPY', 'ceo': float('nan'), 'no_of_employees': float('nan'),
            'beta': 1.0, 'ratio': float('inf'),
        }})
        self.assertEqual(response.status_code, 200)
        body = _json.loads(response.content)
        self.assertIsNone(body['ceo'])
        self.assertIsNone(body['no_of_employees'])
        self.assertIsNone(body['ratio'])
        self.assertEqual(body['beta'], 1.0)
        self.assertEqual(body['symbol'], 'SPY')

    def test_cached_blob_written_before_the_fix_heals_on_read(self):
        """json.dumps writes Infinity happily; json.loads reads it back.

        So a payload cached by the old code stays poisoned for its whole 24h
        TTL. Reading has to re-normalise or the endpoint keeps 500ing long
        after the code is correct.
        """
        import gzip as _gzip, json as _json
        from analyzer.analyzer_utils.CorePerformanceTools import _load_cached_json
        poisoned = _gzip.compress(
            _json.dumps({'series': {'up_down_days_30': [1.0, float('inf')]}}).encode()
        )
        self.assertIn(b'Infinity', _gzip.decompress(poisoned))
        self.assertEqual(
            _load_cached_json(poisoned),
            {'series': {'up_down_days_30': [1.0, None]}},
        )


@override_settings(CACHES=LOCMEM_CACHE)
class UniverseIndexCacheTests(SimpleTestCase):
    """A degraded index build must not be cached for the full day."""

    LISTS = {
        'sp500': [{'asset': 'AAPL'}, {'asset': 'MSFT'}],
        'nasdaq': [{'asset': 'AAPL'}],
        'r2000': [], 'rmicro': [], 'tsx': [{'asset': 'SHOP.TO'}],
        'tsx_small_cap': [], 'msci_eafe': [], 'msci_sm': [],
    }

    def setUp(self):
        from unittest.mock import Mock
        from django.core.cache import cache
        from analyzer.analyzer_utils import universe_lookup

        cache.clear()
        self.lookup = universe_lookup
        self.cache = cache
        self.spy = Mock(wraps=cache)
        patcher = patch.object(universe_lookup, 'cache', self.spy)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _constituents(self, failing=()):
        def fetch(key):
            if key in failing:
                raise OSError(f"S3 read failed for {key}")
            return self.LISTS[key]
        return patch.object(self.lookup.data_getter, 'get_index_constituents',
                            side_effect=fetch)

    def _index_timeout(self):
        timeouts = [c.kwargs['timeout'] for c in self.spy.set.call_args_list
                    if c.args[0] == self.lookup.CACHE_KEY]
        return timeouts[-1]

    def _expire_index(self):
        self.cache.delete(self.lookup.CACHE_KEY)
        self.spy.set.reset_mock()

    def test_a_complete_build_is_cached_for_a_day(self):
        with self._constituents():
            index = self.lookup.get_symbol_universe_index()

        self.assertEqual(index['AAPL'], ['sp500', 'nas'])
        self.assertEqual(self._index_timeout(), self.lookup.CACHE_TIMEOUT)

    def test_a_complete_build_is_served_from_cache_without_s3(self):
        with self._constituents() as fetch:
            self.lookup.get_symbol_universe_index()
            calls = fetch.call_count
            self.lookup.get_symbol_universe_index()

        self.assertEqual(fetch.call_count, calls)

    def test_a_partial_build_is_retried_once_then_cached_for_a_day(self):
        with self._constituents(failing={'nasdaq'}):
            index = self.lookup.get_symbol_universe_index()
            self.assertEqual(index['AAPL'], ['sp500'])
            self.assertEqual(self._index_timeout(), self.lookup.PARTIAL_TIMEOUT)

            self._expire_index()
            self.lookup.get_symbol_universe_index()
            self.assertEqual(self._index_timeout(), self.lookup.CACHE_TIMEOUT)

    def test_a_partial_build_that_recovers_gets_a_full_ttl_and_resets_the_retry(self):
        with self._constituents(failing={'nasdaq'}):
            self.lookup.get_symbol_universe_index()
        self._expire_index()
        with self._constituents():
            index = self.lookup.get_symbol_universe_index()

        self.assertEqual(index['AAPL'], ['sp500', 'nas'])
        self.assertEqual(self._index_timeout(), self.lookup.CACHE_TIMEOUT)
        self.assertIsNone(self.cache.get(self.lookup.PARTIAL_RETRY_KEY))

    def test_a_total_failure_is_not_cached_and_raises(self):
        with self._constituents(failing=set(self.LISTS)):
            with self.assertRaises(self.lookup.UniverseIndexUnavailable):
                self.lookup.get_symbol_universe_index()

        self.assertIsNone(self.cache.get(self.lookup.CACHE_KEY))

    def test_a_total_failure_does_not_rehit_s3_on_every_request(self):
        with self._constituents(failing=set(self.LISTS)) as fetch:
            with self.assertRaises(self.lookup.UniverseIndexUnavailable):
                self.lookup.get_symbol_universe_index()
            calls = fetch.call_count
            with self.assertRaises(self.lookup.UniverseIndexUnavailable):
                self.lookup.get_symbol_universe_index()

        self.assertEqual(fetch.call_count, calls)

    def test_resolve_universes_keeps_priority_order(self):
        with self._constituents():
            self.assertEqual(self.lookup.resolve_universes('aapl'), ['sp500', 'nas'])
            self.assertEqual(self.lookup.resolve_universes('ZZZZ'), [])


@override_settings(CACHES=LOCMEM_CACHE)
class ResolvedStatementsTests(SimpleTestCase):
    """The candidate walk falls through real failures, not just absences."""

    def setUp(self):
        from django.core.cache import cache
        from analyzer.analyzer_utils import CorePerformanceTools, universe_lookup

        cache.clear()
        self.tools = CorePerformanceTools
        self.lookup = universe_lookup
        self.calls = []

    def _run(self, symbol, outcomes, candidates=('sp500', 'nas')):
        """outcomes: universe -> exception to raise, or absent to succeed."""
        def fetch(sym, universe, statement_type):
            self.calls.append((sym, universe))
            if universe in outcomes:
                raise outcomes[universe]
            return {'symbol': sym, 'universe': universe, 'data': []}

        with patch.object(self.lookup, 'resolve_universes', return_value=list(candidates)), \
             patch.object(self.tools, 'get_financial_statements', side_effect=fetch):
            return self.tools.get_financial_statements_resolved(symbol, 'income_statements')

    def test_the_first_candidate_with_data_wins(self):
        payload = self._run('AAPL', {})

        self.assertEqual(payload['universe'], 'sp500')
        self.assertEqual(self.calls, [('AAPL', 'sp500')])

    def test_an_absent_symbol_falls_through_to_the_next_candidate(self):
        payload = self._run('AAPL', {'sp500': KeyError('absent')})

        self.assertEqual(payload['universe'], 'nas')

    def test_a_real_error_falls_through_to_the_next_candidate(self):
        payload = self._run('AAPL', {'sp500': OSError('S3 timeout')})

        self.assertEqual(payload['universe'], 'nas')

    def test_a_failed_candidate_is_not_retried_within_the_window(self):
        self._run('AAPL', {'sp500': OSError('S3 timeout')})
        self.calls.clear()
        payload = self._run('AAPL', {'sp500': OSError('S3 timeout')})

        self.assertEqual(payload['universe'], 'nas')
        self.assertEqual(self.calls, [('AAPL', 'nas')])

    def test_the_failure_marker_does_not_affect_other_symbols(self):
        self._run('AAPL', {'sp500': OSError('S3 timeout')})
        self.calls.clear()
        payload = self._run('MSFT', {})

        self.assertEqual(payload['universe'], 'sp500')
        self.assertEqual(self.calls, [('MSFT', 'sp500')])

    def test_absent_everywhere_is_still_a_key_error(self):
        with self.assertRaises(KeyError):
            self._run('AAPL', {'sp500': KeyError('a'), 'nas': KeyError('b')})

    def test_no_candidates_is_still_a_key_error(self):
        with self.assertRaises(KeyError):
            self._run('ZZZZ', {}, candidates=())

    def test_a_real_error_with_no_fallback_is_not_reported_as_absent(self):
        with self.assertRaises(RuntimeError) as ctx:
            self._run('AAPL', {'sp500': OSError('S3 timeout'), 'nas': KeyError('b')})

        self.assertNotIsInstance(ctx.exception, KeyError)
        self.assertIn('OSError', str(ctx.exception))


@override_settings(CACHES=LOCMEM_CACHE)
class StatementsEndpointTests(SimpleTestCase):

    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def _get(self, **getter):
        from django.test import Client
        from analyzer.analyzer_utils import CorePerformanceTools
        with patch.object(CorePerformanceTools, 'get_financial_statements_resolved', **getter):
            return Client().get('/api/financial-statements/AAPL/income_statements/')

    def test_success_is_200(self):
        response = self._get(return_value={'symbol': 'AAPL', 'data': []})
        self.assertEqual(response.status_code, 200)

    def test_unknown_symbol_is_still_404(self):
        response = self._get(side_effect=KeyError('absent'))
        self.assertEqual(response.status_code, 404)

    def test_an_unavailable_universe_index_is_503(self):
        from analyzer.analyzer_utils.universe_lookup import UniverseIndexUnavailable
        response = self._get(side_effect=UniverseIndexUnavailable('S3 down'))
        self.assertEqual(response.status_code, 503)

    def test_a_load_failure_is_500(self):
        response = self._get(side_effect=RuntimeError('every candidate failed'))
        self.assertEqual(response.status_code, 500)

    def test_an_invalid_statement_type_is_still_400(self):
        from django.test import Client
        response = Client().get('/api/financial-statements/t/a/')
        self.assertEqual(response.status_code, 400)

    def test_infinite_values_in_a_statement_render_as_null(self):
        import json as _json
        from django.test import Client
        from analyzer.analyzer_utils import CorePerformanceTools, universe_lookup
        frame = pd.DataFrame({'symbol': ['AAPL'], 'date': ['2025-12-31'],
                              'revenue': [np.nan], 'margin': [np.inf], 'eps': [1.5]})
        with patch.object(universe_lookup, 'resolve_universes', return_value=['sp500']), \
             patch.object(CorePerformanceTools.data_getter, 'load_financial_statements',
                          return_value=frame):
            response = Client().get('/api/financial-statements/AAPL/income_statements/')

        self.assertEqual(response.status_code, 200)
        row = _json.loads(response.content)['data'][0]
        self.assertIsNone(row['revenue'])
        self.assertIsNone(row['margin'])
        self.assertEqual(row['eps'], 1.5)


@override_settings(CACHES=LOCMEM_CACHE)
class StockQuoteTests(SimpleTestCase):
    """One FMP call per symbol per TTL, shared by every viewer."""

    ROW = {
        'symbol': 'ARX.TO', 'name': 'ARC Resources Ltd.', 'price': 33.91,
        'changePercentage': 0.7128, 'change': 0.24, 'volume': 1814968,
        'dayLow': 33.64, 'dayHigh': 34.16, 'yearLow': 21.14, 'yearHigh': 34.4,
        'marketCap': 19208804549, 'priceAvg50': 32.5174, 'priceAvg200': 28.63255,
        'exchange': 'TSX', 'open': 33.65, 'previousClose': 33.67,
        'timestamp': 1788552001, 'unexpected': 'dropped',
    }

    class _Response:
        def __init__(self, status_code=200, body=None, text=False):
            self.status_code = status_code
            self._body = body
            self._text = text

        def json(self):
            if self._text:
                raise ValueError('not json')
            return self._body

    def setUp(self):
        from django.core.cache import cache
        from analyzer.analyzer_utils import stock_quote

        cache.clear()
        self.cache = cache
        self.sq = stock_quote
        ttl = patch.object(stock_quote, '_quote_ttl', return_value=900)
        ttl.start()
        self.addCleanup(ttl.stop)

    def _get(self, *responses, symbol='arx.to'):
        with patch.object(self.sq.requests, 'get', side_effect=list(responses)) as get:
            result = self.sq.get_stock_quote(symbol)
        return result, get

    def test_returns_all_quote_fields_and_nothing_else(self):
        payload, _ = self._get(self._Response(body=[self.ROW]))

        self.assertEqual(set(payload['quote']), set(self.sq.QUOTE_FIELDS))
        self.assertEqual(payload['quote']['price'], 33.91)
        self.assertFalse(payload['stale_cache'])

    def test_requests_one_symbol_upper_cased(self):
        _, get = self._get(self._Response(body=[self.ROW]))

        self.assertEqual(get.call_args.kwargs['params']['symbol'], 'ARX.TO')

    def test_a_second_viewer_reads_the_cache(self):
        self._get(self._Response(body=[self.ROW]))
        with patch.object(self.sq.requests, 'get') as get:
            payload = self.sq.get_stock_quote('ARX.TO')

        get.assert_not_called()
        self.assertEqual(payload['quote']['symbol'], 'ARX.TO')

    def test_an_empty_list_is_not_found_and_remembered(self):
        with self.assertRaises(KeyError):
            self._get(self._Response(body=[]), symbol='ZZZZ')
        with patch.object(self.sq.requests, 'get') as get:
            with self.assertRaises(KeyError):
                self.sq.get_stock_quote('ZZZZ')
        get.assert_not_called()

    def test_provider_errors_are_unavailable_without_echoing_the_body(self):
        cases = [
            self._Response(401, {'Error Message': 'Invalid API KEY. apikey=secret'}),
            self._Response(400, text=True),
            self._Response(429, {'Error Message': 'Limit Reach'}),
            self._Response(200, {'Error Message': 'apikey=secret'}),
        ]
        for response in cases:
            self.cache.clear()
            with self.assertRaises(self.sq.QuoteUnavailable) as ctx:
                self._get(response)
            self.assertNotIn('secret', str(ctx.exception))

    def test_a_network_error_is_unavailable(self):
        import requests as _requests
        with patch.object(self.sq.requests, 'get', side_effect=_requests.ConnectionError('boom')):
            with self.assertRaises(self.sq.QuoteUnavailable):
                self.sq.get_stock_quote('ARX.TO')

    def test_an_outage_serves_the_last_good_quote(self):
        self._get(self._Response(body=[self.ROW]))
        self.cache.delete(self.sq._keys('ARX.TO')['fresh'])

        payload, _ = self._get(self._Response(503, {}))

        self.assertTrue(payload['stale_cache'])
        self.assertEqual(payload['quote']['price'], 33.91)

    def test_a_concurrent_viewer_does_not_call_fmp(self):
        self._get(self._Response(body=[self.ROW]))
        keys = self.sq._keys('ARX.TO')
        self.cache.delete(keys['fresh'])
        self.cache.add(keys['lock'], 1)

        with patch.object(self.sq.requests, 'get') as get:
            payload = self.sq.get_stock_quote('ARX.TO')

        get.assert_not_called()
        self.assertTrue(payload['stale_cache'])
        self.assertIsNotNone(self.cache.get(keys['lock']))

    def test_the_lock_is_released_after_a_fetch(self):
        self._get(self._Response(body=[self.ROW]))
        self.assertIsNone(self.cache.get(self.sq._keys('ARX.TO')['lock']))

    def test_non_finite_values_render_as_null(self):
        payload, _ = self._get(self._Response(body=[dict(self.ROW, priceAvg200=float('inf'))]))
        self.assertIsNone(payload['quote']['priceAvg200'])

    def test_an_empty_body_for_a_known_symbol_serves_the_last_good_quote(self):
        self._get(self._Response(body=[self.ROW]))
        keys = self.sq._keys('ARX.TO')
        self.cache.delete(keys['fresh'])

        payload, _ = self._get(self._Response(body=[]))

        self.assertTrue(payload['stale_cache'])
        self.assertIsNone(self.cache.get(keys['missing']))

    def test_a_waiter_with_nothing_to_serve_gives_up_without_calling_fmp(self):
        keys = self.sq._keys('ARX.TO')
        self.cache.add(keys['lock'], 1)

        with patch.object(self.sq, 'LOCK_WAIT_SECONDS', 0.05), \
             patch.object(self.sq.requests, 'get') as get:
            with self.assertRaises(self.sq.QuoteUnavailable):
                self.sq.get_stock_quote('ARX.TO')

        get.assert_not_called()
        self.assertIsNotNone(self.cache.get(keys['lock']))

    def test_a_waiter_returns_the_holders_quote_once_it_lands(self):
        keys = self.sq._keys('ARX.TO')
        self.cache.add(keys['lock'], 1)
        self.sq._store(keys['fresh'], {'quote': {'symbol': 'ARX.TO'}, 'stale_cache': False}, 900)

        with patch.object(self.sq.requests, 'get') as get:
            payload = self.sq.get_stock_quote('ARX.TO')

        get.assert_not_called()
        self.assertEqual(payload['quote']['symbol'], 'ARX.TO')

    def test_a_failure_with_no_last_good_is_not_retried_within_the_minute(self):
        with self.assertRaises(self.sq.QuoteUnavailable):
            self._get(self._Response(503, {}))
        with patch.object(self.sq.requests, 'get') as get:
            with self.assertRaises(self.sq.QuoteUnavailable):
                self.sq.get_stock_quote('ARX.TO')

        get.assert_not_called()
        self.assertIsNone(self.cache.get(self.sq._keys('ARX.TO')['lock']))

    def test_a_cached_copy_with_infinity_heals_on_read(self):
        keys = self.sq._keys('ARX.TO')
        self.sq._store(keys['fresh'], {'quote': {'price': float('inf')}}, 900)

        self.assertIsNone(self.sq.get_stock_quote('ARX.TO')['quote']['price'])


class StockQuoteTtlTests(SimpleTestCase):

    def _ttl(self, iso):
        from datetime import datetime
        from analyzer.analyzer_utils import stock_quote
        return stock_quote._quote_ttl(datetime.fromisoformat(iso))

    def test_fifteen_minutes_while_trading(self):
        self.assertEqual(self._ttl('2026-10-13T11:00:00-04:00'), 900)

    def test_fifteen_minutes_just_after_the_close(self):
        self.assertEqual(self._ttl('2026-10-13T16:10:00-04:00'), 900)

    def test_held_until_the_next_open_overnight(self):
        # 17:00 Tuesday -> 09:30 Wednesday.
        self.assertEqual(self._ttl('2026-10-13T17:00:00-04:00'), 16 * 3600 + 30 * 60)

    def test_held_over_the_weekend(self):
        # 12:00 Saturday -> 09:30 Monday.
        self.assertEqual(self._ttl('2026-10-17T12:00:00-04:00'), 45 * 3600 + 30 * 60)

    def test_held_over_an_nyse_holiday(self):
        # Thanksgiving Thursday 2026-11-26 -> the half-day open on Friday.
        self.assertEqual(self._ttl('2026-11-26T12:00:00-05:00'), 21 * 3600 + 30 * 60)

    def test_held_across_the_dst_change(self):
        # Friday 17:00 EDT -> Monday 09:30 EST; clocks fall back on 2026-11-01.
        self.assertEqual(self._ttl('2026-10-30T17:00:00-04:00'), 65 * 3600 + 30 * 60)

    def test_a_calendar_failure_falls_back_to_the_short_ttl(self):
        from analyzer.analyzer_utils import stock_quote
        with patch.object(stock_quote.NYSE, 'schedule', side_effect=RuntimeError('boom')):
            self.assertEqual(self._ttl('2026-10-17T12:00:00-04:00'), stock_quote.OPEN_TTL)


@override_settings(CACHES=LOCMEM_CACHE)
class StockQuoteEndpointTests(SimpleTestCase):

    def _get(self, **getter):
        from django.test import Client
        from analyzer.analyzer_utils import stock_quote
        with patch.object(stock_quote, 'get_stock_quote', **getter):
            return Client().get('/api/stock-quote/ARX.TO/')

    def test_success_is_200(self):
        self.assertEqual(self._get(return_value={'quote': {}}).status_code, 200)

    def test_unknown_symbol_is_404(self):
        self.assertEqual(self._get(side_effect=KeyError('x')).status_code, 404)

    def test_provider_failure_is_502(self):
        from analyzer.analyzer_utils.stock_quote import QuoteUnavailable
        self.assertEqual(self._get(side_effect=QuoteUnavailable('x')).status_code, 502)

    def test_an_unexpected_error_is_500(self):
        self.assertEqual(self._get(side_effect=RuntimeError('x')).status_code, 500)


@override_settings(CACHES=LOCMEM_CACHE)
class UniverseProfilesColumnsTests(SimpleTestCase):
    """Every universe carries the screener fields, and only the listed columns."""

    PROFILES = {
        'SPY': {'symbol': 'SPY', 'name': 'SPDR S&P 500', 'country': 'US', 'is_etf': True,
                'market_cap': 5e11, 'currency': 'USD', 'volume_avg': 7e7,
                'last_dividend': 6.8, 'ipo_date': '1993-01-29', 'ceo': 'n/a'},
        '7203.T': {'symbol': '7203.T', 'name': 'Toyota', 'country': 'JP', 'is_etf': False,
                   'market_cap': 4e13, 'currency': 'JPY', 'volume_avg': 2e7,
                   'last_dividend': 90.0, 'ipo_date': '1949-05-16', 'no_of_employees': 380000,
                   'ceo': 'n/a'},
    }

    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def _run(self, universe, constituents):
        from analyzer.analyzer_utils import CorePerformanceTools as tools
        from django.core.cache import cache
        cache.set('company:profiles:v1', b'cached')
        with patch.object(tools.data_getter, 'get_index_constituents', return_value=constituents), \
             patch.object(tools.data_getter, 'file_decompressor', return_value=self.PROFILES):
            return tools.get_universe_profiles(universe)

    def test_records_carry_the_screener_fields(self):
        from analyzer.analyzer_utils.CorePerformanceTools import UNIVERSE_PROFILE_SUBSET_COLS
        record = self._run('msci_eafe', [{'asset': '7203.T'}])['data'][0]

        self.assertEqual(set(record), set(UNIVERSE_PROFILE_SUBSET_COLS))
        self.assertEqual(record['currency'], 'JPY')
        self.assertEqual(record['no_of_employees'], 380000)
        self.assertNotIn('ceo', record)

    def test_etf_records_carry_them_too(self):
        record = self._run('etfs', [{'symbol': 'SPY'}])['data'][0]

        self.assertEqual(record['ipo_date'], '1993-01-29')
        self.assertIsNone(record['no_of_employees'])

    def test_the_payload_is_cached_under_the_new_key(self):
        from django.core.cache import cache
        self._run('etfs', [{'symbol': 'SPY'}])

        self.assertIsNotNone(cache.get('home:universe_profiles:etfs:v3'))


@override_settings(CACHES=LOCMEM_CACHE)
class FundFinderTests(SimpleTestCase):
    RY, TD, SHOP, TSMC = 'CA7800871021', 'CA8911605092', 'CA82509L1076', 'TW0002330008'

    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.funds = []
        self.exposure = []
        self.isin = pd.DataFrame([
            ('RY.TO', self.RY, 'Royal Bank', 'TSX', False),
            ('RY', self.RY, 'Royal Bank', 'NYSE', False),
            ('TD.TO', self.TD, 'TD Bank', 'TSX', False),
            ('SHOP.TO', self.SHOP, 'Shopify', 'TSX', False),
            ('TSM', self.TSMC, 'TSMC', 'NYSE', True),
            ('2330.TW', self.TSMC, 'TSMC', 'TAI', False),
        ], columns=['symbol', 'company_id', 'name', 'exchange', 'is_adr'])
        self.reads = []
        self.top10 = None  # funds.parquet attrs: top-10-only funds left out

    def fund(self, symbol, region='ca', aum=1000.0, issuer=None, series=(), fetched='2026-11-20',
             leveraged=None, coverage=90.0):
        record = {
            'symbol': symbol, 'name': symbol + ' fund', 'exchange': 'TSX' if region == 'ca' else 'NYSE',
            'region': region, 'currency': 'CAD' if region == 'ca' else 'USD', 'aum': aum, 'mer': 0.5,
            'issuer': issuer, 'asset_class': 'Equity', 'fetched': fetched, 'series': list(series),
            'rows': 10, 'coverage_pct': coverage,
        }
        if leveraged is not None:  # None: an old funds.parquet without the column
            record['leveraged'] = leveraged
        self.funds.append(record)

    def hold(self, fund, company, weight, via=''):
        self.exposure.append({'company_id': company, 'fund': fund, 'weight': weight, 'via': via})

    def reader(self, key):
        from analyzer.analyzer_utils import fund_finder
        self.reads.append(key)
        if key == 'fund_data/funds.parquet':
            frame = pd.DataFrame(self.funds)
            if self.top10 is not None:
                frame.attrs['dropped_top10_only'] = self.top10
            return frame
        if key == 'fund_data/isin_map.parquet':
            return self.isin
        b = int(key.split('/')[-1].split('.')[0])
        frame = pd.DataFrame(self.exposure, columns=['company_id', 'fund', 'weight', 'via'])
        frame['bucket'] = [fund_finder.bucket_of(c) for c in frame['company_id']]
        return frame[frame['bucket'] == b].reset_index(drop=True)

    def get(self, query, path='/api/fund-finder/'):
        from django.test import Client
        from analyzer.analyzer_utils import fund_finder
        with patch.object(fund_finder, '_read_parquet', side_effect=self.reader):
            return Client().get(path + query)

    def symbols(self, response):
        return [f['symbol'] for f in response.json()['funds']]

    def test_bucket_of_is_pinned(self):
        from analyzer.analyzer_utils.fund_finder import bucket_of
        self.assertEqual(bucket_of('CA7800871021'), 40)

    def test_top10_count_in_response(self):
        self.top10 = 36
        self.fund('A')
        self.hold('A', self.RY, 5.0)
        r = self.get('?include=RY.TO&listed=ca')
        self.assertEqual(r.json()['dropped_top10_only'], 36)
        # also when nothing matches, and on the stock-page shortcut
        self.assertEqual(self.get('?include=NOPE&listed=ca').json()['dropped_top10_only'], 36)
        self.assertEqual(self.get('?listed=ca', path='/api/funds-holding/RY.TO/').json()['dropped_top10_only'], 36)

    def test_top10_count_missing_is_zero(self):
        self.top10 = None
        self.fund('A')
        self.hold('A', self.RY, 5.0)
        self.assertEqual(self.get('?include=RY.TO&listed=ca').json()['dropped_top10_only'], 0)

    def test_ranking_is_pure_combined_weight(self):
        self.fund('A'), self.fund('B')
        self.hold('A', self.RY, 8.0)
        for c in (self.RY, self.TD, self.SHOP):
            self.hold('B', c, 2.0)
        r = self.get('?include=RY.TO,TD.TO,SHOP.TO&listed=ca')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.symbols(r), ['A', 'B'])
        self.assertEqual([f['combined'] for f in r.json()['funds']], [8.0, 6.0])
        a = r.json()['funds'][0]
        self.assertEqual(a['weights']['TD.TO'], {'weight': 0.0, 'via': []})
        self.assertEqual(r.json()['fetched'], '2026-11-20')

    def test_pick_us_listing_finds_tsx_holders(self):
        self.fund('A'), self.fund('TW1')
        self.hold('A', self.RY, 5.0)
        self.hold('TW1', self.TSMC, 9.0)
        self.assertEqual(self.symbols(self.get('?include=RY&listed=both')), ['A'])
        self.assertEqual(self.symbols(self.get('?include=TSM&listed=both')), ['TW1'])

    def test_exclude_via_underlying(self):
        self.fund('A'), self.fund('B')
        self.hold('A', self.RY, 5.0)
        self.hold('B', self.RY, 4.0)
        self.hold('B', self.SHOP, 1.0, via='XIC.TO')
        self.assertEqual(self.symbols(self.get('?include=RY.TO&exclude=SHOP.TO&listed=ca')), ['A'])

    def test_via_is_reported_and_summed(self):
        self.fund('A')
        self.hold('A', self.RY, 3.0)
        self.hold('A', self.RY, 2.0, via='XIC.TO')
        f = self.get('?include=RY.TO&listed=ca').json()['funds'][0]
        self.assertEqual(f['combined'], 5.0)
        self.assertEqual(f['weights']['RY.TO'], {'weight': 5.0, 'via': ['XIC.TO']})

    def test_listed_filter(self):
        self.fund('CAF', 'ca'), self.fund('USF', 'us')
        self.hold('CAF', self.RY, 5.0), self.hold('USF', self.RY, 4.0)
        self.assertEqual(self.symbols(self.get('?include=RY&listed=ca')), ['CAF'])
        self.assertEqual(self.symbols(self.get('?include=RY&listed=us')), ['USF'])
        self.assertEqual(sorted(self.symbols(self.get('?include=RY&listed=both'))), ['CAF', 'USF'])

    def test_collapse_same_market_only(self):
        self.fund('ZWC.TO', aum=100, issuer='BMO'), self.fund('ZWC2.TO', aum=500, issuer='BMO')
        self.fund('XUS.TO', 'ca', aum=300, issuer='iShares'), self.fund('IVV', 'us', aum=900, issuer='iShares')
        self.fund('N1', aum=50), self.fund('N2', aum=60)
        for f, w in (('ZWC.TO', 5.0), ('ZWC2.TO', 5.005), ('XUS.TO', 3.0), ('IVV', 3.0), ('N1', 1.0), ('N2', 1.0)):
            self.hold(f, self.RY, w)
        r = self.get('?include=RY.TO&listed=both')
        self.assertEqual(sorted(self.symbols(r)), ['IVV', 'N1', 'N2', 'XUS.TO', 'ZWC2.TO'])
        zwc = [f for f in r.json()['funds'] if f['symbol'] == 'ZWC2.TO'][0]
        self.assertEqual(zwc['also'], ['ZWC.TO'])

    def test_collapse_needs_weights_within_tolerance(self):
        self.fund('P', issuer='X'), self.fund('Q', issuer='X')
        self.hold('P', self.RY, 5.0), self.hold('Q', self.RY, 5.5)
        self.assertEqual(sorted(self.symbols(self.get('?include=RY.TO&listed=ca'))), ['P', 'Q'])

    def test_ties_by_aum(self):
        self.fund('LOW', aum=10), self.fund('HIGH', aum=99)
        self.hold('LOW', self.RY, 4.0), self.hold('HIGH', self.RY, 4.0)
        self.assertEqual(self.symbols(self.get('?include=RY.TO&listed=ca')), ['HIGH', 'LOW'])

    def test_limit_100(self):
        for i in range(105):
            self.fund(f'F{i:03d}', aum=i)
            self.hold(f'F{i:03d}', self.RY, 1.0 + i)
        self.assertEqual(len(self.symbols(self.get('?include=RY.TO&listed=ca'))), 100)

    def test_unknown_and_messy_symbols(self):
        self.fund('A')
        self.hold('A', self.RY, 5.0)
        r = self.get('?include=%20ry.to%20,ZZZZ&listed=ca')
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body['include'], ['RY.TO'])
        self.assertEqual(body['unknown'], ['ZZZZ'])

    def test_bad_queries(self):
        cases = [
            ('?include=RY.TO', 'listed is required (ca, us or both)'),
            ('?include=RY.TO&listed=eu', 'listed is required (ca, us or both)'),
            ('?include=' + ','.join(f'A{i}' for i in range(11)) + '&listed=ca', 'at most 10 stocks to include'),
            ('?include=RY.TO&exclude=' + ','.join(f'A{i}' for i in range(11)) + '&listed=ca',
             'at most 10 stocks to exclude'),
            ('?include=RY.TO&exclude=RY.TO&listed=ca', 'RY.TO is in both include and exclude'),
            ('?include=RY.TO&exclude=RY&listed=ca', 'RY is in both include and exclude'),
            ('?listed=ca', 'at least one stock to include'),
        ]
        for query, message in cases:
            r = self.get(query)
            self.assertEqual(r.status_code, 400, query)
            self.assertEqual(r.json(), {'detail': message}, query)

    def test_s3_error_is_502(self):
        from django.test import Client
        from analyzer.analyzer_utils import fund_finder
        with patch.object(fund_finder, '_read_parquet', side_effect=fund_finder.FundsUnavailable('fund_data/exposure/40.parquet')):
            r = Client().get('/api/fund-finder/?include=RY.TO&listed=ca')
        self.assertEqual(r.status_code, 502)
        self.assertEqual(r.json(), {'detail': 'Fund data is unavailable right now.'})

    def test_symbols_lists_every_searchable_symbol_with_its_name(self):
        self.isin = pd.concat([self.isin, pd.DataFrame([
            ('RY.TO', self.RY, 'Royal Bank', 'TSX', False),  # duplicate row
            (None, 'X', 'No symbol', 'TSX', False),
            ('NONAME', 'Y', None, None, False),
        ], columns=self.isin.columns)], ignore_index=True)
        r = self.get('', path='/api/fund-finder/symbols/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {'symbols': [
            {'symbol': 'RY.TO', 'name': 'Royal Bank', 'exchange': 'TSX'},
            {'symbol': 'RY', 'name': 'Royal Bank', 'exchange': 'NYSE'},
            {'symbol': 'TD.TO', 'name': 'TD Bank', 'exchange': 'TSX'},
            {'symbol': 'SHOP.TO', 'name': 'Shopify', 'exchange': 'TSX'},
            {'symbol': 'TSM', 'name': 'TSMC', 'exchange': 'NYSE'},
            {'symbol': '2330.TW', 'name': 'TSMC', 'exchange': 'TAI'},
            {'symbol': 'NONAME', 'name': '', 'exchange': ''},
        ]})

    def test_symbols_are_cached(self):
        self.get('', path='/api/fund-finder/symbols/')
        self.get('', path='/api/fund-finder/symbols/')
        self.assertEqual(self.reads.count('fund_data/isin_map.parquet'), 1)

    def test_symbols_s3_error_is_502(self):
        from django.test import Client
        from analyzer.analyzer_utils import fund_finder
        with patch.object(fund_finder, '_read_parquet',
                          side_effect=fund_finder.FundsUnavailable('fund_data/isin_map.parquet')):
            r = Client().get('/api/fund-finder/symbols/')
        self.assertEqual(r.status_code, 502)
        self.assertEqual(r.json(), {'detail': 'Fund data is unavailable right now.'})

    def test_read_parquet_wraps_s3_errors(self):
        from analyzer.analyzer_utils import fund_finder
        with patch.object(fund_finder.data_getter.fs, 'open', side_effect=OSError('boom')):
            with self.assertRaises(fund_finder.FundsUnavailable):
                fund_finder._read_parquet('fund_data/funds.parquet')

    def test_cache_hit_does_not_touch_s3(self):
        self.fund('A')
        self.hold('A', self.RY, 5.0)
        self.get('?include=RY.TO&listed=ca')
        first = len(self.reads)
        self.assertGreater(first, 0)
        r = self.get('?include=RY.TO&listed=ca')
        self.assertEqual(len(self.reads), first)
        self.assertEqual(self.symbols(r), ['A'])

    def test_second_query_reuses_meta_cache(self):
        self.fund('A')
        self.hold('A', self.RY, 5.0)
        self.get('?include=RY.TO&listed=ca')
        self.reads.clear()
        self.get('?include=RY.TO&listed=both')
        self.assertNotIn('fund_data/funds.parquet', self.reads)

    def _plain_and_levered(self, issuer=None):
        self.fund('A', aum=500, issuer=issuer, leveraged=False)
        self.fund('L', aum=100, issuer=issuer, leveraged=True, coverage=124.4)
        self.hold('A', self.RY, 5.0)
        self.hold('L', self.RY, 6.2)

    def test_leveraged_hidden_by_default(self):
        self._plain_and_levered()
        r = self.get('?include=RY.TO&listed=ca')
        self.assertEqual(self.symbols(r), ['A'])
        self.assertIs(r.json()['leveraged'], False)

    def test_leveraged_shown_when_asked(self):
        self._plain_and_levered()
        r = self.get('?include=RY.TO&listed=ca&leveraged=1').json()
        self.assertEqual([f['symbol'] for f in r['funds']], ['L', 'A'])
        lev, plain = r['funds']
        self.assertIs(lev['leveraged'], True)
        self.assertEqual(lev['coverage_pct'], 124.4)
        self.assertIs(plain['leveraged'], False)
        self.assertIs(r['leveraged'], True)

    def test_leveraged_only_exact_one(self):
        self._plain_and_levered()
        for value in ('true', '0', ''):
            with self.subTest(value=value):
                self.assertEqual(self.symbols(self.get(f'?include=RY.TO&listed=ca&leveraged={value}')), ['A'])

    def test_leveraged_query_cache_separate(self):
        self._plain_and_levered()
        self.assertEqual(self.symbols(self.get('?include=RY.TO&listed=ca')), ['A'])
        self.assertEqual(self.symbols(self.get('?include=RY.TO&listed=ca&leveraged=1')), ['L', 'A'])
        self.assertEqual(self.symbols(self.get('?include=RY.TO&listed=ca')), ['A'])

    def test_old_parquet_without_column(self):
        self.fund('A')  # no 'leveraged' key at all
        self.hold('A', self.RY, 5.0)
        for q in ('?include=RY.TO&listed=ca', '?include=RY.TO&listed=ca&leveraged=1'):
            with self.subTest(q=q):
                r = self.get(q)
                self.assertEqual(r.status_code, 200)
                self.assertEqual([(f['symbol'], f['leveraged']) for f in r.json()['funds']], [('A', False)])

    def test_funds_holding_never_leveraged(self):
        self._plain_and_levered()
        r = self.get('RY.TO/?listed=ca&leveraged=1', path='/api/funds-holding/')
        self.assertEqual(self.symbols(r), ['A'])

    def test_leveraged_not_collapsed_into_sibling(self):
        self._plain_and_levered(issuer='Hamilton')
        self.assertEqual(self.symbols(self.get('?include=RY.TO&listed=ca&leveraged=1')), ['L', 'A'])

    def test_leveraged_not_collapsed_at_tiny_weights(self):
        # 1.25x of a tail holding is within COLLAPSE_TOLERANCE of the plain fund's weight.
        self.fund('A', aum=500, issuer='Hamilton', leveraged=False)
        self.fund('L', aum=100, issuer='Hamilton', leveraged=True, coverage=125.0)
        self.hold('A', self.RY, 0.02)
        self.hold('L', self.RY, 0.025)
        r = self.get('?include=RY.TO&listed=ca&leveraged=1').json()['funds']
        self.assertEqual([(f['symbol'], f['also']) for f in r], [('L', []), ('A', [])])

    def test_exclude_applies_to_leveraged(self):
        self._plain_and_levered()
        self.hold('L', self.TD, 3.0)
        r = self.get('?include=RY.TO&exclude=TD.TO&listed=ca&leveraged=1')
        self.assertEqual(self.symbols(r), ['A'])

    def test_funds_holding_shortcut(self):
        for i in range(12):
            self.fund(f'F{i:02d}', aum=i)
            self.hold(f'F{i:02d}', self.RY, 1.0 + i)
        r = self.get('RY.TO/?listed=ca', path='/api/funds-holding/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(self.symbols(r)), 10)
        self.assertEqual(self.get('RY.TO/', path='/api/funds-holding/').status_code, 400)

    def test_collapsed_also_never_lists_the_winner(self):
        self.fund('W', aum=500, issuer='X', series=[]), self.fund('L', aum=100, issuer='X', series=['W'])
        self.hold('W', self.RY, 5.0), self.hold('L', self.RY, 5.0)
        f = self.get('?include=RY.TO&listed=ca').json()['funds']
        self.assertEqual([(x['symbol'], x['also']) for x in f], [('W', ['L'])])

    def test_funds_holding_rejects_comma(self):
        r = self.get('RY.TO,TD.TO/?listed=ca', path='/api/funds-holding/')
        self.assertEqual((r.status_code, r.json()), (400, {'detail': 'one symbol only'}))

    def test_junk_query_is_not_cached(self):
        from django.core.cache import cache
        self.fund('A')
        self.hold('A', self.RY, 5.0)
        self.get('?include=ZZZZ&listed=ca')
        self.assertFalse(any(str(k).startswith('funds:query:') for k in cache._cache))

    def test_no_cached_value_is_a_dataframe_and_buckets_read_per_company(self):
        from django.core.cache import cache
        self.fund('A')
        self.hold('A', self.RY, 5.0), self.hold('A', self.TD, 3.0)
        self.get('?include=RY.TO&listed=ca')
        self.reads.clear()
        self.get('?include=RY.TO,TD.TO&listed=ca')
        reads = [k for k in self.reads if 'exposure' in k]
        self.assertEqual(reads, [f'fund_data/exposure/{self._b(self.TD):02d}.parquet'])
        for key in list(cache._cache):
            self.assertNotIsInstance(cache.get(key.split(':', 2)[2]), pd.DataFrame)

    @staticmethod
    def _b(cid):
        from analyzer.analyzer_utils.fund_finder import bucket_of
        return bucket_of(cid)

