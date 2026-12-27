"""Shared offline research terminal. Native theme only; no CSS selectors."""
import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from backend.data_loader import DataLoader
from scripts.analyst_snapshot import snapshot


def setup_page(title='Analyst terminal'):
    st.set_page_config(page_title=title, page_icon='📈', layout='wide')
    st.title(title)
    st.caption('READ-ONLY RESEARCH · OFFLINE CSV · NO ORDERS · NO MODEL API CALLS')


def setup_sidebar():
    st.sidebar.title('Research inputs')


def load_context():
    setup_sidebar()
    top = st.columns([2, 1, 2])
    symbol = top[0].text_input('Symbol (user-declared)', value='AAPL').strip().upper()
    timeframe = top[1].selectbox('Bar timeframe', ['1d','1h','30m','15m','5m','1m','1wk'])
    top[2].info('OFFLINE · DELAY UNKNOWN')
    upload = st.sidebar.file_uploader('Read-only OHLCV CSV', type=['csv'])
    adjustment = st.sidebar.selectbox('Adjustment (user-declared)', ['unknown','raw','split_adjusted','total_return_adjusted'])
    st.sidebar.caption('Timestamp must include UTC offset. Columns: Timestamp, Open, High, Low, Close, Volume. Upload is not written to disk.')
    if upload is None:
        st.info('Supply an OHLCV export to display the chart. No automatic downloads or fabricated prices.')
        st.stop()
    try:
        rows = DataLoader.read_csv(upload)
        summary = snapshot(rows, symbol, timeframe, adjustment=adjustment)
        frame = DataLoader.get_technical_indicators(DataLoader.to_frame(rows))
    except (ValueError, KeyError, TypeError, UnicodeError) as exc:
        st.error(f'Invalid CSV: {exc}')
        st.stop()
        raise RuntimeError('Streamlit stop returned unexpectedly') from exc
    st.caption(f"{symbol} · {timeframe} · {summary['timestamp']} · {summary['freshness']['flag'].upper()} · {adjustment}")
    st.warning('Historical user-supplied data, not a verified current quote. Unknown/raw adjustments may distort signals.')
    return rows, frame, summary, adjustment


def render_chart(frame):
    overlays = st.multiselect('Indicator overlays', ['SMA20','SMA50','EMA20','Bollinger Bands'], default=['SMA20','SMA50'])
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=.04, row_heights=[.78,.22])
    fig.add_trace(go.Candlestick(x=frame.index, open=frame['Open'], high=frame['High'],
                                low=frame['Low'], close=frame['Close'], name='OHLC'), row=1, col=1)
    for name in overlays:
        for column in (['BB_Upper','BB_Lower'] if name == 'Bollinger Bands' else [name]):
            fig.add_trace(go.Scatter(x=frame.index, y=frame[column], name=column, line={'width': 1.3}), row=1, col=1)
    fig.add_trace(go.Bar(x=frame.index, y=frame['Volume'], name='Volume'), row=2, col=1)
    fig.update_layout(height=620, xaxis_rangeslider_visible=False,
                      margin={'l': 0, 'r': 0, 't': 20, 'b': 0}, legend={'orientation': 'h'})
    st.plotly_chart(fig, use_container_width=True, theme='streamlit')


def render_kpis(summary):
    values = [('Last historical close', summary['latest_ohlcv']['Close']),
              ('RSI14 (SMA)', summary['indicators']['RSI']),
              ('ATR14 (SMA)', summary['indicators']['ATR14']),
              ('Volume / prior 20', summary['volume']['ratio_to_prior_20_bars'])]
    for col, (label, value) in zip(st.columns(4), values):
        col.metric(label, 'Warm-up / unavailable' if value is None else f'{value:,.2f}')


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
