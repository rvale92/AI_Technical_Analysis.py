"""Offline research baseline, not a price forecaster.

Nearest-centroid classification uses train-fold-only standardization. This small
stdlib baseline makes the leakage controls testable without installing ML stacks.
It is not a validated trading strategy; a production estimator is intentionally deferred.
"""
import math
from statistics import mean, stdev
from backend.data_loader import DataLoader
from backend.indicators import indicator_records

FEATURES = ('log_return', 'distance_sma_atr', 'range_atr', 'volume_z', 'volatility20')
SCENARIOS = {-1: 'downside', 0: 'within_volatility_band', 1: 'upside'}


def _records(data):
    if hasattr(data, 'iterrows'):
        data = [{'Timestamp': stamp.isoformat(), **row.to_dict()} for stamp, row in data.iterrows()]
    return DataLoader.validate_rows(data)


def stationary_features(rows):
    enriched = indicator_records(rows)
    result = []
    for i, r in enumerate(enriched):
        recent = [x['Log_Return'] for x in enriched[max(0, i-19):i+1]]
        if len(recent) < 20 or None in recent or r['ATR14'] in (None, 0) or r['SMA20'] is None or r['Volume_Z20'] is None:
            result.append(None)
            continue
        result.append([r['Log_Return'], (r['Close']-r['SMA20'])/r['ATR14'],
                       (r['High']-r['Low'])/r['ATR14'], r['Volume_Z20'], stdev(recent)])
    return result


def label_rows(rows, features, horizon, friction):
    labels: list[int | None] = [None]*len(rows)
    for i, feature in enumerate(features):
        if feature is None or i+horizon+1 >= len(rows):
            continue
        # Information at close i, hypothetical next-open to later-open return.
        net_log_move = math.log(rows[i+horizon+1]['Open']/rows[i+1]['Open'])
        threshold = feature[-1]*math.sqrt(horizon)+friction
        labels[i] = 1 if net_log_move > threshold else -1 if net_log_move < -threshold else 0
    return labels


class _Centroids:
    def fit(self, x, y):
        columns = list(zip(*x))
        self.means = [mean(c) for c in columns]
        self.scales = [stdev(c) or 1.0 for c in columns]
        transformed = [self.transform(row) for row in x]
        self.centers = {label: [mean(c) for c in zip(*(row for row, target in zip(transformed, y) if target == label))]
                        for label in sorted(set(y))}
        return self

    def transform(self, row):
        return [(v-m)/s for v, m, s in zip(row, self.means, self.scales)]

    def squared_differences(self, row):
        values = self.transform(row)
        return {label: [(v - c)**2 for v, c in zip(values, center)]
                for label, center in self.centers.items()}

    def predict(self, row):
        differences = self.squared_differences(row)
        return min(differences, key=lambda label: sum(differences[label]))

    def explain(self, row):
        """Describe the final fit's geometry, not a probability or causal effect."""
        differences = self.squared_differences(row)
        totals = {label: sum(parts) for label, parts in differences.items()}
        ranked = sorted(totals, key=totals.__getitem__)
        winner = ranked[0]
        runner_up = ranked[1] if len(ranked) > 1 else None
        gaps = self.transform(row)
        comparisons = []
        for i, feature in enumerate(FEATURES):
            center = self.centers[winner][i]
            comparisons.append({
                'feature': feature, 'current': row[i],
                'winning_centroid': center * self.scales[i] + self.means[i],
                'standardized_delta': gaps[i] - center,
                'squared_distance_contribution': differences[winner][i],
                'advantage_vs_runner_up': (differences[runner_up][i] - differences[winner][i]
                                           if runner_up is not None else None),
            })
        return {
            'metric': 'squared_euclidean_on_standardized_features',
            'closest': SCENARIOS[winner],
            'runner_up': SCENARIOS[runner_up] if runner_up is not None else None,
            'distance_margin': totals[runner_up] - totals[winner] if runner_up is not None else None,
            'centroid_distances': {SCENARIOS[label]: totals[label] for label in ranked},
            'unobserved_classes': [name for label, name in SCENARIOS.items() if label not in totals],
            'feature_comparison': comparisons,
        }


