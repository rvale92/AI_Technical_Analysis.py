"""Shared market dashboard and local CSV research controls."""
import csv
from datetime import datetime, timezone
from html import escape
import logging
import re

import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from backend.data_loader import DataLoader
from scripts.analyst_snapshot import INTERVALS, snapshot

UP, DOWN = '#49dba1', '#ff788a'
LIVE, OFFLINE = 'Live (yfinance)', 'Offline CSV upload'
PRESETS = ('SPY', 'QQQ', 'AAPL', 'NVDA', 'BTC-USD', 'Custom')
LIVE_PERIODS = {'1d': '6mo', '1h': '1mo', '15m': '5d', '5m': '5d', '1wk': '2y'}

DASHBOARD_CSS = """
<style>
.stMainBlockContainer { max-width: 88rem; padding-top: 2.4rem; }
.market-hero { padding: clamp(1rem, 3vw, 2rem); margin-bottom: .55rem;
  border: 1px solid #26394c; border-radius: 1rem;
  background: linear-gradient(120deg, #15263b, #102c32 110%); }
.market-hero h1 { padding: .18rem 0 .4rem; margin: 0; font-size: clamp(1.8rem, 5vw, 3rem); }
.market-hero p, .market-note { margin: 0; color: #a1b0c5; font-size: .88rem; }
.market-kicker, .market-label { color: #a1b0c5; font-size: .72rem;
  font-weight: 650; letter-spacing: .08em; text-transform: uppercase; }
.market-kicker { color: #55d8b7; }
.market-status { display: flex; flex-wrap: wrap; align-items: center; gap: .45rem .8rem;
  border-bottom: 1px solid #26394c; padding: .1rem 0 .65rem; }
.market-chip { border-radius: 999px; border: 1px solid #345263; background: #112835;
  color: #d1f4eb; padding: .2rem .6rem; font-size: .75rem; font-weight: 650; }
.market-kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: .65rem; }
.market-kpi { min-width: 0; border: 1px solid #26394c; border-radius: .7rem;
  background: #111d2c; padding: .75rem .85rem; }
.market-value { color: #f0f5fb; font-size: clamp(1.15rem, 3vw, 1.65rem); font-weight: 650;
  font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.market-up { color: #49dba1; } .market-down { color: #ff788a; }
.market-kpi .market-note { font-size: .76rem; }
@media (max-width: 700px) {
  .stMainBlockContainer { padding-top: 2rem; }
  .market-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .st-key-market_navigation [data-testid="stHorizontalBlock"] { flex-direction: column; }
  .st-key-market_navigation [data-testid="stColumn"] { width: 100%; flex: auto; }
}
</style>
"""


def setup_page(title='Analyst terminal', *, hero=False):
    st.set_page_config(page_title=title, page_icon='📈', layout='wide')
    st.html(DASHBOARD_CSS)
    if hero:
        st.html(f'<header class="market-hero"><div class="market-kicker">Market workspace</div>'
                f'<h1>{escape(title)}</h1><p>Charts, market context and scenarios · read-only research</p></header>')
    else:
        st.title(title)
        st.caption('Read-only research · no orders or model API calls')


def setup_sidebar():
    st.sidebar.title('Market controls')


@st.cache_data(ttl=120, max_entries=32, show_spinner=False)
def _yahoo_bars(symbol, timeframe):
    frame = DataLoader.get_market_data(symbol, period=LIVE_PERIODS[timeframe],
                                       interval=timeframe, allow_network=True)
    return frame, datetime.now(timezone.utc)


def _source_selection():
    # A widget key disappears when switching pages; keep a separate persistent mode.
    st.session_state.setdefault('market_source', LIVE)
    st.session_state.setdefault('_market_source', st.session_state.market_source)
    return st.sidebar.radio('Data source', (LIVE, OFFLINE), key='_market_source',
                            on_change=_remember_source)


