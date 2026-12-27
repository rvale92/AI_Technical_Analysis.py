"""Shared market dashboard and local CSV research controls."""
import csv
from datetime import datetime, timezone
from html import escape
import logging
from math import isfinite
from urllib.parse import quote

import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from backend.data_loader import DataLoader, NoMarketBars, market_cache_key
from scripts.analyst_snapshot import INTERVALS, snapshot

UP, DOWN = '#49dba1', '#ff788a'
LIVE, OFFLINE = 'Live (yfinance)', 'Offline CSV upload'
PRESETS = ('SPY', 'QQQ', 'AAPL', 'NVDA', 'BTC-USD')
LIVE_PERIODS = {'1d': '6mo', '1h': '1mo', '15m': '5d', '5m': '5d', '1wk': '2y'}

DASHBOARD_CSS = """
<style>
.stMainBlockContainer { max-width: 84rem; padding-top: 3.6rem; font-variant-numeric: tabular-nums; }
.stMainBlockContainer > [data-testid="stVerticalBlock"] { gap: .8rem; }
.stMainBlockContainer h1, .stMainBlockContainer h2, .stMainBlockContainer h3 { letter-spacing: -.025em; }
.market-hero, .market-kpi, .st-key-market_chart {
  border: 1px solid #25334a; border-radius: 18px; }
.market-hero { padding: clamp(.9rem, 2vw, 1.4rem);
  background: radial-gradient(ellipse at 95% 0%, #153750, transparent 65%),
              linear-gradient(135deg, #111d33, #0b1424); }
.market-hero h1 { padding: .14rem 0 .3rem; margin: 0; line-height: 1.15;
  font-size: clamp(1.65rem, 4vw, 2.65rem); }
.market-hero p, .market-note { margin: 0; color: #aab9cf; font-size: .83rem; line-height: 1.4; }
.market-kicker, .market-label { color: #aab9cf; font-size: .69rem;
  font-weight: 650; letter-spacing: .075em; text-transform: uppercase; }
.market-kicker { color: #7dd3fc; }
.market-status { display: flex; flex-wrap: wrap; align-items: center; gap: .25rem .65rem; }
.market-symbol { font-weight: 700; color: #f1f5f9; overflow-wrap: anywhere; }
.market-chip { border-radius: 999px; border: 1px solid #274458; background: #102334;
  color: #bae6fd; padding: .12rem .5rem; font-size: .73rem; font-weight: 650; }
.market-chip-caution { border-color: #67522e; background: #2a2216; color: #fcd98c; }
.market-kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: .6rem; }
.market-kpi { min-width: 0; position: relative; padding: .68rem .78rem;
  background: radial-gradient(ellipse at 100% 0%, #15283e, transparent 80%), #0f172a; }
.market-kpi-heading { display: flex; align-items: center; justify-content: space-between;
  gap: .25rem; min-height: 1.45rem; }
.market-value { color: #f1f5f9; font-size: clamp(1.12rem, 2.5vw, 1.65rem); font-weight: 700;
  font-variant-numeric: tabular-nums; line-height: 1.2; overflow-wrap: anywhere; }
.market-up { color: #49dba1; } .market-down { color: #ff788a; }
.market-kpi .market-note { font-size: .73rem; margin-top: .22rem; overflow-wrap: anywhere; }
.market-model-kpis { margin: 0; }
.market-model-kpis .market-kpi { overflow-wrap: anywhere; }
.market-model-kpis .market-value { margin: .2rem 0 0; font-size: 1.05rem; text-wrap: balance; }
.market-model-kpis .market-value-muted { color: #aab9cf; font-weight: 550; }
.market-model-kpis .market-note { display: block; }
.market-spark { width: 3.3rem; height: 1.35rem; flex-shrink: 0; }
.market-ring { width: 1.45rem; height: 1.45rem; flex-shrink: 0; }
.st-key-market_chart { background: #0f172a; padding: .55rem .72rem .15rem; gap: .45rem; }
.st-key-market_chart h3 { padding: .2rem 0; }
.st-key-market_chart [data-testid="stHorizontalBlock"] { align-items: center; gap: .5rem; }
.st-key-market_presets [data-testid="stHorizontalBlock"] { gap: .5rem; }
.st-key-market_interval { max-width: 16rem; }
.st-key-market_navigation [data-testid="stPageLink-NavLink"] { border-radius: .65rem;
  background: #0f172a; border: 1px solid #25334a; color: #e0f2fe;
  font-weight: 650; min-height: 2.75rem; padding-inline: .7rem; }
.st-key-market_navigation [data-testid="stPageLink-NavLink"]:hover { border-color: #38bdf8; }
.st-key-market_navigation [data-testid="stPageLink-NavLink"]:focus-visible {
  outline: 2px solid #38bdf8; outline-offset: -2px; }
.market-facts { margin: 0; padding: 0; border-block: 1px solid #25334a; }
.market-facts > div { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: .5rem; padding: .38rem .2rem; overflow-wrap: anywhere; }
.market-facts > div + div { border-top: 1px solid #25334a; }
.market-facts dt { font-weight: 650; }
.market-facts dd { margin: 0; text-align: right; }
.market-facts .market-note { display: block; font-weight: 400; }
@media (max-width: 640px) {
  .stMainBlockContainer { padding: 3.25rem .8rem 2rem; }
  .stMainBlockContainer > [data-testid="stVerticalBlock"] { gap: .5rem; }
  .stMainBlockContainer h1 { font-size: clamp(1.4rem, 6vw, 1.75rem); line-height: 1.15; }
  .market-hero { padding: .75rem; }
  .market-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .45rem; }
  .market-kpi { padding: .5rem .62rem; border-radius: 16px; }
  .market-spark { width: 2.3rem; }
  .st-key-market_chart { padding: .32rem .45rem .12rem; gap: .28rem; }
  .st-key-market_chart h3 { font-size: 1rem; }
  .st-key-market_chart [data-testid="stHorizontalBlock"] {
    display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.5fr); }
  .st-key-market_chart [data-testid="stColumn"] { width: auto; min-width: 0; }
  .st-key-market_presets [data-testid="stHorizontalBlock"] {
    display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)) minmax(0, 1.5fr); gap: .3rem; }
  .st-key-market_presets [data-testid="stColumn"] { width: auto; min-width: 0; }
  .st-key-market_presets button { min-height: 2.75rem; padding-inline: .15rem; }
  .st-key-market_presets button p { font-size: .73rem; }
}
</style>
"""


