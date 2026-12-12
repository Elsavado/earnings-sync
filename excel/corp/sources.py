"""Public economic and financial data for the CORP collection (joseph@irtranscripts.com, folder "CORP").

Every source is official or open data, fetched as-is and written as CSV. Nothing here is a document, so the
Financial Documents collection (CIMs, research, memos, transcripts) is not touched.

- fred:      St. Louis Fed FRED series (needs FRED_API_KEY, free key)
- treasury:  US Treasury daily par yield curve, one file per year (no key)
- worldbank: World Bank indicators for all countries (no key)
- sec:       SEC EDGAR XBRL company facts for listed US companies (needs SEC_USER_AGENT, a contact string)

Each generator yields Item(category, label, key, csv_text). key is stable so a rerun never uploads twice.
"""
import csv
import io
import os
import re
import time
from dataclasses import dataclass
from datetime import date

import requests

TIMEOUT = 60
UA = os.environ.get('SEC_USER_AGENT') or 'irt-corp-collector research contact not set'


@dataclass
class Item:
    category: str
    label: str
    key: str
    text: str


def _csv(rows, header):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue()


def _get(url, **kw):
    for attempt in range(5):
        r = requests.get(url, timeout=TIMEOUT, **kw)
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(5 * (attempt + 1))
            continue
        r.raise_for_status()
        return r
    r.raise_for_status()
    return r


# --- FRED ---------------------------------------------------------------------------------------
FRED_SERIES = [
    ('CPIAUCSL', 'CPI all items'), ('CPILFESL', 'Core CPI'), ('PCEPI', 'PCE price index'),
    ('PPIACO', 'PPI all commodities'), ('GDP', 'GDP nominal'), ('GDPC1', 'Real GDP'),
    ('UNRATE', 'Unemployment rate'), ('PAYEMS', 'Nonfarm payrolls'), ('CIVPART', 'Labor force participation'),
    ('ICSA', 'Initial jobless claims'), ('AHETPI', 'Average hourly earnings'), ('RSAFS', 'Retail sales'),
    ('INDPRO', 'Industrial production'), ('TCU', 'Capacity utilization'), ('HOUST', 'Housing starts'),
    ('PERMIT', 'Building permits'), ('CSUSHPINSA', 'Case-Shiller home price index'), ('MORTGAGE30US', '30-year mortgage rate'),
    ('FEDFUNDS', 'Fed funds rate'), ('DGS2', '2-year Treasury'), ('DGS10', '10-year Treasury'),
    ('DGS30', '30-year Treasury'), ('T10Y2Y', '10y minus 2y spread'), ('T10Y3M', '10y minus 3m spread'),
    ('BAMLH0A0HYM2', 'High-yield OAS'), ('BAA10Y', 'Baa corporate spread 10y'), ('M2SL', 'M2 money stock'),
    ('TOTRESNS', 'Bank reserves'), ('TOTALSA', 'Auto sales'), ('DTWEXBGS', 'Broad dollar index'),
    ('DEXUSEU', 'USD per EUR'), ('DEXJPUS', 'JPY per USD'), ('DEXCHUS', 'CNY per USD'), ('UMCSENT', 'Consumer sentiment'),
    ('BOPGSTB', 'Trade balance goods and services'), ('IMPGS', 'Imports'), ('EXPGS', 'Exports'),
    ('PSAVERT', 'Personal saving rate'), ('DSPIC96', 'Real disposable income'), ('TDSP', 'Household debt service ratio'),
    ('QBPBSTASSETS', 'Bank assets'), ('DRSFRMACBS', 'Mortgage delinquency rate'), ('DRCCLACBS', 'Credit card delinquency rate'),
    ('CMDEBT', 'Credit market debt'), ('GFDEGDQ188S', 'Federal debt to GDP'), ('W068RCQ027SBEA', 'Government receipts'),
    ('USSLIND', 'Leading index'), ('NASDAQCOM', 'NASDAQ composite'), ('SP500', 'S&P 500'), ('VIXCLS', 'VIX'),
]


def fred(api_key):
    if not api_key:
        return
    for sid, name in FRED_SERIES:
        r = _get('https://api.stlouisfed.org/fred/series/observations',
                 params={'series_id': sid, 'api_key': api_key, 'file_type': 'json'})
        obs = r.json().get('observations', [])
        rows = [(o['date'], '' if o['value'] == '.' else o['value']) for o in obs]
        yield Item('Macro and Market Series', f'FRED {sid} - {name}', f'fred:{sid}',
                   _csv(rows, ['date', 'value']))
        time.sleep(0.6)