def _remember_source():
    st.session_state.market_source = st.session_state._market_source


def _live_input(symbol, timeframe):
    if st.sidebar.button('Refresh Yahoo data', use_container_width=True):
        _yahoo_bars.clear(symbol, timeframe)
    try:
        frame, fetched = _yahoo_bars(symbol, timeframe)
    except Exception as exc:
        logging.getLogger(__name__).warning('Yahoo fetch failed (%s)', type(exc).__name__)
        last = st.session_state.get('last_yahoo_result')
        if last is None or last[:2] != (symbol, timeframe):
            st.caption('Yahoo Finance returned no usable data. Check the symbol, retry, or switch to Offline CSV upload.')
            st.stop()
        st.caption('Yahoo Finance unavailable. Showing the last successful result from this session, not a new quote.')
        return last[2], last[3], 'Last successful Yahoo Finance result'
    st.session_state.last_yahoo_result = (symbol, timeframe, frame, fetched)
    return frame, fetched, 'Yahoo Finance · yfinance'


def load_context():
    setup_sidebar()
    source = _source_selection()
    symbol_col, bar_col = st.columns([2, 1])
    if source == LIVE:
        preset = symbol_col.selectbox('Ticker', PRESETS)
        symbol = preset if preset != 'Custom' else symbol_col.text_input('Yahoo ticker', placeholder='e.g. MSFT').strip().upper()
        timeframe = bar_col.selectbox('Bar interval', tuple(LIVE_PERIODS), format_func=str.upper)
        if not re.fullmatch(r'[A-Z0-9^][A-Z0-9.^=\-]{0,24}', symbol):
            st.caption('Enter a valid Yahoo Finance ticker to load market data.')
            st.stop()
        raw, fetched, source_label = _live_input(symbol, timeframe)
        adjustment = raw.attrs['adjustment']
        rows = [{'Timestamp': stamp.isoformat(), **bar} for stamp, bar in zip(raw.index, raw.to_dict('records'))]
        details = f'Fetched {fetched:%Y-%m-%d %H:%M:%S} UTC · Feed delay unverified · Adjusted OHLC; latest bar may be incomplete'
    else:
        symbol = symbol_col.text_input('CSV symbol (user-declared)', 'AAPL').strip().upper()
        timeframe = bar_col.selectbox('CSV bar interval', ('1d', *[i for i in INTERVALS if i != '1d']))
        upload = st.sidebar.file_uploader('Read-only OHLCV CSV', type=['csv'])
        adjustment = st.sidebar.selectbox('Price adjustment', ['unknown', 'raw', 'split_adjusted', 'total_return_adjusted'])
        st.sidebar.caption('Timestamp with UTC offset, Open, High, Low, Close, Volume. No market requests in this mode.')
        if upload is None:
            st.caption('Upload an OHLCV export from the sidebar to view the dashboard.')
            st.stop()
        try:
            rows = DataLoader.read_csv(upload)
        except (ValueError, KeyError, TypeError, csv.Error) as exc:
            st.error(f'Invalid CSV: {exc}')
            st.stop()
        raw = DataLoader.to_frame(rows)
        source_label = 'Uploaded CSV'
        details = f'Historical export · Feed delay unknown · Price adjustment: {adjustment}'
    try:
        summary = snapshot(rows, symbol, timeframe, adjustment=adjustment)
    except (ValueError, KeyError, TypeError) as exc:
        st.error(f'Unable to use these bars: {exc}')
        st.stop()
    summary['source'] = 'yfinance' if source == LIVE else 'user_csv'
    if source == LIVE:
        summary['fetched_at'] = fetched.isoformat()
        summary['cached_fallback'] = source_label.startswith('Last successful')
        summary['warnings'][0] = 'Yahoo Finance bars are research data, not verified real-time quotes or executable setups.'
    bar_time = raw.index[-1].strftime('%Y-%m-%d %H:%M UTC')
    age_hours = summary['freshness']['age_seconds'] / 3600
    details += f' · Bar timestamp age {age_hours:.1f}h (not feed delay)'
    st.html(f'<div class="market-status"><span class="market-chip">{escape(source_label)}</span>'
            f'<span class="market-note">{escape(symbol)} · {escape(timeframe)} · Last bar {bar_time}</span></div>')
    st.caption(details)
    return rows, DataLoader.get_technical_indicators(raw), summary, adjustment


