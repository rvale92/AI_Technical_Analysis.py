import streamlit as st
from frontend.layout import setup_page, load_context, render_chart, render_kpis, render_scenario

setup_page('Market observations')
rows, frame, summary, adjustment = load_context()
render_chart(frame)
render_kpis(summary)
left, right = st.columns(2)
with left:
    st.subheader('RSI14')
    st.line_chart(frame[['RSI']])
with right:
    st.subheader('MACD / signal')
    st.line_chart(frame[['MACD','Signal_Line']])
render_scenario(summary)
with st.expander('Deterministic snapshot / provenance'):
    st.json(summary)
