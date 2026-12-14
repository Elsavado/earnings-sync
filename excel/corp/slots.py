"""Public sample files for the vendor sample-file checklist, one folder per listed item.

Layout on joseph's Drive:  CORP/Vendor Sample Files/<task>/<slot>/<file>
plus an INDEX.csv at the top listing every slot, its status and its sources.

Rules:
- public sources only, each download checked (HTTP 200, file signature matches the extension, not a web page)
- a URL is stored once: a later slot that needs the same file gets a pointer note instead of a second copy
- a slot with no verified public source gets a note saying so (nothing is invented)
- slots whose data is already in CORP point to that folder
- every file keeps its source and retrieval date in its name
"""
import csv
import io
import os
import re
import time
from datetime import date

import requests

UA = os.environ.get('SEC_USER_AGENT') or 'irt-corp-collector/1.0 (contact via repo owner)'
ROOT = 'Vendor Sample Files'
APP = 'irt-corp-vendor-samples'
MAX_BYTES = 150 * 1024 * 1024
TODAY = date.today().isoformat()

MIME = {'md': 'text/markdown', 'csv': 'text/csv', 'json': 'application/json', 'xls': 'application/vnd.ms-excel',
        'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'zip': 'application/zip',
        'html': 'text/html', 'txt': 'text/plain', 'pdf': 'application/pdf'}
SIGNATURE = {'xls': (b'\xd0\xcf\x11\xe0', b'PK'), 'xlsx': (b'PK',), 'zip': (b'PK',), 'pdf': (b'%PDF',)}

FRED = 'FRED (St. Louis Fed), public series download'
CENSUS = 'US Census Bureau, public'
FRB = 'Federal Reserve Board, public'
UCI = 'UCI Machine Learning Repository, CC BY 4.0'
WB = 'World Bank, open data'
FDIC = 'FDIC BankFind API, public'
FR = 'Federal Register API, public'


def fred(sid, name):
    return (f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}', f'FRED {sid} - {name}', 'csv', FRED)


