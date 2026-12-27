"""Deterministic read-only sleeve math, never orders or allocations across sleeves."""
import csv
import math
from collections import defaultdict
from datetime import date


def number(value, name, minimum=0):
    result = float(value)
    if not math.isfinite(result) or result < minimum:
        raise ValueError(f'{name} must be finite and >= {minimum}')
    return result


def portfolio_drift(path):
    groups = defaultdict(list)
    seen = set()
    with open(path, newline='', encoding='utf-8-sig') as handle:
        for row in csv.DictReader(handle):
            sleeve, ticker = row['sleeve'].strip(), row['ticker'].strip()
            if not sleeve or not ticker or (sleeve, ticker) in seen:
                raise ValueError('Require nonempty sleeve/ticker and one aggregated row per sleeve/ticker')
            seen.add((sleeve, ticker))
            as_of = date.fromisoformat(row['as_of'])
            if as_of > date.today():
                raise ValueError('Portfolio as_of cannot be in the future')
            value = number(row['market_value'], 'market_value')
            target = number(row['target_weight'], 'target_weight')
            if target > 1:
                raise ValueError('target_weight must be a fraction in [0,1]')
            groups[sleeve].append((ticker, value, target, as_of.isoformat()))
    if not groups:
        raise ValueError('Empty portfolio CSV')
    result = {}
    for sleeve, rows in groups.items():
        total = sum(r[1] for r in rows)
        if total <= 0 or not math.isclose(sum(r[2] for r in rows), 1, abs_tol=1e-6):
            raise ValueError('Each sleeve needs positive equity and targets summing to 1, including cash')
        if len({r[3] for r in rows}) != 1:
            raise ValueError('Each sleeve requires one consistent as_of date')
        result[sleeve] = {'as_of': rows[0][3], 'equity': total, 'positions': [
            {'ticker': t, 'weight': v/total, 'target_weight': w, 'drift_percentage_points': 100*(v/total-w)}
            for t, v, w, _ in rows]}
    return result


def position_size(*, sleeve, sleeve_equity, risk_fraction, entry, stop,
                  available_cash, existing_risk, spread_bps, slippage_bps, fee_per_share, lot_size=1):
    """Long-only cash-equity hypothetical. Existing risk consumes the same sleeve budget.

    Spread is full round-trip spread; slippage/fees are per side. No leverage.
    """
    if not sleeve.strip():
        raise ValueError('An explicit sleeve is required')
    vals = {k: number(v, k) for k, v in locals().copy().items() if k not in ('sleeve',)}
    if not 0 < vals['risk_fraction'] <= 1 or not 0 < vals['stop'] < vals['entry']:
        raise ValueError('Require 0 < risk_fraction <= 1 and 0 < stop < entry')
    if vals['lot_size'] < 1 or not vals['lot_size'].is_integer():
        raise ValueError('lot_size must be a positive integer')
    if vals['available_cash'] > vals['sleeve_equity']:
        raise ValueError('Cash cannot exceed this sleeve equity')
    budget = max(0, vals['sleeve_equity']*vals['risk_fraction']-vals['existing_risk'])
    friction = vals['entry']*(vals['spread_bps']+2*vals['slippage_bps'])/10000+2*vals['fee_per_share']
    per_share = vals['entry']-vals['stop']+friction
    cash_per_share = vals['entry']*(1+(vals['spread_bps']/2+vals['slippage_bps'])/10000)+vals['fee_per_share']
    lots = math.floor(min(budget/per_share, vals['available_cash']/cash_per_share)/vals['lot_size'])
    shares = int(lots*vals['lot_size'])
    return {'sleeve': sleeve, 'hypothetical_shares': shares, 'remaining_risk_budget': budget,
            'risk_per_share_including_friction': per_share, 'modeled_loss': shares*per_share,
            'assumptions': vals, 'warning': 'Not an order. Gaps and liquidity can cause losses beyond this estimate; correlation is not modeled.'}
