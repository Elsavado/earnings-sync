"""Models for the Shell and BP annual panel (corp/sources.py oil_majors).

Question: what is the company's net income in the next fiscal year?

Four methods on the same expanding-window backtest. To predict year Y+1 from year Y, only rows whose target year
is <= Y are used for training, so nothing from the future leaks in.
- persistence:   next = this year's net income (the naive benchmark)
- drift:         next = this year + the average year-on-year change seen in training
- ridge_level:   ridge regression of next-year net income on the fundamentals and Brent
- ridge_change:  ridge regression of the change in net income on fundamentals and macro series,
                 added back to this year's net income

Metrics: mean absolute error in USD millions, and the share of test points where a method beats persistence.
Output: a summary CSV and a backtest/forecast CSV, uploaded next to the panel.
"""
import io

import numpy as np
import pandas as pd

from . import sources

TARGET = 'target_next_year_net_income_usd'
LEVEL_FEATURES = ['brent_avg_usd', 'brent_change_pct', 'revenue_growth_pct', 'net_margin_pct', 'is_bp', 'net_income_usd']
CHANGE_FEATURES = ['brent_change_pct', 'brent_avg_usd', 'henry_hub_avg_usd', 'usd_broad_index_avg', 'us10y_avg_pct',
                   'net_margin_pct', 'is_bp', 'net_income_usd']
LAMBDA = 3.0


def _ridge(X, y, lam=LAMBDA):
    mu, sd = X.mean(axis=0), X.std(axis=0)
    sd[sd == 0] = 1.0
    Z = (X - mu) / sd
    ym = y.mean()
    beta = np.linalg.solve(Z.T @ Z + lam * np.eye(Z.shape[1]), Z.T @ (y - ym))
    return lambda Xn: ((Xn - mu) / sd) @ beta + ym


def _prepare(panel):
    p = panel.copy()
    cols = set(LEVEL_FEATURES + CHANGE_FEATURES + [TARGET])
    for c in cols:
        p[c] = pd.to_numeric(p[c], errors='coerce')
    for c in ['net_income_usd', TARGET]:
        p[c] = p[c] / 1e6  # USD millions
    return p


def _methods(train):
    """Each method fitted on the training rows: a function(rows) -> predicted next-year net income (USD m)."""
    delta = train[TARGET] - train.net_income_usd
    drift_step = delta.mean()
    lvl = _ridge(train[LEVEL_FEATURES].values, train[TARGET].values)
    chg = _ridge(train[CHANGE_FEATURES].values, delta.values)
    return {
        'persistence': lambda r: r.net_income_usd.values,
        'drift': lambda r: r.net_income_usd.values + drift_step,
        'ridge_level': lambda r: lvl(r[LEVEL_FEATURES].values.astype(float)),
        'ridge_change': lambda r: r.net_income_usd.values + chg(r[CHANGE_FEATURES].values.astype(float)),
    }


def run(panel_text, as_of):
    panel = _prepare(pd.read_csv(io.StringIO(panel_text)))
    complete = panel.dropna(subset=sorted(set(LEVEL_FEATURES + CHANGE_FEATURES + ['net_income_usd'])))  # 2015 has no growth
    train_all = complete[complete.split == 'train']
    forecast = complete[complete.split == 'forecast']

    bt = []
    for Y in sorted(train_all.fiscal_year.unique()):
        tr = train_all[train_all.fiscal_year <= Y - 1]
        te = train_all[train_all.fiscal_year == Y]
        if len(tr) < 4 or te.empty:
            continue
        for name, f in _methods(tr).items():
            preds = np.asarray(f(te), dtype=float)
            for (_, r), pr in zip(te.iterrows(), preds):
                bt.append({'method': name, 'company': r.company, 'year_known': int(Y),
                           'current_net_income': round(float(r.net_income_usd), 1),
                           'predicted_next_year': round(float(pr), 1),
                           'actual_next_year': round(float(r[TARGET]), 1)})
    bt = pd.DataFrame(bt)
    bt['abs_error_usd_m'] = (bt.predicted_next_year - bt.actual_next_year).abs()

    # A method "beats" persistence at a test point when its error there is smaller than persistence's error.
    pers = bt[bt.method == 'persistence'].set_index(['company', 'year_known']).abs_error_usd_m
    bt['beats_persistence'] = [
        np.nan if m == 'persistence' else float(e < pers.get((c, y), np.inf))
        for m, c, y, e in zip(bt.method, bt.company, bt.year_known, bt.abs_error_usd_m)]

    summary = bt.groupby('method').agg(backtest_points=('abs_error_usd_m', 'size'),
                                       mae_usd_m=('abs_error_usd_m', 'mean'),
                                       beats_persistence_pct=('beats_persistence', 'mean')).reset_index()
    summary['mae_usd_m'] = summary.mae_usd_m.round(1)
    summary['beats_persistence_pct'] = (summary.beats_persistence_pct * 100).round(1)
    summary = summary.sort_values('mae_usd_m').reset_index(drop=True)
    summary['note'] = ''
    summary.loc[summary.method == 'persistence', 'note'] = 'naive benchmark; beat rate not defined'

    # Forecast for the next fiscal year: every method refitted on all known targets.
    fc = []
    for name, f in _methods(train_all).items():
        preds = np.asarray(f(forecast), dtype=float)
        for (_, r), pr in zip(forecast.iterrows(), preds):
            fc.append({'method': name, 'company': r.company, 'year_known': int(r.fiscal_year),
                       'current_net_income': round(float(r.net_income_usd), 1),
                       'predicted_next_year': round(float(pr), 1), 'actual_next_year': ''})
    keep = ['method', 'company', 'year_known', 'current_net_income', 'predicted_next_year', 'actual_next_year']
    out = pd.concat([bt[keep], pd.DataFrame(fc)], ignore_index=True)
    return [
        sources.Item('Oil Majors Forecasting Dataset', f'Model comparison summary, Shell and BP, as of {as_of}',
                     f'oilmodel2:summary:{as_of}', summary.to_csv(index=False)),
        sources.Item('Oil Majors Forecasting Dataset', f'Model backtest and next-year forecast, Shell and BP, as of {as_of}',
                     f'oilmodel2:detail:{as_of}', out.to_csv(index=False)),
    ], summary, out
