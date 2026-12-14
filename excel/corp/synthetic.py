"""Synthetic stand-in files for the slots that have no public source (vendor sample-file checklist).

Every file is invented: fictional entities, names and figures, generated from a fixed seed so reruns give the same
file. Each file starts with a SYNTHETIC banner (CSV: first comment-style row; text: first line) and its name starts
with "SYNTHETIC". Nothing here is a real record, and nothing is labelled as one.

Tabular slots become CSV with the columns that the slot's task would use; document slots become Markdown with the
section headings such a document would normally have.
"""
import csv
import hashlib
import io
import random
from datetime import date

BANNER = ('SYNTHETIC - generated for format testing. Names, entities and figures are invented; this is not a real '
          'record of any person, firm or transaction.')

TEXT_WORDS = ('memo', 'policy', 'plan', 'description', 'brief', 'template', 'notes', 'request', 'comment', 'style',
              'methodology', 'terms', 'workpaper', 'report', 'statement', 'review', 'application', 'opinion',
              'questionnaire', 'codebook', 'instrument', 'randomization', 'scorecard', 'committee', 'readme')
TEXT_OUTLINES = {
    'memo': ['Purpose', 'Background', 'Analysis', 'Findings', 'Recommendation'],
    'policy': ['Scope', 'Criteria and thresholds', 'Exceptions', 'Review and approval'],
    'plan': ['Objectives', 'Design', 'Outcomes and measures', 'Timeline', 'Risks'],
    'brief': ['Research questions', 'Scope and data', 'Expected outputs', 'Deadline'],
    'notes': ['Date and attendees', 'Discussion', 'Decisions', 'Actions'],
    'generic': ['Summary', 'Details', 'Next steps'],
}


def _seed(task, slot):
    return int(hashlib.sha256(f'{task}|{slot}'.encode()).hexdigest()[:12], 16)


def _csv(rows, header):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([f'# {BANNER}'])
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue().encode('utf-8')


def _csv_kind(slot):
    s = slot.lower()
    if 'trial balance' in s:
        return 'trial_balance'
    if 'transaction' in s:
        return 'transactions'
    if 'income' in s and 'band' in s:
        return 'income'
    if 'response rate' in s:
        return 'timeseries'
    if 'survey' in s or 'respondent' in s:
        return 'survey'
    if any(k in s for k in ('trial', 'experiment', 'endline', 'baseline', 'a/b test')):
        return 'trial'
    if any(k in s for k in ('ledger', 'budget', 'grant', 'cost')):
        return 'ledger'
    if 'plant' in s or 'depreciation' in s:
        return 'assets'
    if 'load' in s and 'billing' in s:
        return 'load'
    if any(k in s for k in ('loan', 'borrower', 'default', 'credit-portfolio')):
        return 'loans'
    if any(k in s for k in ('patient', 'survival', 'model inputs')):
        return 'patients'
    if 'bank' in s:
        return 'banks'
    return 'timeseries'


