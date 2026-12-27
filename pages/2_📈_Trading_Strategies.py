import streamlit as st
from frontend.layout import setup_page, load_context, render_chart, render_kpis, render_scenario

setup_page('Scenario worksheet')
rows, frame, summary, adjustment = load_context()
render_chart(frame)
render_kpis(summary, frame)
render_scenario(summary)
st.caption('Legacy backtest disabled: summed returns, asset-based drawdown, and friction-free same-close assumptions were misleading. No performance claims are emitted.')
st.markdown('### Research checks\n- Define the account/sleeve and maximum risk explicitly; never borrow capacity from core assets.\n- Review completed bars, corporate actions, liquidity, spread, slippage, and fees.\n- Require out-of-sample validation and a written invalidation condition.\n- No broker connectivity, orders, paper orders, or automatic rebalancing.\n')
