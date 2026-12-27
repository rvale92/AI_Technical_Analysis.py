"""Validated market and CSV inputs; network is opt-in for callers."""
import csv
import math
from datetime import datetime, timezone
from backend.indicators import indicator_records

OHLCV = ('Open', 'High', 'Low', 'Close', 'Volume')


def parse_timestamp(value):
    timestamp = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    if timestamp.tzinfo is None:
        raise ValueError('Timestamp must include a UTC offset; naive dates are rejected')
    return timestamp.astimezone(timezone.utc)


class DataLoader:
    @staticmethod
    def read_csv(source):
        """Read only. Columns: Timestamp,Open,High,Low,Close,Volume."""
        if hasattr(source, 'read'):
            content = source.read()
            if isinstance(content, bytes):
                content = content.decode('utf-8-sig')
            import io
            return DataLoader.validate_rows(list(csv.DictReader(io.StringIO(content))))
        with open(source, encoding='utf-8-sig', newline='') as handle:
            return DataLoader.validate_rows(list(csv.DictReader(handle)))

    @staticmethod
    def validate_rows(rows):
        if not rows:
            raise ValueError('No OHLCV rows supplied')
        result = []
        previous = None
        for row in rows:
            stamp = parse_timestamp(row['Timestamp'])
            if previous is not None and stamp <= previous:
                raise ValueError('Timestamps must be unique and strictly increasing')
            values = {k: float(row[k]) for k in OHLCV}
            if not all(math.isfinite(v) for v in values.values()):
                raise ValueError('OHLCV must be finite')
            if any(values[k] <= 0 for k in OHLCV[:4]) or values['Volume'] < 0:
                raise ValueError('Prices must be positive; volume must be nonnegative')
            if not (values['Low'] <= min(values['Open'], values['Close']) <= max(values['Open'], values['Close']) <= values['High']):
                raise ValueError('Invalid OHLC range')
            result.append({'Timestamp': stamp.isoformat(), **values})
            previous = stamp
        return result

    @staticmethod
    def to_frame(rows):
        import pandas as pd
        frame = pd.DataFrame(rows)
        frame.index = pd.to_datetime(frame.pop('Timestamp'), utc=True)
        return frame

    @staticmethod
    def get_market_data(symbol, period='1y', interval='1d', max_retries=3, *, allow_network=False):
        if not allow_network:
            raise RuntimeError('Network disabled: supply a local OHLCV CSV')
        import yfinance as yf
        symbol = symbol.upper()
        if symbol in ('BTC', 'ETH'):
            symbol += '-USD'
        data = yf.Ticker(symbol).history(period=period, interval=interval,
                                         auto_adjust=True, actions=True, prepost=False, timeout=8)
        if data.empty:
            raise ValueError('Provider returned no data; no synthetic fallback')
        rows = [{'Timestamp': stamp.isoformat(), **{k: row[k] for k in OHLCV}} for stamp, row in data.iterrows()]
        result = DataLoader.to_frame(DataLoader.validate_rows(rows))
        result.attrs.update(source='yfinance', adjustment='provider_auto_adjusted',
                            delay='unknown_not_verified_realtime', interval=interval)
        return result

    @staticmethod
    def get_technical_indicators(data):
        import pandas as pd
        rows = indicator_records(data.to_dict('records'))
        result = pd.DataFrame(rows, index=data.index)
        result.attrs.update(data.attrs)
        return result
