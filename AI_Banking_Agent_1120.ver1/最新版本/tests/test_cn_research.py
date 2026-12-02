import csv
import unittest

from cn_quant.replay import ROOT, market_replay, replay


class CNResearchTests(unittest.TestCase):
    def test_reporting_window_matches_original_quant_allocations(self):
        with (ROOT / 'snapshot/target_weights.csv').open(encoding='utf-8') as source:
            expected = {(r['date'], r['symbol']): float(r['weight']) for r in csv.DictReader(source)}
        result = replay(ROOT / 'snapshot')
        days = result['days']
        self.assertEqual((days[0]['date'], days[-1]['date']), ('2026-08-24', '2026-09-18'))
        self.assertEqual(len(days), 20)
        for day in days:
            self.assertEqual(len(day['stocks']), 6)
            for stock in day['stocks']:
                self.assertAlmostEqual(stock['weight'], expected.get((day['date'], stock['symbol']), 0))
            self.assertAlmostEqual(day['cash'] + sum(s['weight'] for s in day['stocks']), 1)

    def test_integrated_service_reuses_market_authorization(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from security_integration.runtime import IntegratedService
        from live_indices.test_runtime import StubProvider
        from live_products.test_runtime import StubProductProvider

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            indices, products = StubProvider(), StubProductProvider()
            service = IntegratedService(root / 'bank.db',
                                        index_provider=indices, product_provider=products,
                                        index_log=root / 'indices.log', product_log=root / 'products.log')
            indices.service = products.service = service
            sid = service.create_session()
            context = service.call(sid, 'market.context')['data']
            self.assertEqual(context['cn_quant'], market_replay())
            self.assertTrue(context['product_quote_selection'])
