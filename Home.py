from frontend.layout import setup_page, load_context, render_chart, render_kpis, render_scenario

setup_page()
rows, frame, summary, adjustment = load_context()
render_chart(frame)
render_kpis(summary)
render_scenario(summary)