# --- US Treasury ---------------------------------------------------------------------------------
def treasury(first_year=2000):
    for year in range(first_year, date.today().year + 1):
        url = ('https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/'
               f'{year}/all?type=daily_treasury_yield_curve&field_tdr_date_value={year}&page&_format=csv')
        text = _get(url).text
        if not text.strip() or ',' not in text.split('\n', 1)[0]:
            continue
        yield Item('Treasury Yield Curves', f'Daily Treasury par yield curve {year}', f'treasury:{year}', text)
        time.sleep(1)


# --- World Bank ----------------------------------------------------------------------------------
WB_INDICATORS = [
    ('NY.GDP.MKTP.CD', 'GDP (current US$)'), ('NY.GDP.MKTP.KD.ZG', 'GDP growth (annual %)'),
    ('NY.GDP.PCAP.CD', 'GDP per capita (current US$)'), ('FP.CPI.TOTL.ZG', 'Inflation, consumer prices (annual %)'),
    ('SL.UEM.TOTL.ZS', 'Unemployment, total (% of labor force)'), ('NE.TRD.GNFS.ZS', 'Trade (% of GDP)'),
    ('NE.GDI.TOTL.ZS', 'Gross capital formation (% of GDP)'), ('BN.CAB.XOKA.GD.ZS', 'Current account balance (% of GDP)'),
    ('GC.DOD.TOTL.GD.ZS', 'Central government debt (% of GDP)'), ('GC.TAX.TOTL.GD.ZS', 'Tax revenue (% of GDP)'),
    ('FR.INR.RINR', 'Real interest rate (%)'), ('PA.NUS.FCRF', 'Official exchange rate (LCU per US$)'),
    ('FS.AST.PRVT.GD.ZS', 'Domestic credit to private sector (% of GDP)'), ('CM.MKT.LCAP.GD.ZS', 'Market cap of listed companies (% of GDP)'),
    ('SP.POP.TOTL', 'Population'), ('SI.POV.GINI', 'Gini index'), ('SL.TLF.CACT.ZS', 'Labor force participation (%)'),
    ('BX.KLT.DINV.WD.GD.ZS', 'Foreign direct investment, net inflows (% of GDP)'),
]


def worldbank(first_year=1960):
    for code, name in WB_INDICATORS:
        url = f'https://api.worldbank.org/v2/country/all/indicator/{code}'
        page, pages, rows = 1, 1, []
        while page <= pages:
            body = _get(url, params={'format': 'json', 'per_page': 20000, 'date': f'{first_year}:{date.today().year}',
                                     'page': page}).json()
            if not isinstance(body, list) or len(body) < 2 or body[1] is None:
                break
            meta, data = body
            pages = meta.get('pages', 1)
            for d in data:
                rows.append((d['country']['value'], d['countryiso3code'], d['date'],
                             '' if d['value'] is None else d['value']))
            page += 1
        if rows:
            yield Item('Global Macro (World Bank)', f'World Bank {code} - {name}', f'wb:{code}',
                       _csv(rows, ['country', 'iso3', 'year', 'value']))
        time.sleep(0.5)


# --- SEC EDGAR XBRL ------------------------------------------------------------------------------
SEC_TICKERS = ['AAPL', 'MSFT', 'AMZN', 'GOOGL', 'META', 'NVDA', 'JPM', 'BAC', 'WFC', 'C', 'GS', 'MS', 'USB', 'PNC',
               'TFC', 'COF', 'AXP', 'SCHW', 'BK', 'STT', 'KEY', 'RF', 'FITB', 'HBAN', 'CFG', 'MTB', 'BLK', 'V', 'MA',
               'XOM', 'CVX', 'COP', 'WMT', 'COST', 'TGT', 'HD', 'LOW', 'PG', 'KO', 'PEP', 'JNJ', 'PFE', 'MRK', 'UNH',
               'CVS', 'CI', 'ELV', 'BA', 'CAT', 'DE', 'GE', 'HON', 'MMM', 'UPS', 'FDX', 'UNP', 'CSX', 'NSC', 'T', 'VZ',
               'CMCSA', 'DIS', 'NFLX', 'F', 'GM', 'TSLA', 'INTC', 'AMD', 'CSCO', 'ORCL', 'IBM', 'CRM', 'ADBE', 'NKE',
               'SBUX', 'MCD', 'DAL', 'UAL', 'LUV', 'EXC', 'DUK', 'SO', 'NEE', 'AEP', 'D', 'SRE', 'LIN', 'APD', 'DOW']
SEC_HEADER = ['entity', 'concept', 'unit', 'period_end', 'period_start', 'value', 'form', 'fiscal_year', 'fiscal_period',
              'filed', 'accession']


def _sec_tickers():
    data = _get('https://www.sec.gov/files/company_tickers.json', headers={'User-Agent': UA}).json()
    return {v['ticker']: (int(v['cik_str']), v['title']) for v in data.values()}