def _rows(kind, rnd):
    if kind == 'transactions':
        mcc = [('5411', 'Grocery stores'), ('5812', 'Restaurants'), ('5541', 'Fuel'), ('5912', 'Pharmacies'),
               ('4814', 'Telecom'), ('5732', 'Electronics'), ('7011', 'Lodging')]
        return ['date', 'synthetic_account_id', 'merchant_category_code', 'merchant_category', 'amount_usd', 'channel'], [
            (f'2025-{rnd.randint(1, 12):02d}-{rnd.randint(1, 28):02d}', f'ACC{rnd.randint(1, 300):04d}', c, n,
             round(rnd.uniform(3, 480), 2), rnd.choice(['card', 'mobile', 'online'])) for c, n in
            (rnd.choice(mcc) for _ in range(500))]
    if kind == 'income':
        bands = ['under 15k', '15k-25k', '25k-35k', '35k-50k', '50k-75k', '75k-100k', '100k-150k', '150k-200k', '200k+']
        return ['income_band', 'households', 'share_pct', 'mean_income_usd'], [
            (b, rnd.randint(50, 900), round(rnd.uniform(3, 20), 1), rnd.randint(8000, 320000)) for b in bands]
    if kind == 'survey':
        return ['respondent_id', 'age', 'sex', 'region', 'education', 'survey_weight', 'q1_satisfaction_1to5',
                'q2_expected_inflation_pct', 'q3_spend_change'], [
            (f'R{i:04d}', rnd.randint(18, 85), rnd.choice(['F', 'M']), rnd.choice(['North', 'South', 'East', 'West']),
             rnd.choice(['high school', 'some college', 'bachelor', 'graduate']), round(rnd.uniform(0.4, 2.5), 3),
             rnd.randint(1, 5), round(rnd.uniform(0, 8), 1), rnd.choice([-1, 0, 1])) for i in range(1000)]
    if kind == 'trial':
        return ['participant_id', 'cluster_id', 'arm', 'baseline_outcome', 'endline_outcome'], [
            (f'P{i:05d}', f'C{rnd.randint(1, 60):02d}', rnd.choice(['control', 'treatment']),
             round(rnd.gauss(50, 10), 2), round(rnd.gauss(52, 11), 2)) for i in range(1500)]
    if kind == 'trial_balance':
        return ['account_code', 'account_name', 'debit_usd', 'credit_usd'], [
            (f'{1000 + 10 * i}', f'Synthetic account {i + 1}', round(rnd.uniform(0, 5e6), 0) if i % 2 else 0,
             round(rnd.uniform(0, 5e6), 0) if i % 2 == 0 else 0) for i in range(40)]
    if kind == 'ledger':
        lines = ['Staff', 'Materials', 'Travel', 'Equipment', 'Services', 'Overheads']
        return ['period', 'line_item', 'budget_usd', 'actual_usd', 'variance_usd'], [
            (f'2025-{m:02d}', ln, (b := rnd.randint(5000, 90000)), (a := round(b * rnd.uniform(0.85, 1.15))), a - b)
            for m in range(1, 13) for ln in lines]
    if kind == 'assets':
        return ['asset_class', 'vintage_year', 'cost_usd', 'accumulated_depreciation_usd', 'tax_life_years'], [
            (rnd.choice(['Buildings', 'Machinery', 'Vehicles', 'Software', 'Land improvements']), 1990 + i,
             (c := rnd.randint(20000, 9000000)), round(c * rnd.uniform(0.1, 0.9)), rnd.choice([5, 7, 15, 39]))
            for i in range(30)]
    if kind == 'load':
        return ['hour', 'day_type', 'peak_mw', 'billing_determinant_kw'], [
            (h, d, round(rnd.uniform(200, 900) * (1 + 0.4 * (17 <= h <= 21)), 1), rnd.randint(500, 9000))
            for d in ['weekday', 'weekend'] for h in range(24) for _ in range(15)]
    if kind == 'loans':
        return ['loan_id', 'origination_year', 'fico', 'dti_pct', 'ltv_pct', 'default_12m', 'predicted_pd'], [
            (f'L{i:05d}', rnd.randint(2010, 2024), rnd.randint(580, 820), round(rnd.uniform(10, 55), 1),
             round(rnd.uniform(50, 110), 1), int(rnd.random() < 0.06), round(rnd.uniform(0.01, 0.2), 4))
            for i in range(800)]
    if kind == 'patients':
        return ['patient_id', 'age', 'arm', 'survival_months', 'event'], [
            (f'PT{i:04d}', rnd.randint(40, 85), rnd.choice(['standard', 'new']), round(rnd.expovariate(1 / 30), 1),
             int(rnd.random() < 0.6)) for i in range(500)]
    if kind == 'banks':
        qs = [f'{y}Q{q}' for y in range(2023, 2026) for q in range(1, 5)]
        return ['bank_id', 'quarter', 'total_assets_usd_m', 'tier1_ratio_pct', 'npl_ratio_pct'], [
            (f'B{b:03d}', q, rnd.randint(500, 900000), round(rnd.uniform(8, 16), 2), round(rnd.uniform(0.2, 4), 2))
            for b in range(1, 101) for q in qs]
    # time series
    qs = [f'{y}Q{q}' for y in range(2015, 2026) for q in range(1, 5)]
    base = rnd.uniform(50, 500)
    rows = []
    for q in qs:
        base *= 1 + rnd.uniform(-0.01, 0.02)
        rows.append((q, round(base, 2), round(base * rnd.uniform(0.85, 0.95), 2), round(base * rnd.uniform(1.05, 1.15), 2)))
    return ['period', 'base_case', 'downside_case', 'upside_case'], rows


def _text_kind(slot):
    s = slot.lower()
    for k, outline in (('memo', 'memo'), ('policy', 'policy'), ('terms', 'policy'), ('plan', 'plan'),
                       ('brief', 'brief'), ('request', 'brief'), ('notes', 'notes'), ('readme', 'generic')):
        if k in s:
            return outline
    return 'generic'


def _md(task, slot, rnd):
    outline = TEXT_OUTLINES[_text_kind(slot)]
    lines = [f'# {slot}', '', f'> {BANNER}', '', f'Task: {task}', f'Document date: {date(2025, rnd.randint(1, 12), 1).isoformat()}',
             'Organisation: Synthetic Entity ' + str(rnd.randint(100, 999)), '']
    for h in outline:
        lines += [f'## {h}', '']
        for _ in range(rnd.randint(2, 4)):
            lines.append(f'Synthetic note {rnd.randint(1, 999)}: figures and names in this section are invented for '
                         f'testing, with {rnd.randint(2, 40)} items and a target of {rnd.randint(1, 15)} percent.')
            lines.append('')
    return '\n'.join(lines).encode('utf-8')


def make(task, slot):
    """Return (file name, extension, bytes) for a slot with no public source."""
    rnd = random.Random(_seed(task, slot))
    s = slot.lower()
    if s.startswith('supplementary'):
        return ('SYNTHETIC README - supplementary files.md', 'md',
                _md(task, 'README', rnd))
    if any(k in s for k in TEXT_WORDS):
        name = f'SYNTHETIC - {slot}.md'
        return name, 'md', _md(task, slot, rnd)
    header, rows = _rows(_csv_kind(slot), rnd)
    return f'SYNTHETIC - {slot}.csv', 'csv', _csv(rows, header)
