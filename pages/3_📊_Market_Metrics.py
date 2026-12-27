import plotly.express as px
import streamlit as st
from frontend.layout import setup_page, load_context, render_chart, render_kpis, render_scenario

setup_page('Market observations')
rows, frame, summary, adjustment = load_context()
render_chart(frame)
render_kpis(summary, frame)
left, right = st.columns(2)
with left:
    st.subheader('RSI14')
    st.plotly_chart(px.line(frame, y='RSI'), use_container_width=True)
with right:
    st.subheader('MACD / signal')
    st.plotly_chart(px.line(frame, y=['MACD', 'Signal_Line']), use_container_width=True)
render_scenario(summary)
with st.expander('Deterministic snapshot / provenance'):
    st.json(summary)