# slot -> verified public files, or None
SOURCES = {
    'Dated yield, swap, futures, FX or option series': [fred('DGS2', '2-year Treasury'), fred('DGS10', '10-year Treasury'),
                                                       fred('DEXUSEU', 'USD per EUR'), fred('DTWEXBGS', 'broad dollar index')],
    'Scenario price paths (e.g. NGFS)': None,
    'Company emissions and financials table': None,
    'Carbon price table': None,
    'Market and sector time series': [fred('INDPRO', 'industrial production'), fred('RSAFS', 'retail sales')],
    'Consensus survey exports': None,
    'Financial statement': None,
    'Sales performance report': [('https://www.census.gov/retail/mrts/www/mrtssales92-present.xls',
                                  'Census monthly retail trade sales 1992-present', 'xls', CENSUS)],
    'Household survey microdata with weights': [('https://www.federalreserve.gov/econres/files/scf2022s.zip',
                                                 'Survey of Consumer Finances 2022 summary extract', 'zip', FRB)],
    'Questionnaire notes': None,
    'Income-band table': None,
    'Card or deposit transactions with merchant category codes': None,
    'Loan or borrower extract with predicted and observed defaults': [
        ('https://archive.ics.uci.edu/static/public/350/default+of+credit+card+clients.zip',
         'Default of credit card clients (observed defaults, no model predictions)', 'zip', UCI)],
    'Macro scenario paths': [fred('UNRATE', 'unemployment rate'), fred('FEDFUNDS', 'fed funds rate'),
                             fred('CPIAUCSL', 'CPI')],
    'Training dataset (macro or micro panel) with target': None,
    'Public release tables (BLS, BEA, Census, Treasury, Fed) with release date': [fred('CPIAUCSL', 'CPI'),
                                                                               fred('PAYEMS', 'nonfarm payrolls')],
    'Inflation, output gap, policy rate and yield curve series': [fred('CPILFESL', 'core CPI'),
                                                                   fred('GDPPOT', 'potential GDP'),
                                                                   fred('FEDFUNDS', 'fed funds rate'),
                                                                   fred('T10Y3M', '10y minus 3m spread')],
    'Target and driver series history': [fred('CPIAUCSL', 'CPI'), fred('UNRATE', 'unemployment rate'),
                                         fred('GDPC1', 'real GDP')],
    'Quarterly bank report data (Call Report/FR Y-9C style)': [
        ('https://banks.data.fdic.gov/api/financials?filters=REPDTE%3A%2220241231%22&fields=CERT%2CNAME%2CASSET%2CDEP'
         '&limit=500&format=csv', 'FDIC bank financials 2024-12-31 (500 banks)', 'csv', FDIC)],
    'Bank structure data': [('https://banks.data.fdic.gov/api/institutions?filters=ACTIVE%3A1&fields=CERT%2CNAME%2CCITY%2CSTALP%2CASSET'
                             '&limit=1000&format=csv', 'FDIC active institutions', 'csv', FDIC)],
    'Market spread series': [fred('BAMLH0A0HYM2', 'high-yield OAS'), fred('BAA10Y', 'Baa spread 10y')],
    'Prior vintage of the indicator download': [('https://www.worldbank.org/content/dam/sites/govindicators/doc/wgidataset.xlsx',
                                                 'World Bank Worldwide Governance Indicators dataset', 'xlsx', WB)],
    'Country macro data (national accounts, CPI, trade, budget, FX)': [fred('GDPC1', 'real GDP'), fred('CPIAUCSL', 'CPI'),
                                                                        fred('BOPGSTB', 'trade balance')],
    'Central bank statements': [('https://www.federalreserve.gov/newsevents/pressreleases/monetary20241218a.htm',
                                 'FOMC statement 2024-12-18', 'html', FRB)],
    'Technology cost assumptions and fuel prices': [fred('DHHNGSP', 'Henry Hub gas'), fred('DCOILWTICO', 'WTI oil'),
                                                    ('https://thedocs.worldbank.org/en/doc/18675f1d1639c7a34d463f59263ba0a2-0050012025/related/CMO-Historical-Data-Monthly.xlsx',
                                                     'World Bank Pink Sheet commodity prices, monthly', 'xlsx', WB)],
    'Proposed rule or bill text': [('https://www.federalregister.gov/api/v1/documents.json?conditions[type][]=PRORULE&per_page=100&order=newest',
                                    'Federal Register proposed rules, latest 100 (metadata and links)', 'json', FR)],
    'Market prices, dividends, betas and analyst growth': None,
    'Yield series': [fred('DGS30', '30-year Treasury'), fred('BAA10Y', 'Baa spread 10y')],
    'Quarterly credit-portfolio history spanning a downturn': [fred('CORCCACBS', 'credit card charge-off rate, quarterly')],
    'Daily VaR and P&L export': None,
    'Respondent-level answers with age, sex, region, education': None,
}

