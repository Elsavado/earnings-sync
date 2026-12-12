"""One CORP collection run: public economic and finance data as CSV, uploaded to joseph@irtranscripts.com
Drive under "CORP/<category>/Folder N (Documents a-b)/<n> - <label>.csv".

Environment: GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET / GOOGLE_REFRESH_TOKEN (Drive, joseph's account),
FRED_API_KEY, SEC_USER_AGENT, RUN_MINUTES (budget), DRY_RUN=true (write locally only, no Drive calls),
KINDS (comma list of fred,treasury,worldbank,sec), OUT_DIR (dry-run output folder).
"""
import os
import re
from datetime import date
import tempfile
import time
from pathlib import Path

import models.store as _shared_store
from models.store import Store as DriveStore

from . import sources

# The shared store's MIME table has no CSV entry; add it here rather than change the shared module.
_shared_store.MIME.setdefault('csv', 'text/csv')

START = time.time()
BUDGET = float(os.environ.get('RUN_MINUTES', '50')) * 60
DRY = os.environ.get('DRY_RUN', 'false') == 'true'
OUT = Path(os.environ.get('OUT_DIR', 'samples/corp'))
KINDS = [k.strip() for k in os.environ.get('KINDS', 'fred,treasury,worldbank,sec,oil,oilmodel').split(',') if k.strip()]
stores = {}


def safe(label):
    return re.sub(r'\s+', ' ', re.sub(r'[\\/:*?"<>|\x00-\x1f]', ' ', label)).strip()[:150]


def store_for(category):
    if category not in stores:
        slug = re.sub(r'[^a-z0-9]+', '-', category.lower()).strip('-')
        s = DriveStore(root_name=f'CORP/{category}', private_name='CORP - private', dry_run=False,
                       app=f'irt-corp-{slug}', state_name='state.json.gz')
        s.done = s.uploaded_keys()
        s.next_n = s.max_number() + 1
        stores[category] = s
    return stores[category]


def account_fingerprint():
    """Hashed permission id of the Drive account in use (logged so a run can be matched to an account, no e-mail)."""
    import hashlib
    from googleapiclient.discovery import build
    from models.store import credentials
    d = build('drive', 'v3', credentials=credentials(), cache_discovery=False)
    pid = d.about().get(fields='user/permissionId').execute()['user']['permissionId']
    print('drive account fingerprint', hashlib.sha256(pid.encode()).hexdigest()[:10])


def oil_model_items(as_of):
    from . import oilmodel
    panel = next(sources.oil_majors(as_of))
    items, summary, detail = oilmodel.run(panel.text, as_of)
    print(summary.to_string(index=False))
    print(detail.to_string(index=False))
    yield from items


def run():
    counts = {}
    if not DRY:
        account_fingerprint()
    gens = {
        'fred': lambda: sources.fred(os.environ.get('FRED_API_KEY', '')),
        'treasury': sources.treasury,
        'worldbank': sources.worldbank,
        'sec': sources.sec,
        'oil': lambda: sources.oil_majors(date.today().isoformat()),
        'oilmodel': lambda: oil_model_items(date.today().isoformat()),
    }
    if 'slots' in KINDS:
        from . import slots
        slots.run(dry=DRY, out_dir=str(OUT / 'vendor'), budget_s=BUDGET, log=print)
    for kind in [k for k in KINDS if k in gens]:
        for item in gens[kind]():
            if time.time() - START > BUDGET:
                print('budget reached')
                return counts
            if DRY:
                path = OUT / safe(item.category) / (safe(item.label) + '.csv')
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(item.text, encoding='utf-8')
                counts[item.category] = counts.get(item.category, 0) + 1
                continue
            s = store_for(item.category)
            if item.key in s.done:
                continue
            with tempfile.NamedTemporaryFile('w', suffix='.csv', delete=False, encoding='utf-8') as tmp:
                tmp.write(item.text)
            try:
                name = s.upload(tmp.name, s.next_n, safe(item.label), 'csv', item.key, item.category)
            finally:
                os.unlink(tmp.name)
            s.done.add(item.key)
            s.next_n += 1
            counts[item.category] = counts.get(item.category, 0) + 1
            print('uploaded', item.category, '|', name)
    return counts


if __name__ == '__main__':
    result = run()
    print('done', result, f'{(time.time() - START) / 60:.1f} min')
