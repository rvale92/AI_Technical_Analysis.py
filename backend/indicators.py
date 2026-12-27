"""Causal indicators. Warm-up is null; no backfill or future observations."""
import math
from statistics import mean, stdev


def indicator_records(rows):
    close = [float(r['Close']) for r in rows]
    volumes = [float(r['Volume']) for r in rows]
    result = []
    ema = {}
    macds = []
    tr = []
    gains, losses = [], []
    signal = None
    for i, r in enumerate(rows):
        c = close[i]
        out = dict(r)
        for n in (20, 50):
            out[f'SMA{n}'] = mean(close[i-n+1:i+1]) if i+1 >= n else None
        for n in (12, 20, 26):
            ema[n] = c if i == 0 else (2/(n+1))*c + (1-2/(n+1))*ema[n]
        out['EMA20'] = ema[20] if i >= 19 else None
        out['MACD'] = ema[12]-ema[26] if i >= 25 else None
        if out['MACD'] is not None:
            macds.append(out['MACD'])
            signal = macds[-1] if signal is None else .2*macds[-1]+.8*signal
        out['Signal_Line'] = signal if len(macds) >= 9 else None
        out['MACD_Histogram'] = out['MACD']-out['Signal_Line'] if out['Signal_Line'] is not None else None
        if i:
            change = c-close[i-1]
            gains.append(max(change, 0))
            losses.append(max(-change, 0))
        out['RSI'] = None
        if len(gains) >= 14:
            g, loss = mean(gains[-14:]), mean(losses[-14:])
            out['RSI'] = 50.0 if g == loss == 0 else 100.0 if loss == 0 else 100-100/(1+g/loss)
        spread = float(r['High'])-float(r['Low'])
        tr.append(max(spread, abs(float(r['High'])-close[i-1]), abs(float(r['Low'])-close[i-1])) if i else spread)
        out['ATR14'] = mean(tr[-14:]) if len(tr) >= 14 else None
        out['BB_Upper'] = out['BB_Lower'] = None
        if i >= 19:
            sd = stdev(close[i-19:i+1])
            out['BB_Upper'], out['BB_Lower'] = out['SMA20']+2*sd, out['SMA20']-2*sd
        prior = volumes[max(0, i-20):i]
        out['Volume_Ratio20'] = volumes[i]/mean(prior) if len(prior) == 20 and mean(prior)>0 else None
        out['Volume_Z20'] = (volumes[i]-mean(prior))/stdev(prior) if len(prior) == 20 and stdev(prior)>0 else None
        out['Log_Return'] = math.log(c/close[i-1]) if i else None
        result.append(out)
    return result


def _series(data, name):
    import pandas as pd
    return pd.Series([r[name] for r in indicator_records(data.to_dict('records'))], index=data.index, dtype=float)


def calculate_sma(data, window):
    return data['Close'].rolling(window=window, min_periods=window).mean()


def calculate_ema(data, span):
    return data['Close'].ewm(span=span, adjust=False, min_periods=span).mean()


def calculate_bollinger_bands(data, window=20):
    mid = calculate_sma(data, window)
    sd = data['Close'].rolling(window, min_periods=window).std()
    return mid+2*sd, mid-2*sd


def calculate_rsi(data, window=14):
    delta = data['Close'].diff()
    gain = delta.clip(lower=0).rolling(window, min_periods=window).mean()
    loss = (-delta.clip(upper=0)).rolling(window, min_periods=window).mean()
    result = 100-100/(1+gain/loss)
    return result.mask((gain == 0) & (loss == 0), 50)


def calculate_macd(data):
    m = calculate_ema(data, 12)-calculate_ema(data, 26)
    return m, m.ewm(span=9, adjust=False, min_periods=9).mean()


def calculate_vwap(data):
    """Session-reset typical-price approximation, not trade-level VWAP."""
    typical = (data['High']+data['Low']+data['Close'])/3
    day = data.index.normalize()
    denominator = data['Volume'].groupby(day).cumsum().replace(0, float('nan'))
    return (typical*data['Volume']).groupby(day).cumsum()/denominator
