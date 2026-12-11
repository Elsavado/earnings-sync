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
