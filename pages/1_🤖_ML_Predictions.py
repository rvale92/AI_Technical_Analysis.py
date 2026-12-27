from html import escape

import plotly.graph_objects as go
import streamlit as st

from backend.ml_predictor import MLPredictor
from frontend.layout import load_context, render_chart, render_kpis, render_market_provenance, setup_page


SCENARIO_LABELS = {
    'upside': 'Upside',
    'downside': 'Downside',
    'within_volatility_band': 'Within volatility band',
}
FEATURE_LABELS = {
    'log_return': 'Latest log return',
    'distance_sma_atr': 'Distance from SMA20',
    'range_atr': 'Bar range',
    'volume_z': 'Relative volume',
    'volatility20': '20-bar volatility',
}


def scenario_name(key):
    return SCENARIO_LABELS.get(key, 'No scenario')


def feature_value(feature, value):
    if feature in ('log_return', 'volatility20'):
        return f'{value:.2%}'
    unit = ' ATR' if feature in ('distance_sma_atr', 'range_atr') else ' z'
    return f'{value:.2f}{unit}'


def render_model_summary(result):
    validation = result['validation']
    accuracy, baseline = validation['accuracy'], validation['majority_baseline_accuracy']
    shortfall = baseline - accuracy if accuracy is not None and baseline is not None else 0
    if shortfall > 0:
        st.html('<div class="market-status"><span class="market-chip market-chip-caution">'
                'Below baseline · No edge shown</span>'
                f'<span class="market-note">{shortfall * 100:.1f} pp behind majority</span></div>')

    horizon = result['horizon_bars']
    metrics = (
        ('Fitted class', scenario_name(result['scenario']), '', shortfall > 0),
        ('Test accuracy', f'{accuracy:.1%}' if accuracy is not None else 'Unavailable',
         f'{validation["test_samples"]} test bars' if accuracy is not None else 'No validation score', False),
        ('Majority baseline', f'{baseline:.1%}' if baseline is not None else 'Unavailable', '', False),
        ('Horizon', f'{horizon} {"bar" if horizon == 1 else "bars"}', '', False),
    )
    cards = []
    for label, value, note, muted in metrics:
        tone = ' market-value-muted' if muted else ''
        detail = f'<span class="market-note">{escape(note)}</span>' if note else ''
        cards.append(f'<div class="market-kpi"><dt class="market-label">{escape(label)}</dt>'
                     f'<dd class="market-value{tone}">{escape(value)}{detail}</dd></div>')
    st.html('<dl class="market-kpis market-model-kpis" aria-label="Model summary">' + ''.join(cards) + '</dl>')


def render_explanation(result):
    details = result['explainability']
    with st.container(border=True):
        if details is None:
            st.markdown('**Why there is no scenario**')
            st.write('Insufficient bars or usable indicators for this ticker and horizon. Try a longer history or a shorter horizon.')
        else:
            name = scenario_name(details['closest'])
            st.markdown(f'**Why it chose {name}**')
            runner = details['runner_up']
            margin = details['distance_margin']
            if runner is None:
                st.write('Only one class was present in the final training fit. There was no runner-up, so no feature can distinguish a winner.')
            else:
                runner_name = scenario_name(runner)
                if margin == 0:
                    st.write(f'{name} tied with {runner_name} on distance. The model used its fixed class order to break the tie.')
                else:
                    st.write(f'The latest bar was closest to the fitted {name.lower()} centroid (the class-average feature profile). '
                             f'The runner-up was {runner_name.lower()}, with a distance gap of {margin:.3g}.')
                strongest = sorted(details['feature_comparison'], key=lambda row: row['advantage_vs_runner_up'], reverse=True)
                for row in [row for row in strongest if row['advantage_vs_runner_up'] > 0][:3]:
                    key = row['feature']
                    current = feature_value(key, row['current'])
                    center = feature_value(key, row['winning_centroid'])
                    st.markdown(f'- **{FEATURE_LABELS[key]}:** {current} now vs. {center} in the chosen class. '
                                f'It was closer to that class than to the runner-up on this feature.')
            if details['unobserved_classes']:
                st.caption('No fitted centroid: ' + ', '.join(map(scenario_name, details['unobserved_classes'])) + '.')
    if details is not None:
        distances = details['centroid_distances']
        fig = go.Figure(go.Bar(
            x=list(distances.values()), y=list(distances), orientation='h',
            marker_color=['#7dd3fc' if key == details['closest'] else '#50657d' for key in distances],
            customdata=[scenario_name(key) for key in distances],
            hovertemplate='%{customdata}: %{x:.4g}<extra></extra>',
        ))
        fig.update_layout(autosize=True, height=48 + 33 * len(distances), margin=dict(l=4, r=12, t=4, b=28))
        fig.update_xaxes(nticks=4, automargin=True, tickfont=dict(size=11))
        fig.update_yaxes(autorange='reversed', automargin=True, tickfont=dict(size=11), tickmode='array',
                         tickvals=list(distances), ticktext=['Within band' if key == 'within_volatility_band'
                                                            else scenario_name(key) for key in distances])
        st.markdown('**Centroid distance**')
        st.caption('Squared standardized distance. Lower means a closer fit.')
        st.plotly_chart(fig, use_container_width=True, config={'displayModeBar': False, 'scrollZoom': False})


def main():
    setup_page('Scenario research')
    rows, frame, summary, adjustment = load_context(compact_provenance=True)
    run = st.button('Run local walk-forward research', type='primary', use_container_width=True)
    with st.expander('Validation assumptions', expanded=False):
        horizon = st.slider('Horizon in bars (not calendar days)', 1, 30, 5)
        cols = st.columns(3)
        spread = cols[0].number_input('Full spread, round trip (bps)', min_value=0.0, value=5.0)
        slip = cols[1].number_input('Slippage per side (bps)', min_value=0.0, value=5.0)
        fees = cols[2].number_input('Fees per side (bps)', min_value=0.0, value=1.0)
        st.caption('Volatility-scaled directional labels; no future price path. All computation is local.')
        render_market_provenance(summary)

    # Keep results local to the button run; changing data, symbol or interval discards them.
    result = None
    if run:
        result = MLPredictor().predict(rows, horizon, spread_bps=spread, slippage_bps=slip,
                                       fees_bps=fees, adjustment=adjustment)
        result['ticker'] = summary['ticker']
        result['timeframe'] = summary['timeframe']
        result['source'] = summary['source']
        render_model_summary(result)
        st.caption('Descriptive fit only. No calibrated probabilities, price targets, or trade signals.')
        render_explanation(result)
        with st.expander('Invalidation and limitations', expanded=False):
            for label, key in (('Invalidation', 'invalidation'), ('Limitations', 'limitations')):
                st.markdown(f'**{label}**\n\n' + '\n'.join(f'- {item}' for item in result[key]))

    with st.expander('Market context', expanded=result is None):
        render_kpis(summary, frame)
        render_chart(frame)
    if result is not None:
        with st.expander('Raw model output (JSON)', expanded=False):
            st.json(result, expanded=False)


if __name__ == '__main__':
    main()