def setup_page(title='Analyst terminal', *, hero=False):
    st.set_page_config(page_title=title, page_icon='📈', layout='wide')
    st.html(DASHBOARD_CSS)
    st.session_state.market_page = title
    if hero:
        st.html(f'<header class="market-hero"><div class="market-kicker">Market workspace</div>'
                f'<h1>{escape(title)}</h1><p>Charts, market context and scenarios · read-only research</p></header>')
    else:
        st.title(title)
        st.caption('Read-only research · no orders or model API calls')


def setup_sidebar():
    st.sidebar.title('Market controls')


@st.cache_data(ttl=120, max_entries=32, show_spinner=False)
def _yahoo_bars(key, period):
    mode, symbol, timeframe = key
    if mode != LIVE:
        raise ValueError('Yahoo Finance is only available in Live mode')
    frame = DataLoader.get_market_data(symbol, period=period,
                                       interval=timeframe, allow_network=True)
    if frame is None or frame.empty:
        raise NoMarketBars(f'No OHLCV bars returned for {symbol}')
    return frame, datetime.now(timezone.utc)


def _widget_key(name):
    return f'_{name}:{st.session_state.market_page}'


def _remember_choice(name, key):
    st.session_state[name] = st.session_state[key]


def _choice(widget, label, options, name, **kwargs):
    # Persistent keys are independent of Streamlit's page-scoped widget keys.
    state = st.session_state
    state.setdefault(name, options[0])
    key = _widget_key(name)
    state.setdefault(key, state[name])
    widget(label, options, key=key, on_change=_remember_choice, args=(name, key), **kwargs)
    return state[name]


def _select_preset(symbol):
    state = st.session_state
    state.market_preset = symbol
    state.market_custom = state[_widget_key('market_custom')] = ''


def _custom_changed():
    state = st.session_state
    state.market_custom = state[_widget_key('market_custom')]
    state.market_preset = None