def sec():
    tickers = _sec_tickers()
    for t in SEC_TICKERS:
        if t not in tickers:
            continue
        cik, title = tickers[t]
        url = f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json'
        facts = _get(url, headers={'User-Agent': UA}).json()
        entity = facts.get('entityName', title)
        rows = []
        for concept, body in facts.get('facts', {}).get('us-gaap', {}).items():
            for unit, items in body.get('units', {}).items():
                for f in items:
                    rows.append((entity, concept, unit, f.get('end', ''), f.get('start', ''), f.get('val', ''),
                                 f.get('form', ''), f.get('fy', ''), f.get('fp', ''), f.get('filed', ''),
                                 f.get('accn', '')))
        if rows:
            yield Item('Company Financials (SEC XBRL)', f'{t} {entity} - XBRL facts', f'sec:{t}',
                       _csv(rows, SEC_HEADER))
        time.sleep(0.2)


# --- Oil majors: annual panel for Shell and BP (ML training table) -------------------------------
# Shell and BP file under IFRS (namespace ifrs-full), annually (20-F). Quarterly figures are not in XBRL for them.
OIL_COMPANIES = [('SHEL', 'Shell plc', 0), ('BP', 'BP PLC', 1)]
OIL_FLOWS = {  # duration facts: full fiscal year only
    'revenue_usd': 'Revenue',
    'net_income_usd': 'ProfitLossAttributableToOwnersOfParent',
    'operating_cash_flow_usd': 'CashFlowsFromUsedInOperatingActivities',
    'investing_cash_flow_usd': 'CashFlowsFromUsedInInvestingActivities',
}
OIL_STOCKS = {  # instant facts: balance sheet at fiscal year end
    'assets_usd': 'Assets',
    'equity_usd': 'Equity',
}
OIL_DICTIONARY = [
    ('company', 'Shell plc or BP PLC', 'SEC EDGAR XBRL companyfacts'),
    ('fiscal_year', 'Fiscal year (calendar year; both companies end 31 December)', 'SEC EDGAR XBRL'),
    ('is_bp', '1 for BP, 0 for Shell', 'derived'),
    ('revenue_usd', 'Revenue, full fiscal year, USD (ifrs-full Revenue)', 'SEC EDGAR XBRL, 20-F'),
    ('net_income_usd', 'Profit attributable to owners of the parent, USD', 'SEC EDGAR XBRL, 20-F'),
    ('operating_cash_flow_usd', 'Cash flows from operating activities, USD', 'SEC EDGAR XBRL, 20-F'),
    ('investing_cash_flow_usd', 'Cash flows from investing activities, USD (proxy for capex; IFRS capex is not tagged)', 'SEC EDGAR XBRL, 20-F'),
    ('assets_usd', 'Total assets at fiscal year end, USD', 'SEC EDGAR XBRL, 20-F'),
    ('equity_usd', 'Total equity at fiscal year end, USD', 'SEC EDGAR XBRL, 20-F'),
    ('brent_avg_usd', 'Average Brent spot price over the calendar year, USD per barrel (daily, drops days with no value)', 'FRED DCOILBRENTEU (St. Louis Fed)'),
    ('brent_avg_prev_usd', 'Brent average of the previous calendar year', 'derived'),
    ('brent_change_pct', 'Change in Brent average vs previous year, percent', 'derived'),
    ('wti_avg_usd', 'WTI spot price, calendar-year average, USD per barrel', 'FRED DCOILWTICO'),
    ('henry_hub_avg_usd', 'Henry Hub natural gas spot, calendar-year average, USD per MMBtu', 'FRED DHHNGSP'),
    ('usd_broad_index_avg', 'Broad trade-weighted US dollar index, calendar-year average', 'FRED DTWEXBGS'),
    ('us10y_avg_pct', 'US 10-year Treasury yield, calendar-year average, percent', 'FRED DGS10'),
    ('revenue_growth_pct', 'Revenue change vs previous fiscal year, percent', 'derived'),
    ('net_margin_pct', 'Net income / revenue, percent', 'derived'),
    ('roe_pct', 'Net income / equity at fiscal year end, percent', 'derived'),
    ('target_next_year_net_income_usd', 'TARGET: net income of the following fiscal year, USD. Blank on the forecast row.', 'derived'),
    ('split', 'train = target known; forecast = latest year, to predict the next fiscal year', 'derived'),
]


def _fred_annual(series_id):
    """Calendar-year average of a FRED daily/monthly series, from the public CSV download (no key)."""
    text = _get(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}').text
    by_year = {}
    for line in text.splitlines()[1:]:
        d, _, v = line.partition(',')
        if not v or v.strip() in ('', '.'):
            continue
        by_year.setdefault(int(d[:4]), []).append(float(v))
    return {y: sum(vals) / len(vals) for y, vals in by_year.items()}


def _brent_annual():
    return _fred_annual('DCOILBRENTEU')