# slots whose data is already in CORP (pointer, not a second copy)
POINTERS = {
    'Company filings and financial statement exports': 'CORP/Company Financials (SEC XBRL): XBRL facts for 88 listed US companies, from SEC EDGAR.',
    'Financial statement': 'CORP/Company Financials (SEC XBRL): see the company files there.',
    'Borrower financial statements': 'Public-company statements are in CORP/Company Financials (SEC XBRL). No borrower files are public.',
    'Training dataset (macro or micro panel) with target': 'CORP/Oil Majors Forecasting Dataset: Shell and BP annual panel with a next-year net income target.',
    'Prior forecast or model output': 'No public forecast file was verified. Model output for the Shell and BP panel is in CORP/Oil Majors Forecasting Dataset.',
    'Capital structure from the filed application': 'CORP/Company Financials (SEC XBRL): balance-sheet and equity facts for listed companies.',
    'Proxy-group market data': 'CORP/Company Financials (SEC XBRL): balance-sheet and equity facts for listed companies.',
    'House forecast sheet and consensus export': 'No public house forecast exists. Use the Survey of Professional Forecasters, which was not verified here.',
    'Archived forecasts by round and horizon': 'No archived forecast file was verified. Actual values for comparison are in CORP/Vendor Sample Files (FRED series).',
    'Realized actuals, first-published and revised': 'FRED series in the Dated yield and Macro folders. First-published vintages need FRED ALFRED, which was not verified.',
    'Team\'s own sales or shipment history': 'Census monthly retail sales is in CORP/Vendor Sample Files/Sales performance report.',
    'Respondent demographic / segment attributes': 'No public microdata file with these fields was verified.',
    'Related economic or market context data (e.g. official statistics)': 'FRED series in the Market and sector time series folder.',
    'Survey response data (respondent-level raw responses or exported results)': 'Use the Household survey microdata slot: Survey of Consumer Finances 2022 summary extract.',
    'Respondent-level answers with age, sex, region, education': 'Not verified: the NHANES microdata link did not return data.',
    'Design strata': 'Not verified: the design variables for the Survey of Consumer Finances are in its codebook, not separately downloaded.',
    'Prior-quarter indicator table': 'FDIC Quarterly Banking Profile tables were not verified as direct downloads.',
    'Macro series used in the scenarios': 'FRED series in the Macro scenario paths folder.',
    'Naive benchmark forecast series': 'Compute from the FRED series in the Target and driver series folder (last value carried forward). Not stored separately.',
    'Yield series': 'FRED series in the Dated yield folder.',
    'Market prices, dividends, betas and analyst growth': 'Market prices: FRED series in the Market and sector time series folder. Betas and analyst growth are not public here.',
    'Public release tables (BLS, BEA, Census, Treasury, Fed) with release date': 'FRED series (BLS CPI and payrolls) in this folder. BLS and BEA direct downloads were blocked or not verified.',
    'Macro series used in the scenarios': 'FRED series in the Macro scenario paths folder.',
}

NOTE_NONE = 'No public equivalent verified for this item. It is internal to a firm or a deal, so no file was stored.'
NOTE_SUPP = 'Supplementary file slot. No separate public supplementary file was verified for this task.'