def _symbol_input():
    state = st.session_state
    state.setdefault('market_preset', PRESETS[0])
    state.setdefault('market_custom', '')
    custom_key = _widget_key('market_custom')
    state.setdefault(custom_key, state.market_custom)
    with st.container(key='market_presets'):
        st.caption('Quick picks')
        for col, symbol in zip(st.columns(len(PRESETS)), PRESETS):
            selected = state.market_preset == symbol and not state.market_custom.strip()
            col.button(symbol, key=f'pick:{symbol}', type='primary' if selected else 'secondary',
                       use_container_width=True, on_click=_select_preset, args=(symbol,))
    st.text_input('Custom ticker', key=custom_key, on_change=_custom_changed,
                  placeholder='AAPL, BTC-USD, GC=F, EURUSD=X …')
    custom = state.market_custom
    # A submitted blank custom value clears the preset so it cannot trigger a fetch.
    return custom if custom.strip() else state.market_preset or ''


def _live_input(key, period):
    _, symbol, _ = key
    fallback_key = (key, period)
    if st.sidebar.button('Refresh Yahoo data', use_container_width=True):
        _yahoo_bars.clear(key, period)
    try:
        frame, fetched = _yahoo_bars(key, period)
    except NoMarketBars:
        st.session_state.get('market_fallback', {}).pop(fallback_key, None)
        st.caption(f'No OHLCV bars returned for {symbol}. Retry or switch to Offline CSV upload.')
        st.stop()
    except Exception as exc:
        logging.getLogger(__name__).warning('Yahoo fetch failed (%s)', type(exc).__name__)
        last = st.session_state.get('market_fallback', {}).get(fallback_key)
        if last is None:
            st.caption(f'No OHLCV bars returned for {symbol}. Retry or switch to Offline CSV upload.')
            st.stop()
        st.caption('Yahoo Finance unavailable. Showing the last successful result from this session, not a new quote.')
        return last[0], last[1], 'Last successful Yahoo Finance result'
    # Keep a one-entry fallback scoped by source, ticker, interval and lookback.
    st.session_state.market_fallback = {fallback_key: (frame, fetched)}
    return frame, fetched, 'Yahoo Finance · yfinance'


def render_market_provenance(summary):
    """Show full source and bar context from the existing snapshot payload."""
    if summary['source'] == 'yfinance':
        fetched = datetime.fromisoformat(summary['fetched_at']).astimezone(timezone.utc)
        source_label = 'Last successful Yahoo Finance result' if summary['cached_fallback'] else 'Yahoo Finance · yfinance'
        details = f'Fetched {fetched:%Y-%m-%d %H:%M:%S} UTC · Feed delay unverified · Adjusted OHLC; latest bar may be incomplete'
    else:
        source_label = 'Uploaded CSV'
        details = (f'Historical export · {summary["timeframe"]} inferred from timestamp spacing (not verified) '
                   f'· Feed delay unknown · Price adjustment: {summary["adjustment"]}')
    bar_time = datetime.fromisoformat(summary['timestamp']).astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    age_hours = summary['freshness']['age_seconds'] / 3600
    st.html(f'<div class="market-status"><span class="market-chip">{escape(source_label)}</span>'
            f'<span class="market-note">Last bar {bar_time}</span></div>')
    st.caption(f'{details} · Bar timestamp age {age_hours:.1f}h (not feed delay)')


def _symbol_status(symbol, timeframe, summary=None):
    badge = ''
    if summary is not None:
        stale = summary['freshness']['flag'] == 'stale'
        if summary['source'] == 'user_csv':
            source = 'CSV'
        else:
            source = 'Cached Yahoo' if summary['cached_fallback'] else 'Yahoo'
        freshness = 'Stale bars' if stale else 'Freshness unverified'
        tone = ' market-chip-caution' if stale else ''
        badge = f'<span class="market-chip{tone}">{source} · {freshness}</span>'
    interval = f'{timeframe} bars' if timeframe else 'Interval from CSV'
    if summary is not None and summary['source'] == 'user_csv':
        interval += ' (inferred)'
    return (f'<div class="market-status"><span class="market-symbol">{escape(symbol)}</span>'
            f'<span class="market-note">{escape(interval)}</span>{badge}</div>')