def _latest_facts(concept_map, concept, duration):
    """First-reported value for each fiscal-year end of an ifrs-full concept. Later filings restate older years
    (BP's 2022 report restated 2019 revenue), so the first report is used: it is what was known at the time."""
    from datetime import date as _d
    out = {}
    for unit, items in concept_map.get(concept, {}).get('units', {}).items():
        for f in items:
            if f.get('fp') != 'FY' or not f.get('form', '').startswith('20-F'):
                continue
            if duration:
                if not f.get('start'):
                    continue
                days = (_d.fromisoformat(f['end']) - _d.fromisoformat(f['start'])).days
                if not 360 <= days <= 370:
                    continue
            prev = out.get(f['end'])
            if prev is None or f['filed'] < prev['filed']:
                out[f['end']] = f
    return {end: f['val'] for end, f in out.items()}


def oil_majors(as_of):
    ua = {'User-Agent': UA}
    tickers = _sec_tickers()
    brent = _brent_annual()
    rows, dict_rows = [], []
    macro = {'wti_avg_usd': _fred_annual('DCOILWTICO'), 'henry_hub_avg_usd': _fred_annual('DHHNGSP'),
             'usd_broad_index_avg': _fred_annual('DTWEXBGS'), 'us10y_avg_pct': _fred_annual('DGS10')}
    for ticker, name, is_bp in OIL_COMPANIES:
        cik = tickers[ticker][0]
        facts = _get(f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json', headers=ua).json()
        ifrs = facts['facts']['ifrs-full']
        series = {}
        for col, concept in OIL_FLOWS.items():
            series[col] = {end[:4]: v for end, v in _latest_facts(ifrs, concept, True).items()}
        for col, concept in OIL_STOCKS.items():
            series[col] = {end[:4]: v for end, v in _latest_facts(ifrs, concept, False).items()}
        years = sorted(set(series['revenue_usd']) & set(series['net_income_usd']))
        for y in years:
            yi = int(y)
            get = lambda c, yy=y: series[c].get(yy)
            rev, ni, eq = get('revenue_usd'), get('net_income_usd'), get('equity_usd')
            nxt = series['net_income_usd'].get(str(yi + 1))
            prev_rev = series['revenue_usd'].get(str(yi - 1))
            b, bp = brent.get(yi), brent.get(yi - 1)
            rows.append({
                'company': name, 'fiscal_year': yi, 'is_bp': is_bp,
                'revenue_usd': rev, 'net_income_usd': ni,
                'operating_cash_flow_usd': get('operating_cash_flow_usd'),
                'investing_cash_flow_usd': get('investing_cash_flow_usd'),
                'assets_usd': get('assets_usd'), 'equity_usd': eq,
                'brent_avg_usd': round(b, 2) if b else '',
                'brent_avg_prev_usd': round(bp, 2) if bp else '',
                'brent_change_pct': round((b / bp - 1) * 100, 2) if b and bp else '',
                'revenue_growth_pct': round((rev / prev_rev - 1) * 100, 2) if rev and prev_rev else '',
                'net_margin_pct': round(ni / rev * 100, 2) if rev and ni is not None else '',
                'roe_pct': round(ni / eq * 100, 2) if eq and ni is not None else '',
                'target_next_year_net_income_usd': nxt if nxt is not None else '',
                'wti_avg_usd': round(macro['wti_avg_usd'][yi], 2) if yi in macro['wti_avg_usd'] else '',
                'henry_hub_avg_usd': round(macro['henry_hub_avg_usd'][yi], 2) if yi in macro['henry_hub_avg_usd'] else '',
                'usd_broad_index_avg': round(macro['usd_broad_index_avg'][yi], 2) if yi in macro['usd_broad_index_avg'] else '',
                'us10y_avg_pct': round(macro['us10y_avg_pct'][yi], 3) if yi in macro['us10y_avg_pct'] else '',
            })
        time.sleep(0.3)
    for r in rows:  # the latest year has no next year yet: kept as a forecast row, not used for training
        r['split'] = 'train' if r['target_next_year_net_income_usd'] != '' else 'forecast'
    cols = list(rows[0].keys())
    panel = _csv([[r[c] for c in cols] for r in rows], cols)
    dictionary = _csv(OIL_DICTIONARY + [('as_of', f'Date the data was pulled: {as_of}. Filings and prices are final up to this date.', 'run date')],
                      ['column', 'description', 'source'])
    yield Item('Oil Majors Forecasting Dataset', f'Shell and BP annual panel with Brent prices, as of {as_of}',
               f'oilmajors:panel:{as_of}', panel)
    yield Item('Oil Majors Forecasting Dataset', f'Data dictionary for the Shell and BP panel, as of {as_of}',
               f'oilmajors:dict:{as_of}', dictionary)