TASKS = [
    ('Analyze Market / trading / fixed-income analysis', ['Dated yield, swap, futures, FX or option series', 'House view or model output sheet', "Desk lead's request", 'Supplementary files']),
    ('Analyze ESG / sustainability economics analysis', ['Company emissions and financials table', 'Scenario price paths (e.g. NGFS)', 'Carbon price table', 'Supplementary files']),
    ('Compose Investment / sector research note', ['Market and sector time series', 'Company filings and financial statement exports', 'Consensus survey exports', 'Prior notes from the same shop', 'Supplementary files']),
    ('Conduct Due diligence / transaction analysis', ['Financial statement', 'Sales performance report', 'Supplementary files']),
    ('Compose Credit decision memorandum', ['Borrower financial statements', 'Credit application and term sheet', 'Credit bureau or internal risk rating reports', 'Collateral and appraisal documents', 'Lender credit policy', 'Approved credit memo', 'Supplementary files']),
    ('Analyze Consumer / household behavior analysis', ['Household survey microdata with weights', 'Questionnaire notes', 'Card or deposit transactions with merchant category codes', 'Income-band table', 'Supplementary files']),
    ('Analyze Credit / portfolio risk analysis', ['Loan or borrower extract with predicted and observed defaults', 'Term sheets and policy notes', 'Macro scenario paths', 'Supplementary files']),
    ('Build Machine-learning predictive model', ['Training dataset (macro or micro panel) with target', 'Prior forecast or model output', 'Supplementary files']),
    ('Compose Economic commentary / newsletter / blog', ['Public release tables (BLS, BEA, Census, Treasury, Fed) with release date', 'House forecast sheet and consensus export', 'House style guide', 'Supplementary files']),
    ('Conduct Monetary / central bank policy analysis', ['Inflation, output gap, policy rate and yield curve series', 'Supplementary files']),
    ('Conduct Scenario & sensitivity analysis', ['Planning workbook with assumption sheets and three-case outputs', 'Monthly internal metrics (P&L, balance sheet)', 'Macro series used in the scenarios', 'Supplementary files']),
    ('Forecast Time-series / macro / sector forecasting model', ['Target and driver series history', "Team's own sales or shipment history", 'Prior forecast table', 'Assumptions sheet', 'Supplementary files']),
    ('Analyze Financial stability / banking sector analysis', ['Quarterly bank report data (Call Report/FR Y-9C style)', 'Bank structure data', 'Prior-quarter indicator table', 'Market spread series', 'Supplementary files']),
    ('Compose Technical methodology note / model documentation', ['Supplementary files']),
    ('Conduct Country / sovereign risk assessment', ['Closed country scorecards', 'Committee memos', 'Prior vintage of the indicator download', 'Scorecard methodology', 'Supplementary files']),
    ('Conduct Macroeconomic analysis / country report', ['Country macro data (national accounts, CPI, trade, budget, FX)', "Last year's country report", 'Central bank statements', 'Supplementary files']),
    ('Compose Economic outlook / forecast report', ['Supplementary files']),
    ('Evaluate Forecast backtesting / evaluation report', ['Archived forecasts by round and horizon', 'Realized actuals, first-published and revised', 'Naive benchmark forecast series', 'Supplementary files']),
    ('Design Experiment / RCT & pre-analysis plan', ['Baseline and endline data files', 'Pre-analysis plan', 'Power calculation memo', 'Randomization description', 'A/B test logs', 'Supplementary files']),
    ('Evaluate Cost-benefit analysis', ['Grant budgets', 'Ledger exports', 'Effectiveness estimates', 'Supplementary files']),
    ('Evaluate Program / policy impact evaluation report', ['Endline dataset with treatment assignment, cluster ids and baseline outcomes', 'Evaluation plan', 'Client report template', 'Supplementary files']),
    ('Analyze Health economics analysis', ['Model inputs (survival, transitions, utilities, unit costs)', 'Analysis plan', 'Patient-level trial extract', 'Supplementary files']),
    ('Design Survey instrument & fielding', ['Prior questionnaire and codebook', 'Respondent-level answers with age, sex, region, education', 'Prior-wave response rates', 'Design strata', 'Supplementary files']),
    ('Analyze Experiment / RCT results', ['Experiment dataset with treatment assignment and outcomes', 'Pre-analysis plan', 'Randomization and sampling description', 'Results report', 'Supplementary files']),
    ('Analyze Survey results', ['Survey response data (respondent-level raw responses or exported results)', 'Survey questionnaire / instrument (questions, answer options, codebook)', 'Survey methodology / sampling and weighting notes (target population, sample frame, response rate, weights)', 'Respondent demographic / segment attributes', 'Prior survey waves or benchmark results', 'Analysis brief / research questions from the requester', 'Related economic or market context data (e.g. official statistics)', 'Supplementary files']),
    ('Analyze Energy / environmental economics analysis', ['Technology cost assumptions and fuel prices', 'Auction results and allowance holdings', 'Emissions and generation series', 'Supplementary files']),
    ('Compose Regulatory filing / comment / testimony', ['Proposed rule or bill text', 'Docket spreadsheets and agency impact analysis', 'Client or member cost data', 'Past filed comments', 'Supplementary files']),
    ('Estimate Cost of capital / WACC analysis', ['Closed-case workpapers', 'Market prices, dividends, betas and analyst growth', 'Capital structure from the filed application', 'Yield series', 'Supplementary files']),
    ('Prepare Utility rate case / rate study', ['Test-year trial balance by account', 'Plant, depreciation and tax schedules', 'Load research peaks and billing determinants', 'Budget, debt schedule and capital plan', 'Proxy-group market data', 'Supplementary files']),
    ('Build Monte Carlo / risk simulation model', ['Appraisal or risk workbook with risk list and ranges', 'Daily VaR and P&L export', 'Quarterly credit-portfolio history spanning a downturn', 'Supplementary files']),
]


