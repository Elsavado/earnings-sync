"""Baseline model for the Shell and BP annual panel (corp/sources.py oil_majors).

Question: given the fiscal year's figures and the Brent price, what is the company's net income next fiscal year?

Models compared on an expanding-window backtest (no look-ahead: to predict year Y+1 from year Y, only rows whose
target year is <= Y are used for training):
- persistence: next year's net income = this year's net income (the naive benchmark)
- ridge: standardised features, closed-form ridge regression (lambda 1.0)

Metrics: mean absolute error in USD millions, and direction hit rate (did the model call up/down correctly).
Output: one summary CSV and one backtest/forecast CSV, uploaded next to the panel.
"""
import io

import numpy as np
import pandas as pd

from . import sources

FEATURES = ['brent_avg_usd', 'brent_change_pct', 'revenue_growth_pct', 'net_margin_pct', 'is_bp', 'net_income_usd']
TARGET = 'target_next_year_net_income_usd'
LAMBDA = 1.0


def _fit_ridge(X, y):
    mu, sd = X.mean(axis=0), X.std(axis=0)
    sd[sd == 0] = 1.0
    Z = (X - mu) / sd
    ym = y.mean()
    beta = np.linalg.solve(Z.T @ Z + LAMBDA * np.eye(Z.shape[1]), Z.T @ (y - ym))
    return lambda Xn: ((Xn - mu) / sd) @ beta + ym


def _prepare(panel):
    p = panel.copy()
    for c in FEATURES + [TARGET]:
        p[c] = pd.to_numeric(p[c], errors='coerce')
    p['net_income_usd'] = p['net_income_usd'] / 1e6  # USD millions, to keep the numbers readable
    p[TARGET] = p[TARGET] / 1e6
    return p


def run(panel_text, as_of):
    panel = _prepare(pd.read_csv(io.StringIO(panel_text)))
    rows = panel.dropna(subset=FEATURES)
    train = rows[rows.split == 'train']
    forecast = rows[rows.split == 'forecast']
    years = sorted(train.fiscal_year.unique())
    bt = []
    for Y in years:
        if Y - 1 < years[0] + 1:  # need at least a couple of training years before the first test
            continue
        tr = train[train.fiscal_year <= Y - 1]
        te = train[train.fiscal_year == Y]
        if tr.empty or te.empty:
            continue
        pred = _fit_ridge(tr[FEATURES].values, tr[TARGET].values)(te[FEATURES].values)
        for (_, r), pr in zip(te.iterrows(), pred):
            bt.append({'method': 'persistence', 'company': r.company, 'year_known': Y, 'predicted_next_year': r.net_income_usd,
                       'actual_next_year': r[TARGET], 'current_net_income': r.net_income_usd})
            bt.append({'method': 'ridge', 'company': r.company, 'year_known': Y, 'predicted_next_year': pr,
                       'actual_next_year': r[TARGET], 'current_net_income': r.net_income_usd})
    bt = pd.DataFrame(bt)
    bt['abs_error_usd_m'] = (bt.predicted_next_year - bt.actual_next_year).abs()
    bt['direction_hit'] = (np.sign(bt.predicted_next_year - bt.current_net_income) ==
                           np.sign(bt.actual_next_year - bt.current_net_income))
    bt['direction_hit'] = bt.direction_hit.astype(float)
    bt.loc[bt.method == 'persistence', 'direction_hit'] = np.nan  # it never predicts a change, so direction is not defined

    summary = []
    for m, g in bt.groupby('method'):
        summary.append({'method': m, 'backtest_points': len(g), 'mae_usd_m': round(g.abs_error_usd_m.mean(), 1),
                        'direction_hit_rate_pct': round(g.direction_hit.mean() * 100, 1)})
    summary = pd.DataFrame(summary)

    # Final ridge fit on every known target, then the next-year forecast from the latest year.
    model = _fit_ridge(train[FEATURES].values, train[TARGET].values)
    fc = []
    for _, r in forecast.iterrows():
        fc.append({'method': 'ridge_forecast', 'company': r.company, 'year_known': int(r.fiscal_year),
                   'predicted_next_year': round(float(model(r[FEATURES].values.astype(float)[None, :])[0]), 1),
                   'actual_next_year': '', 'current_net_income': r.net_income_usd})
    out = pd.concat([bt, pd.DataFrame(fc)], ignore_index=True)
    out['year_known'] = out['year_known'].astype(int)
    out_cols = ['method', 'company', 'year_known', 'current_net_income', 'predicted_next_year', 'actual_next_year']
    out = out[out_cols].round(1)
    summary_txt = summary.to_csv(index=False)
    detail_txt = out.to_csv(index=False)
    tag = f'as of {as_of}'
    return [
        sources.Item('Oil Majors Forecasting Dataset', f'Baseline model summary, Shell and BP, {tag}',
                     f'oilmodel:summary:{as_of}', summary_txt),
        sources.Item('Oil Majors Forecasting Dataset', f'Baseline model backtest and 2026 forecast, Shell and BP, {tag}',
                     f'oilmodel:detail:{as_of}', detail_txt),
    ], summary, out
