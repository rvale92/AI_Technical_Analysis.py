import streamlit as st
from backend.ml_predictor import MLPredictor
from frontend.layout import setup_page, load_context, render_chart, render_kpis

setup_page('Scenario research')
rows, frame, summary, adjustment = load_context()
render_chart(frame)
render_kpis(summary, frame)
st.caption('Volatility-scaled directional labels; no future price path. All computation is local.')
with st.expander('Validation assumptions', expanded=True):
    horizon = st.slider('Horizon in bars (not calendar days)', 1, 30, 5)
    cols = st.columns(3)
    spread = cols[0].number_input('Full spread, round trip (bps)', min_value=0.0, value=5.0)
    slip = cols[1].number_input('Slippage per side (bps)', min_value=0.0, value=5.0)
    fees = cols[2].number_input('Fees per side (bps)', min_value=0.0, value=1.0)
if st.button('Run local walk-forward research'):
    result = MLPredictor().predict(rows, horizon, spread_bps=spread, slippage_bps=slip, fees_bps=fees, adjustment=adjustment)
    st.subheader('Scenario / invalidation — uncalibrated, not a guaranteed forecast')
    st.json(result)