def _csv_interval(index):
    """Infer nominal cadence from the shortest observed gap, not the live widget."""
    gaps = [(end - start).total_seconds() for start, end in zip(index, index[1:])]
    if gaps:
        shortest = min(gaps)
        for interval, seconds in INTERVALS.items():
            # Allow a one-hour UTC shift for daily or weekly session timestamps.
            tolerance = 3600 if interval in ('1d', '1wk') else 0
            if abs(shortest - seconds) <= tolerance:
                # A single short anomaly in a longer export isn't evidence of intraday cadence.
                if seconds < INTERVALS['1d'] and len(gaps) > 1 and gaps.count(shortest) < 2:
                    break
                return interval
    raise ValueError('Could not infer a supported bar interval. Upload an OHLCV export with at least two consecutive bars.')


def load_context(*, compact_provenance=False, inline_interval=False):
    setup_sidebar()
    source = _choice(st.sidebar.radio, 'Data source', (LIVE, OFFLINE), 'market_source')
    ticker = _symbol_input()
    timeframe = '1d'  # Provisional context for an empty upload; never displayed as CSV cadence.
    if source == LIVE:
        controls = st.container(key='market_interval') if inline_interval else st.sidebar
        timeframe = _choice(controls.selectbox, 'Bar interval', tuple(LIVE_PERIODS), 'market_live_interval')
    st.session_state.market_context = None
    st.session_state.active_ticker = None
    try:
        key = market_cache_key(source, ticker, timeframe)
    except ValueError as exc:
        st.caption(str(exc))
        st.stop()
    _, symbol, _ = key
    st.session_state.market_context = key
    st.session_state.active_ticker = symbol
    replace_status = compact_provenance or source == OFFLINE
    status = st.empty() if replace_status else st
    status.html(_symbol_status(symbol, timeframe if source == LIVE else None))
    if source == LIVE:
        raw, fetched, source_label = _live_input(key, LIVE_PERIODS[timeframe])
        adjustment = raw.attrs['adjustment']
        rows = [{'Timestamp': stamp.isoformat(), **bar} for stamp, bar in zip(raw.index, raw.to_dict('records'))]
    else:
        upload = st.sidebar.file_uploader(f'Read-only OHLCV CSV for {symbol}', type=['csv'],
                                          key=f'csv:{source}:{symbol}')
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
        try:
            timeframe = _csv_interval(raw.index)
        except ValueError as exc:
            st.warning(str(exc))
            st.stop()
        st.session_state.market_context = market_cache_key(source, symbol, timeframe)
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
    if replace_status:
        status.html(_symbol_status(symbol, timeframe, summary))
    if not compact_provenance:
        render_market_provenance(summary)
    return rows, DataLoader.get_technical_indicators(raw), summary, adjustment


def render_chart(frame):
    with st.container(key='market_chart'):
        heading, controls = st.columns([2, 1])
        heading.subheader('Price & volume')
        overlays = controls.multiselect('Chart overlays', ['SMA20', 'SMA50', 'EMA20', 'Bollinger Bands'],
                                        default=['SMA20'])
        fig = _price_figure(frame, overlays)
        st.plotly_chart(fig, use_container_width=True, config={'displaylogo': False, 'scrollZoom': False})


def _price_figure(frame, overlays):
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
    fig.update_layout(height=400, autosize=True, xaxis_rangeslider_visible=False,
                      paper_bgcolor='#0F172A', plot_bgcolor='#0B1324', font={'color': '#CBD5E1'},
                      margin={'l': 4, 'r': 8, 't': 8, 'b': 4}, legend={'orientation': 'h'})
    fig.update_xaxes(gridcolor='#1D2B40', zerolinecolor='#25334A', automargin=True)
    fig.update_yaxes(gridcolor='#1D2B40', zerolinecolor='#25334A', automargin=True)
    return fig


def _kpi_graphic(class_name, svg):
    # Streamlit 1.46 sanitizes inline SVG out of st.html. Use a local image
    # URI for this fixed SVG markup with numeric data; no network asset needed.
    return f'<img class="{class_name}" alt="" src="data:image/svg+xml,{quote(svg, safe="")}">'


