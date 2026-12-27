import plotly.express as px
import streamlit as st
from frontend.layout import load_context, render_chart, render_kpis, render_scenario, setup_page


setup_page('Analyst terminal', hero=True)

with st.container(key='market_navigation'):
    st.page_link('pages/1_🤖_ML_Predictions.py', label='Scenario research')

_, frame, summary, _ = load_context()
render_kpis(summary, frame)
render_chart(frame)

with st.expander('Reference bands and invalidation'):
    render_scenario(summary)
    st.markdown('''**Research checks**
- Define the account/sleeve and maximum risk explicitly; never borrow capacity from core assets.
- Review completed bars, corporate actions, liquidity, spread, slippage, and fees.
- Require out-of-sample validation and a written invalidation condition.
- No broker connectivity, orders, paper orders, or automatic rebalancing.
''')
    st.caption('Legacy backtest disabled: summed returns, asset-based drawdown, and friction-free same-close assumptions were misleading. No performance claims are emitted.')

with st.expander('Market indicators and snapshot'):
    for label, series in (('RSI14', 'RSI'), ('MACD / signal', ['MACD', 'Signal_Line'])):
        st.markdown(f'**{label}**')
        fig = px.line(frame, y=series)
        fig.update_layout(height=230, margin=dict(l=4, r=8, t=8, b=4), legend=dict(orientation='h'))
        st.plotly_chart(fig, use_container_width=True, config={'displaylogo': False, 'scrollZoom': False})
    st.caption('Deterministic snapshot / provenance (JSON)')
    st.json(summary, expanded=False)
