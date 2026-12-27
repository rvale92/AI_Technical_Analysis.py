"""Synthetic fixtures only. All network sockets forbidden during these tests."""
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from backend.data_loader import DataLoader
from backend.indicators import indicator_records
from backend.ml_predictor import FEATURES, SCENARIOS, MLPredictor, _Centroids, stationary_features, label_rows
from backend.risk import portfolio_drift, position_size
from scripts.analyst_snapshot import snapshot

ROOT = Path(__file__).resolve().parents[1]


def fixture(count=220):
    """Invented TEST data, never a real ticker or a network fallback."""
    rows = []
    for i in range(count):
        close = 100+i*.02+4*math.sin(i/5)
        rows.append({'Timestamp': (datetime(2024,1,1,tzinfo=timezone.utc)+timedelta(days=i)).isoformat(),
                     'Open': close-.2, 'High': close+1, 'Low': close-1, 'Close': close,
                     'Volume': 1000+(i%17)*30})
    return rows


class OfflineTests(unittest.TestCase):
    def setUp(self):
        self.network = patch('socket.socket', side_effect=AssertionError('Network forbidden'))
        self.network.start()
        self.addCleanup(self.network.stop)

    def test_csv_read_and_input_unchanged(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory)/'fixture.csv'
            with p.open('w', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=list(fixture(1)[0]))
                writer.writeheader()
                writer.writerows(fixture())
            before = hashlib.sha256(p.read_bytes()).digest()
            self.assertEqual(len(DataLoader.read_csv(p)), 220)
            self.assertEqual(before, hashlib.sha256(p.read_bytes()).digest())

    def test_csv_rejections(self):
        for mode in ['duplicate','unsorted','nan','negative','bad_ohlc','naive']:
            rows = fixture(3)
            if mode == 'duplicate': rows[1]['Timestamp'] = rows[0]['Timestamp']
            if mode == 'unsorted': rows.reverse()
            if mode == 'nan': rows[0]['Close'] = float('nan')
            if mode == 'negative': rows[0]['Volume'] = -1
            if mode == 'bad_ohlc': rows[0]['High'] = .1
            if mode == 'naive': rows[0]['Timestamp'] = '2024-01-01'
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                DataLoader.validate_rows(rows)

    def test_no_implicit_network(self):
        with self.assertRaisesRegex(RuntimeError, 'Network disabled'):
            DataLoader.get_market_data('TEST_ONLY')

    def test_prefix_invariance(self):
        rows = fixture()
        self.assertEqual(indicator_records(rows[:100]), indicator_records(rows)[:100])
        self.assertEqual(stationary_features(rows[:100]), stationary_features(rows)[:100])

    def test_warmup_and_rsi(self):
        rows = fixture(60)
        for i, row in enumerate(rows):
            row.update(Open=100+i, High=101+i, Low=99+i, Close=100+i, Volume=1000)
        out = indicator_records(rows)
        self.assertIsNone(out[18]['SMA20'])
        self.assertEqual(out[19]['SMA20'], 109.5)
        self.assertIsNone(out[13]['RSI'])
        self.assertEqual(out[14]['RSI'], 100)
        self.assertIsNone(out[32]['Signal_Line'])
        self.assertIsNotNone(out[33]['Signal_Line'])
        self.assertIsNone(out[-1]['Volume_Z20'])
        for row in rows: row.update(Open=100,High=101,Low=99,Close=100)
        self.assertEqual(indicator_records(rows)[-1]['RSI'], 50)

    def test_snapshot_json_and_freshness(self):
        out = snapshot(fixture(), 'TEST_ONLY', '1d', as_of='2025-01-01T00:00:00+00:00', fixture=True)
        self.assertEqual(out['freshness']['flag'], 'stale')
        self.assertEqual(out['source'], 'synthetic_test_fixture')
        self.assertEqual(json.loads(json.dumps(out,allow_nan=False)),out)
        with self.assertRaises(ValueError):
            snapshot(fixture(),'TEST_ONLY','1d',as_of='2020-01-01T00:00:00Z')

    def test_walk_forward_boundaries_and_label_tail(self):
        rows = fixture()
        labels = label_rows(rows,stationary_features(rows),5,.0017)
        self.assertEqual(labels[-6:], [None]*6)
        out = MLPredictor().predict(rows,5)
        self.assertTrue(out['validation']['folds'])
        for fold in out['validation']['folds']:
            self.assertLess(fold['train_last_label_end_index'],fold['test_first_index'])
        self.assertEqual(out['timestamp'],rows[-1]['Timestamp'])
        self.assertEqual(out,MLPredictor().predict(rows,5))
        json.dumps(out,allow_nan=False)
        self.assertAlmostEqual(out['friction']['round_trip_fraction'],.0017)

    def test_explanation_matches_final_fit_and_feature_distances(self):
        rows = fixture()
        result = MLPredictor().predict(rows)
        details = result['explainability']
        self.assertEqual(details['closest'], result['scenario'])
        self.assertEqual(details['metric'], 'squared_euclidean_on_standardized_features')
        distances = details['centroid_distances']
        self.assertGreaterEqual(len(distances), 2)
        self.assertEqual(min(distances, key=distances.get), details['closest'])
        self.assertAlmostEqual(distances[details['runner_up']] - distances[details['closest']],
                               details['distance_margin'])
        features = stationary_features(rows)
        labels = label_rows(rows, features, 5, .0017)
        winner = next(k for k, v in SCENARIOS.items() if v == result['scenario'])
        class_rows = [row for row, label in zip(features, labels) if label == winner]
        self.assertEqual([item['feature'] for item in details['feature_comparison']], list(FEATURES))
        for i, item in enumerate(details['feature_comparison']):
            self.assertEqual(item['current'], features[-1][i])
            self.assertAlmostEqual(item['winning_centroid'], sum(row[i] for row in class_rows) / len(class_rows))
            self.assertAlmostEqual(item['standardized_delta']**2, item['squared_distance_contribution'])
        self.assertAlmostEqual(sum(x['squared_distance_contribution'] for x in details['feature_comparison']),
                               distances[details['closest']])
        self.assertAlmostEqual(sum(x['advantage_vs_runner_up'] for x in details['feature_comparison']),
                               details['distance_margin'])

    def test_centroid_explanation_on_tie_or_single_class(self):
        left, right, midpoint = [0.0]*5, [2.0]*5, [1.0]*5
        model = _Centroids().fit([left, right], [-1, 1])
        tied = model.explain(midpoint)
        self.assertEqual(tied['closest'], SCENARIOS[model.predict(midpoint)])
        self.assertEqual(tied['runner_up'], 'upside')
        self.assertEqual(tied['distance_margin'], 0)
        self.assertEqual(tied['unobserved_classes'], ['within_volatility_band'])
        single = _Centroids().fit([left, right], [0, 0]).explain(midpoint)
        self.assertIsNone(single['runner_up'])
        self.assertIsNone(single['distance_margin'])
        self.assertTrue(all(x['advantage_vs_runner_up'] is None for x in single['feature_comparison']))

    def test_insufficient_model_data(self):
        out=MLPredictor().predict(fixture(30))
        self.assertIsNone(out['scenario'])
        self.assertIsNone(out['explainability'])
        self.assertIsNone(out['validation']['accuracy'])
        with self.assertRaises(ValueError): MLPredictor().predict(fixture(),0)
        with self.assertRaises(ValueError): MLPredictor().predict(fixture(),fees_bps=-1)

    def test_sizing_conservation(self):
        args=dict(sleeve='daytrade',sleeve_equity=10000,risk_fraction=.01,entry=100,stop=95,
                  available_cash=5000,existing_risk=10,spread_bps=5,slippage_bps=5,fee_per_share=.01)
        out=position_size(**args)
        self.assertEqual(out['hypothetical_shares'],17)
        self.assertLessEqual(out['modeled_loss'],90)
        self.assertEqual(position_size(**{**args,'existing_risk':200})['hypothetical_shares'],0)
        for key,value in [('entry',0),('stop',100),('available_cash',20000),('lot_size',1.5),('risk_fraction',float('nan'))]:
            with self.subTest(key=key), self.assertRaises(ValueError): position_size(**{**args,key:value})

    def test_portfolio_separation(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/'portfolio.csv'
            p.write_text('sleeve,ticker,market_value,target_weight,as_of\ndaytrade,TEST,60,0.5,2024-01-01\ndaytrade,CASH,40,0.5,2024-01-01\ncore,TEST,1000,1,2024-01-01\n')
            out=portfolio_drift(p)
            self.assertEqual(out['daytrade']['equity'],100)
            self.assertEqual(out['core']['equity'],1000)
            self.assertAlmostEqual(out['daytrade']['positions'][0]['drift_percentage_points'],10)
            p.write_text('sleeve,ticker,market_value,target_weight,as_of\ncore,TEST,1000,0.5,2024-01-01\n')
            with self.assertRaises(ValueError): portfolio_drift(p)

    def test_cli_output_guard(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/'bars.csv'
            with p.open('w',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(fixture(1)[0]));w.writeheader();w.writerows(fixture())
            args=[str(ROOT/'scripts/analyst_snapshot.py'),'--csv',str(p),'--ticker','TEST_ONLY','--timeframe','1d','--fixture']
            import scripts.analyst_snapshot as cli
            with patch.object(sys,'argv',args), patch('sys.stdout',new_callable=io.StringIO) as output:
                self.assertEqual(cli.main(),0)
                self.assertEqual(json.loads(output.getvalue())['source'],'synthetic_test_fixture')
            with patch.object(sys,'argv',args+['--output',str(p)]), patch('sys.stderr',new_callable=io.StringIO):
                self.assertEqual(cli.main(),2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
