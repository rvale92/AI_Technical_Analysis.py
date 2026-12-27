#!/usr/bin/env python3
"""Offline deterministic JSON for analyst. Inputs never opened for writing."""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.data_loader import DataLoader, OHLCV, parse_timestamp
from backend.indicators import indicator_records
from backend.risk import portfolio_drift, position_size

INTERVALS = {'1m': 60, '5m': 300, '15m': 900, '30m': 1800, '1h': 3600, '1d': 86400, '1wk': 604800}


def snapshot(rows, ticker, timeframe, *, adjustment='unknown', as_of=None, fixture=False):
    if not ticker.strip() or timeframe not in INTERVALS:
        raise ValueError('Require ticker and supported bar timeframe')
    rows = DataLoader.validate_rows(rows)
    now = parse_timestamp(as_of) if as_of else datetime.now(timezone.utc)
    stamp = parse_timestamp(rows[-1]['Timestamp'])
    age = (now-stamp).total_seconds()
    if age < 0:
        raise ValueError('Last bar timestamp is after the as-of time')
    enriched = indicator_records(rows)
    latest = enriched[-1]
    keys = ('SMA20','SMA50','EMA20','RSI','MACD','Signal_Line','MACD_Histogram','BB_Upper','BB_Lower','ATR14')
    atr = latest['ATR14']
    return {'schema_version': 1, 'ticker': ticker.upper(), 'timeframe': timeframe,
            'timestamp': stamp.isoformat(), 'generated_at': now.isoformat(),
            'source': 'synthetic_test_fixture' if fixture else 'user_csv',
            'adjustment': adjustment,
            'freshness': {'flag': 'stale' if age > 2*INTERVALS[timeframe] else 'historical_unverified',
                          'age_seconds': age, 'delay': 'unknown_not_realtime',
                          'note': 'Age heuristic only; no exchange calendar, bar-completion, symbol or interval verification.'},
            'latest_ohlcv': {k: latest[k] for k in OHLCV},
            'indicators': {k: latest[k] for k in keys},
            'indicator_conventions': 'RSI14 and ATR14 use simple rolling means; EMA adjust=False; Bollinger sample std; warm-up null.',
            'volume': {'ratio_to_prior_20_bars': latest['Volume_Ratio20'], 'z_score_prior_20_bars': latest['Volume_Z20'],
                       'notes': 'No intraday seasonality correction. Zero-variance or incomplete baseline yields null.'},
            'scenario': {'kind': 'descriptive_not_forecast', 'confidence': 'not_calibrated',
                         'reference_lower_1atr': latest['Close']-atr if atr else None,
                         'reference_upper_1atr': latest['Close']+atr if atr else None,
                         'invalidation': 'Reference bands are not targets or stops. Reassess on stale/incomplete bars, corporate actions, or changed volatility.'},
            'warnings': ['Offline inputs do not establish current quotes or executable setups.',
                         'Adjustment status is user-declared, not independently verified. Unknown/raw inputs may distort returns.',
                         'Educational decision support only; no orders. Tax lots and wash-sale compliance are not evaluated.']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--csv', required=True)
    parser.add_argument('--ticker', required=True)
    parser.add_argument('--timeframe', required=True, choices=INTERVALS)
    parser.add_argument('--adjustment', choices=['unknown','raw','split_adjusted','total_return_adjusted'], default='unknown')
    parser.add_argument('--as-of', help='Explicit UTC-offset timestamp for reproducibility')
    parser.add_argument('--fixture', action='store_true', help='Label synthetic test inputs explicitly')
    parser.add_argument('--portfolio-csv')
    parser.add_argument('--sizing-json', help='Read-only JSON containing all position_size keyword arguments')
    parser.add_argument('--output', help='Optional NEW .json file strictly inside analyst workspace/drafts')
    args = parser.parse_args()
    try:
        report = snapshot(DataLoader.read_csv(args.csv), args.ticker, args.timeframe,
                          adjustment=args.adjustment, as_of=args.as_of, fixture=args.fixture)
        if args.portfolio_csv:
            report['portfolio_drift'] = portfolio_drift(args.portfolio_csv)
        if args.sizing_json:
            with open(args.sizing_json, encoding='utf-8') as handle:
                report['position_sizing'] = position_size(**json.load(handle))
        text = json.dumps(report, allow_nan=False, separators=(',', ':'))+'\n'
        if args.output:
            root = Path.home()/'.hermes/profiles/analyst/workspace/drafts'
            output = Path(args.output).expanduser().resolve()
            inputs = [Path(p).expanduser().resolve() for p in [args.csv, args.portfolio_csv, args.sizing_json] if p]
            if root.is_symlink() or not output.is_relative_to(root.resolve()) or output.suffix != '.json' or output in inputs:
                raise ValueError('Output must be a new JSON under the analyst drafts directory, never an input')
            fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, 'w', encoding='utf-8') as handle:
                handle.write(text)
        else:
            sys.stdout.write(text)
        return 0
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(json.dumps({'error': str(exc)}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