def _sparkline(series):
    """Decorative trace of recent bars only; omit if there is no usable series."""
    values = [float(value) for value in series.iloc[-24:]]
    if len(values) < 2 or not all(map(isfinite, values)):
        return ''
    low, high = min(values), max(values)
    scaled = [(value - low) / (high - low) for value in values] if high > low else [.5] * len(values)
    points = ' '.join(
        f'{1 + i * 62 / (len(values) - 1):.2f},{19 - 16 * value:.2f}' for i, value in enumerate(scaled)
    )
    return _kpi_graphic('market-spark', '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 22">'
                        f'<polyline points="{points}" fill="none" stroke="#7DD3FC" stroke-width="1.6" '
                        'stroke-linecap="round" stroke-linejoin="round"/></svg>')


def _rsi_ring(rsi):
    """Decorative 0–100 RSI gauge; never fills for an unavailable value."""
    if rsi is None or not isfinite(rsi):
        return ''
    return _kpi_graphic('market-ring', '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
                        'fill="none" stroke-width="2.5"><circle cx="12" cy="12" r="9" stroke="#334155"/>'
                        '<circle cx="12" cy="12" r="9" pathLength="100" stroke="#7DD3FC" '
                        f'stroke-dasharray="{max(0, min(rsi, 100)):.2f} 100" transform="rotate(-90 12 12)"/></svg>')


def render_kpis(summary, frame):
    latest = summary['latest_ohlcv']
    change = (latest['Close'] / frame['Close'].iloc[-2] - 1) * 100 if len(frame) > 1 else None
    rsi = summary['indicators']['RSI']
    sma = summary['indicators']['SMA20']
    trend = ('SMA20 warming up' if sma is None else 'Above SMA20' if latest['Close'] > sma else
             'Below SMA20' if latest['Close'] < sma else 'At SMA20')
    values = [
        ('Price', f"{latest['Close']:,.2f}", f"{escape(summary['ticker'])} · Latest bar close", '',
         _sparkline(frame['Close'])),
        ('Change', f'{change:+.2f}%' if change is not None else '—', 'Vs. previous bar',
         'market-up' if change and change > 0 else 'market-down' if change and change < 0 else '', ''),
        ('Volume', f"{latest['Volume']:,.0f}", 'Latest bar', '', _sparkline(frame['Volume'])),
        ('RSI · 14 bars', f'{rsi:.1f}' if rsi is not None else '—', trend,
         'market-up' if trend == 'Above SMA20' else 'market-down' if trend == 'Below SMA20' else '',
         _rsi_ring(rsi)),
    ]
    cards = ''.join('<div class="market-kpi"><div class="market-kpi-heading">'
                    f'<div class="market-label">{label}</div>{graphic}</div>'
                    f'<div class="market-value {accent}">{value}</div>'
                    f'<div class="market-note">{note}</div></div>'
                    for label, value, note, accent, graphic in values)
    st.html(f'<section aria-label="Market metrics" class="market-kpis">{cards}</section>')


def render_facts(label, rows):
    """Render plain-text label/value/note triples without a wide table or a card grid."""
    facts = []
    for term, value, note in rows:
        detail = f'<span class="market-note">{escape(note)}</span>' if note else ''
        facts.append(f'<div><dt>{escape(term)}{detail}</dt><dd>{escape(value)}</dd></div>')
    st.html(f'<dl class="market-facts" aria-label="{escape(label)}">{"".join(facts)}</dl>')


def render_scenario(summary):
    scenario = summary['scenario']
    st.markdown('**Descriptive only · not a guaranteed forecast**')
    bands = ((label, scenario[key]) for label, key in (
        ('Lower reference (−1 ATR)', 'reference_lower_1atr'),
        ('Upper reference (+1 ATR)', 'reference_upper_1atr'),
    ))
    render_facts('Reference levels', [(label, f'{value:,.2f}' if value is not None else 'Unavailable', '')
                                      for label, value in bands]
                 + [('Confidence', 'Not calibrated', '')])
    st.markdown('**Invalidation**')
    st.markdown(scenario['invalidation'])
    st.caption('Educational research only. Keep daytrade/core sleeves separate. Gaps may exceed stops; tax lots and wash-sale effects require separate review.')


def show_success(message):
    st.success(message)


def show_error(message):
    st.error(message)


def show_loading(message):
    return st.spinner(message)