def _short(name):
    return _clean(name)[:30].strip(" .")  # local dry-run paths only (Windows path limit)


def _clean(name):
    return re.sub(r'\s+', ' ', re.sub(r'[\\/:*?"<>|\x00-\x1f]', ' ', name)).strip()[:150]


def _valid(data, ext):
    if not data:
        return False
    if ext in SIGNATURE:
        return any(data.startswith(sig) for sig in SIGNATURE[ext])
    if ext == 'json' and (len(data) < 200 or b'"count":0' in data):
        return False  # an API that answers with an error or an empty result is not a file
    if ext in ('csv', 'txt', 'json'):
        return b'<html' not in data[:300].lower()
    return True


def _fetch(url, tries=4):
    last = None
    for attempt in range(tries):
        try:
            r = requests.get(url, headers={'User-Agent': UA}, timeout=120, stream=True)
            if r.status_code != 200:
                raise RuntimeError(f'HTTP {r.status_code}')
            buf = io.BytesIO()
            for chunk in r.iter_content(1 << 20):
                buf.write(chunk)
                if buf.tell() > MAX_BYTES:
                    raise RuntimeError('larger than the size cap')
            return buf.getvalue()
        except requests.RequestException as err:  # connection resets: FRED and others throttle bursts
            last = err
            time.sleep(10 * (attempt + 1))
    raise RuntimeError(f'connection failed after {tries} tries: {last}')


def _note(lines):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(['item', 'status'])
    for a, b in lines:
        w.writerow([a, b])
    return buf.getvalue().encode('utf-8')


class _Uploader:
    """Drive folders and files under CORP/Vendor Sample Files, created as needed."""

    def __init__(self):
        from googleapiclient.discovery import build
        from models.store import credentials
        self.drive = build('drive', 'v3', credentials=credentials(), cache_discovery=False)
        self.cache = {}
        self.done = self._done_keys()
        corp = self._folder('root', 'CORP')
        self.root = self._folder(corp, ROOT)

    def _done_keys(self):
        keys, token = set(), None
        while True:
            r = self.drive.files().list(q=f"appProperties has {{ key='xmApp' and value='{APP}' }} and trashed = false",
                                        fields='nextPageToken, files(appProperties)', pageSize=1000,
                                        pageToken=token).execute()
            keys.update(f.get('appProperties', {}).get('xmKey') for f in r.get('files', []))
            token = r.get('nextPageToken')
            if not token:
                keys.discard(None)
                return keys

    def _folder(self, parent, name):
        key = (parent, name)
        if key not in self.cache:
            q = f"name = '{name.replace(chr(39), chr(92) + chr(39))}' and mimeType = 'application/vnd.google-apps.folder' and '{parent}' in parents and trashed = false"
            found = self.drive.files().list(q=q, fields='files(id)', pageSize=5, orderBy='createdTime').execute()['files']
            if found:
                self.cache[key] = found[0]['id']
            else:
                self.cache[key] = self.drive.files().create(
                    body={'name': name, 'mimeType': 'application/vnd.google-apps.folder', 'parents': [parent]},
                    fields='id').execute()['id']
        return self.cache[key]

    def path(self, parts):
        parent = self.root
        for p in parts:
            parent = self._folder(parent, _clean(p))
        return parent

    def upload(self, folder_id, name, data, ext, key):
        if key in self.done:
            return 'already uploaded'
        from googleapiclient.http import MediaIoBaseUpload
        body = {'name': name, 'parents': [folder_id], 'appProperties': {'xmApp': APP, 'xmKey': key[:110]}}
        media = MediaIoBaseUpload(io.BytesIO(data), mimetype=MIME[ext], resumable=False)
        self.drive.files().create(body=body, media_body=media, fields='id').execute()
        self.done.add(key)
        return 'uploaded'


