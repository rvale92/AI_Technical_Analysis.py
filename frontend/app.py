"""Compatibility entry point for the market terminal; no legacy forecast path."""
from frontend.layout import setup_page, load_context, render_chart, render_kpis, render_scenario


def main():
    setup_page()
    rows, frame, summary, adjustment = load_context()
    render_chart(frame)
    render_kpis(summary, frame)
    render_scenario(summary)


if __name__ == '__main__':
    main()
