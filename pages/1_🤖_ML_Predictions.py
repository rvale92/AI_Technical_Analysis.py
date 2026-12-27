from html import escape

import plotly.graph_objects as go
import streamlit as st

from backend.ml_predictor import MLPredictor
from frontend.layout import DOWN, UP, load_context, render_chart, render_kpis, setup_page


SCENARIO_LABELS = {
    'upside': ('Upside', 'market-up'),
    'downside': ('Downside', 'market-down'),
    'within_volatility_band': ('Within volatility band', ''),
}
FEATURE_LABELS = {
    'log_return': 'Latest log return',
    'distance_sma_atr': 'Distance from SMA20',
    'range_atr': 'Bar range',
    'volume_z': 'Relative volume',
    'volatility20': '20-bar volatility',
}


def scenario_name(key):
    return SCENARIO_LABELS.get(key, ('No scenario', ''))[0]


def feature_value(feature, value):
    if feature in ('log_return', 'volatility20'):
        return f'{value:.2%}'
    unit = ' ATR' if feature in ('distance_sma_atr', 'range_atr') else ' z'
    return f'{value:.2f}{unit}'


def render_model_summary(result):
    validation = result['validation']
    accuracy, baseline = validation['accuracy'], validation['majority_baseline_accuracy']
    compared = accuracy is not None and baseline is not None
    shortfall = baseline - accuracy if accuracy is not None and baseline is not None else None
    trails = shortfall is not None and shortfall > 0
    scenario, accent = SCENARIO_LABELS.get(result['scenario'], ('No scenario', ''))
    horizon = result['horizon_bars']
    cards = (
        ('Predicted scenario', scenario, 'Closest fitted class, not a price target', accent, True),
        ('Confidence / calibration', 'Uncalibrated research only', 'No estimated probability', '', False),
        ('Out-of-sample accuracy', f'{accuracy:.1%} vs {baseline:.1%}' if compared else 'Unavailable',
         f'Model vs majority · {validation["test_samples"]} bars' if compared else 'No completed validation folds',
         'market-down' if trails else '', False),
        ('Horizon', f'{horizon} {"bar" if horizon == 1 else "bars"}', 'Not calendar days', '', False),
    )
    html = []
    for label, value, note, color, is_badge in cards:
        value_class = 'market-chip' if is_badge else 'market-value'
        html.append(f'<div class="market-kpi"><div class="market-label">{escape(label)}</div>'
                    f'<div><span class="{value_class} {color}">{escape(value)}</span></div>'
                    f'<div class="market-note">{escape(note)}</div></div>')
    st.html('<section aria-label="Model summary" class="market-kpis">' + ''.join(html) + '</section>')
    if shortfall is not None and shortfall > 0:
        st.caption(f'Below the majority baseline by {shortfall * 100:.1f} percentage points in walk-forward validation.')
    return trails


def render_explanation(result, trails):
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
        if trails:
            st.caption('The model trailed the majority baseline. Feature alignment explains the choice; it does not make it a reliable signal.')
        else:
            st.caption('Distances explain the fitted choice, not its probability or future performance.')
    if details is not None:
        distances = details['centroid_distances']
        names = [scenario_name(key) for key in distances]
        fig = go.Figure(go.Bar(
            x=list(distances.values()), y=names, orientation='h',
            marker_color=[{'upside': UP, 'downside': DOWN}.get(key, '#78a9e8')
                          if key == details['closest'] else '#50657d' for key in distances],
            hovertemplate='%{y}: %{x:.4g}<extra></extra>',
        ))
        fig.update_layout(height=180, margin=dict(l=5, r=8, t=8, b=5),
                          xaxis_title='Squared standardized distance · lower is closer',
                          yaxis=dict(autorange='reversed', automargin=True))
        st.caption('Distance to each fitted scenario centroid')
        st.plotly_chart(fig, use_container_width=True, config={'displayModeBar': False})


setup_page('Scenario research')
rows, frame, summary, adjustment = load_context()
st.caption('Volatility-scaled directional labels; no future price path. All computation is local.')
with st.expander('Validation assumptions', expanded=False):
    horizon = st.slider('Horizon in bars (not calendar days)', 1, 30, 5)
    cols = st.columns(3)
    spread = cols[0].number_input('Full spread, round trip (bps)', min_value=0.0, value=5.0)
    slip = cols[1].number_input('Slippage per side (bps)', min_value=0.0, value=5.0)
    fees = cols[2].number_input('Fees per side (bps)', min_value=0.0, value=1.0)

# Keep results local to the button run; changing data, symbol or interval discards them.
result = None
if st.button('Run local walk-forward research', type='primary'):
    result = MLPredictor().predict(rows, horizon, spread_bps=spread, slippage_bps=slip,
                                   fees_bps=fees, adjustment=adjustment)
    result['ticker'] = summary['ticker']
    result['timeframe'] = summary['timeframe']
    result['source'] = summary['source']
    trails = render_model_summary(result)
    render_explanation(result, trails)
    for label, key in (('Invalidation', 'invalidation'), ('Limitations', 'limitations')):
        with st.container(border=True):
            st.markdown(f'**{label}**\n\n' + '\n'.join(f'- {item}' for item in result[key]))

with st.expander('Market context', expanded=result is None):
    render_kpis(summary, frame)
    render_chart(frame)
if result is not None:
    with st.expander('Raw model output (JSON)', expanded=False):
        st.json(result)