def _one(task, slot, dry, out_dir, up, seen, log):
    """Store the files of one slot (or its pointer or note) and return its index row."""
    files = SOURCES.get(slot)
    results = []
    if files:
        for url, name, ext, source in files:
            fname = f'{_clean(name)} - retrieved {TODAY}.{ext}'
            where = '/'.join([ROOT, task, slot])
            if url in seen:
                results.append(f'duplicate of {seen[url]}: not stored twice')
                continue
            try:
                data = _fetch(url)
                if not _valid(data, ext):
                    raise RuntimeError('downloaded content is not the expected file type')
            except Exception as err:
                results.append(f'FAILED {name}: {err}')
                log(results[-1][:160])
                continue
            seen[url] = where
            if dry:
                p = os.path.join(out_dir, *[_short(x) for x in [ROOT, task, slot]], fname[:60])
                os.makedirs(os.path.dirname(p), exist_ok=True)
                open(p, 'wb').write(data)
                results.append(f'stored: {name} ({source})')
            else:
                status = up.upload(up.path([task, slot]), fname, data, ext, key=f'{url}|{task}|{slot}')
                results.append(f'{status}: {name} ({source}, {url})')
            log(results[-1][:160])
    elif slot in POINTERS:
        results.append('pointer: ' + POINTERS[slot])
    else:
        # no public source: a synthetic stand-in, labelled SYNTHETIC in its name and banner (see synthetic.py)
        from . import synthetic
        results.append(NOTE_SUPP if slot.startswith('Supplementary') else NOTE_NONE)
        fname, ext, data = synthetic.make(task, slot)
        if dry:
            p = os.path.join(out_dir, *[_short(x) for x in [ROOT, task, slot]], fname[:60])
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, 'wb').write(data)
            results.append(f'stored synthetic stand-in: {fname}')
        else:
            status = up.upload(up.path([task, slot]), fname, data, ext, key=f'synth|{task}|{slot}')
            results.append(f'{status}: synthetic stand-in {fname} (invented, not a real record)')
    rows = [(r, '') for r in results]
    if dry:
        p = os.path.join(out_dir, *[_short(x) for x in [ROOT, task, slot]], 'SOURCES.csv')
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(_note(rows))
    else:
        up.upload(up.path([task, slot]), 'SOURCES.csv', _note(rows), 'csv', key=f'note|{task}|{slot}')
    stored = any(r.startswith(('stored', 'uploaded', 'already')) for r in results)
    return (task, slot, 'files stored' if stored else 'no file (see SOURCES.csv)', ' | '.join(r[:120] for r in results))


def _write_index(index, dry, out_dir, up):
    buf = io.StringIO()
    cw = csv.writer(buf)
    cw.writerow(['task', 'slot', 'status', 'detail'])
    cw.writerows(index)
    data = buf.getvalue().encode('utf-8')
    if dry:
        p = os.path.join(out_dir, ROOT, 'INDEX.csv')
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(data)
    else:
        up.upload(up.root, 'INDEX.csv', data, 'csv', key=f'index|{TODAY}')


def run(dry=False, out_dir='samples/corp/vendor', budget_s=3000, log=print):
    start = time.time()
    up = None if dry else _Uploader()
    seen = {}  # url -> where its first copy went
    index = []
    try:
        for task, slots in TASKS:
            for slot in slots:
                if time.time() - start > budget_s:
                    log('budget reached')
                    return index
                try:
                    index.append(_one(task, slot, dry, out_dir, up, seen, log))
                except Exception as err:  # one bad slot must not stop the rest
                    index.append((task, slot, 'error', str(err)[:200]))
                    log(f'slot error {slot}: {err}')
    finally:
        _write_index(index, dry, out_dir, up)
    return index
