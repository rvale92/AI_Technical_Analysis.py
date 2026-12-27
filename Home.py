import streamlit as st
from frontend.layout import setup_page, load_context, render_chart, render_kpis


setup_page('Analyst terminal', hero=True)

pages = (
    ('pages/1_🤖_ML_Predictions.py', 'Scenario research', 'Walk-forward signals and assumptions'),
    ('pages/2_📈_Trading_Strategies.py', 'Scenario worksheet', 'Review risk and invalidation'),
    ('pages/3_📊_Market_Metrics.py', 'Market observations', 'Inspect momentum and data provenance'),
)
with st.container(key='market_navigation'):
    for index, (column, (page, label, description)) in enumerate(zip(st.columns(3), pages)):
        with column.container(key=f'market_route_{index}', border=True):
            st.page_link(page, label=label)
            st.caption(description)

_, frame, summary, _ = load_context()
render_kpis(summary, frame)
render_chart(frame)