def render_chart(frame):
    st.subheader('Price & volume')
    overlays = st.multiselect('Chart overlays', ['SMA20', 'SMA50', 'EMA20', 'Bollinger Bands'], default=['SMA20'])
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=.04, row_heights=[.8, .2])
    fig.add_trace(go.Candlestick(x=frame.index, open=frame['Open'], high=frame['High'],
                                low=frame['Low'], close=frame['Close'], name='OHLC',
                                increasing_line_color=UP, decreasing_line_color=DOWN), row=1, col=1)
    colors = {'SMA20': '#f1c971', 'SMA50': '#9db4ff', 'EMA20': '#72d4f3',
              'BB_Upper': '#ae98db', 'BB_Lower': '#ae98db'}
    for name in overlays:
        for column in (['BB_Upper', 'BB_Lower'] if name == 'Bollinger Bands' else [name]):
            fig.add_trace(go.Scatter(x=frame.index, y=frame[column], name=column,
                                     line={'width': 1.4, 'color': colors[column]}), row=1, col=1)
    volume_colors = [UP if close >= opened else DOWN for close, opened in zip(frame['Close'], frame['Open'])]
    fig.add_trace(go.Bar(x=frame.index, y=frame['Volume'], name='Volume', marker_color=volume_colors,
                         opacity=.57), row=2, col=1)
    fig.update_layout(height=515, autosize=True, xaxis_rangeslider_visible=False,
                      margin={'l': 4, 'r': 6, 't': 12, 'b': 6}, legend={'orientation': 'h'})
    st.plotly_chart(fig, use_container_width=True, config={'displaylogo': False, 'scrollZoom': False})


def render_kpis(summary, frame):
    latest = summary['latest_ohlcv']
    change = (latest['Close'] / frame['Close'].iloc[-2] - 1) * 100 if len(frame) > 1 else None
    rsi = summary['indicators']['RSI']
    sma = summary['indicators']['SMA20']
    trend = ('SMA20 warming up' if sma is None else 'Above SMA20' if latest['Close'] > sma else
             'Below SMA20' if latest['Close'] < sma else 'At SMA20')
    values = [
        ('Price', f"{latest['Close']:,.2f}", 'Latest bar close', ''),
        ('Change', f'{change:+.2f}%' if change is not None else '—', 'Vs. previous bar',
         'market-up' if change and change > 0 else 'market-down' if change and change < 0 else ''),
        ('Volume', f"{latest['Volume']:,.0f}", 'Latest bar', ''),
        ('RSI · 14 bars', f'{rsi:.1f}' if rsi is not None else '—', trend,
         'market-up' if trend == 'Above SMA20' else 'market-down' if trend == 'Below SMA20' else ''),
    ]
    cards = ''.join(f'<div class="market-kpi"><div class="market-label">{label}</div>'
                    f'<div class="market-value {accent}">{value}</div>'
                    f'<div class="market-note">{note}</div></div>' for label, value, note, accent in values)
    st.html(f'<section aria-label="Market metrics" class="market-kpis">{cards}</section>')


def render_scenario(summary):
    st.subheader('Scenario / invalidation — not a guaranteed forecast')
    st.json(summary['scenario'])
    st.caption('Educational research only. Keep daytrade/core sleeves separate. Gaps may exceed stops; tax lots and wash-sale effects require separate review.')


def show_success(message):
    st.success(message)


def show_error(message):
    st.error(message)


def show_loading(message):
    return st.spinner(message)