class MLPredictor:
    def predict(self, data, prediction_days=5, *, spread_bps=5, slippage_bps=5, fees_bps=1, adjustment='unknown'):
        """prediction_days is a legacy name; horizon is BAR COUNT, not calendar days."""
        horizon = prediction_days
        if not isinstance(horizon, int) or isinstance(horizon, bool) or not 1 <= horizon <= 30:
            raise ValueError('horizon must be an integer from 1 to 30 bars')
        costs = [float(x) for x in (spread_bps, slippage_bps, fees_bps)]
        if any(not math.isfinite(x) or x < 0 for x in costs):
            raise ValueError('Friction assumptions must be finite and nonnegative')
        rows = _records(data)
        features = stationary_features(rows)
        friction = (costs[0]+2*costs[1]+2*costs[2])/10000
        labels = label_rows(rows, features, horizon, friction)
        folds = []
        predictions, actuals, baselines = [], [], []
        for start in range(100, len(rows)-horizon-1, 20):
            test = [i for i in range(start, min(start+20, len(rows)-horizon-1)) if features[i] is not None]
            # Strict purge: every training label ends BEFORE the test feature timestamp.
            train = [i for i in range(start) if i+horizon+1 < start and labels[i] is not None]
            if len(train) < 60 or not test:
                continue
            model = _Centroids().fit([features[i] for i in train], [labels[i] for i in train])
            pred = [model.predict(features[i]) for i in test]
            truth = [labels[i] for i in test]
            train_classes = sorted({label for i in train if (label := labels[i]) is not None})
            majority = max(train_classes, key=lambda label: sum(labels[i] == label for i in train))
            predictions.extend(pred)
            actuals.extend(truth)
            baselines.extend([majority]*len(test))
            folds.append({'train_samples': len(train), 'train_last_feature_index': train[-1],
                          'train_last_label_end_index': train[-1]+horizon+1,
                          'test_first_index': test[0], 'test_last_index': test[-1],
                          'accuracy': mean(a == b for a, b in zip(pred, truth))})
        known = [i for i, label in enumerate(labels) if label is not None]
        scenario = explanation = None
        if len(known) >= 60 and features[-1] is not None:
            model = _Centroids().fit([features[i] for i in known], [labels[i] for i in known])
            explanation = model.explain(features[-1])
            scenario = explanation['closest']
        return {'schema_version': 1, 'model': 'deterministic_nearest_centroid_research_baseline',
                'timestamp': rows[-1]['Timestamp'], 'horizon_bars': horizon,
                'features': list(FEATURES), 'adjustment': adjustment,
                'label': 'next-open horizon return beyond trailing volatility * sqrt(horizon) plus round-trip friction',
                'friction': {'spread_bps_round_trip': costs[0], 'slippage_bps_per_side': costs[1],
                             'fees_bps_per_side': costs[2], 'round_trip_fraction': friction},
                'validation': {'method': 'expanding_walk_forward_with_purged_label_boundaries',
                               'folds': folds, 'test_samples': len(actuals),
                               'accuracy': mean(a == b for a, b in zip(predictions, actuals)) if actuals else None,
                               'majority_baseline_accuracy': mean(a == b for a, b in zip(baselines, actuals)) if actuals else None},
                'scenario': scenario, 'explainability': explanation,
                'confidence': 'uncalibrated_research_only' if scenario else 'insufficient_data',
                'invalidation': ['Stale/incomplete data or unknown corporate-action adjustments.',
                                 'Regime shift, liquidity deterioration, or costs exceeding assumptions.'],
                'limitations': ['No price targets, orders, expected profit, or calibrated probabilities.',
                               'Overlapping test labels are dependent; accuracy is not investment performance.',
                               'Features reduce scale dependence but stationarity is not proven.',
                               'No tuning on held-out folds; no survival-bias or point-in-time universe guarantee.',
                               'A frozen final holdout and external calibration remain required before reliance.']}

    def get_confidence_metrics(self, data):
        result = self.predict(data)
        return {'confidence': result['confidence'], 'validation': result['validation']}
