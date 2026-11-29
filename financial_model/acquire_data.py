"""Download public official sources; preserve bytes and SHA256 provenance."""
import csv
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parent
RAW = ROOT / 'data' / 'raw'
SERIES = ['UNRATE', 'GDPC1', 'USSTHPI', 'FEDFUNDS', 'DGS10', 'DGS2',
          'BAMLC0A4CBBB', 'VIXCLS', 'SP500', 'BOGZ1FL075035503Q']
BANK_PDFS = {
    '2020': '64d9321a-23db-401f-89de-a259ac985044',
    '2025': 'ff69a4a4-ab52-4a38-b82a-f153ba695e41',
    '2024': '42092156-03a0-428c-9692-d7e844b063a1',
    '2023': '16d9371e-30e9-4898-abf6-d1f7c86fd311',
    '2022': 'c26bc548-2a18-4e7c-b579-3323c59e73f1',
    '2021': '9f63e8ea-7af5-4808-8584-b012426b546c',
}


def download(item):
    name, url = item
    target = RAW / name
    manifest_path = ROOT / 'data' / 'source_manifest.json'
    prior = {}
    if manifest_path.exists():
        prior = next((r for r in json.loads(manifest_path.read_text(encoding='utf-8'))['sources'] if r['file'] == name and r['url'] == url), {})
    now = datetime.now(timezone.utc).isoformat()
    if target.exists():
        data = target.read_bytes()
        status = 'cached'
    else:
        data = urlopen(Request(url, headers={'User-Agent': 'APIG academic research contact via project owner'}), timeout=60).read()
        status = 'downloaded'
        if name.endswith('.pdf') and not data.startswith(b'%PDF'):
            raise ValueError('Response was not a PDF')
        if name.endswith('.csv') and b'<html' in data[:500].lower():
            raise ValueError('Response was HTML, not CSV')
        target.write_bytes(data)
    return dict(file=name, url=url, bytes=len(data), sha256=hashlib.sha256(data).hexdigest(),
                status=status, retrieved_at_utc=prior.get('retrieved_at_utc', now) if status == 'cached' else now,
                checked_at_utc=now)


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    landing = download(('jpm_earnings_index.html', 'https://www.jpmorganchase.com/ir/quarterly-earnings'))
    html = (RAW / landing['file']).read_text(encoding='utf-8')
    urls = sorted({urljoin(landing['url'], u.replace('&amp;', '&'))
                   for u in re.findall(r'href="([^"]+)"', html)
                   if '.pdf' in u and '/quarterly-earnings/' in u})
    items = []
    for url in urls:
        match = re.search(r'/quarterly-earnings/(\d{4})/([^/]+)/', url)
        if match and int(match[1]) >= 2014 and (match[2] == '4th-quarter' or match[1] == '2026'):
            # Identify supplement by the link text in the original index.
            escaped = re.escape(url.removeprefix('https://www.jpmorganchase.com'))
            contexts = re.findall(escaped + r'[^>]*>(.*?)</a>', html, re.S)
            if not any('Supplement' in c for c in contexts):
                continue
            items.append((f'jpm_{match[1]}_{match[2]}_supplement.pdf', url))
    items += [(f'jpm_{year}_4th-quarter_supplement.pdf',
               f'https://www.jpmorganchase.com/content/dam/jpmc/jpmorgan-chase-and-co/investor-relations/documents/quarterly-earnings/{year}/4th-quarter/{uid}.pdf')
              for year, uid in BANK_PDFS.items()]
    items += [(f'jpm_{year}_4th-quarter_supplement.pdf',
               f'https://www.jpmorganchase.com/content/dam/jpmc/jpmorgan-chase-and-co/investor-relations/documents/quarterly-earnings/{year}/4th-quarter/4q{str(year)[-2:]}-earnings-supplement.pdf')
              for year in range(2014, 2020)]
    items.append(('jpm_2026_2nd-quarter_supplement.pdf', 'https://www.jpmorganchase.com/content/dam/jpmc/jpmorgan-chase-and-co/investor-relations/documents/quarterly-earnings/2026/2nd-quarter/c9c097af-34e9-4aae-92d2-909a2ab7c083.pdf'))
    items += [(f'fred_{s}.csv', f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={s}&cosd=2005-01-01&coed=2026-10-11') for s in SERIES]
    items += [(name, 'https://www.federalreserve.gov/supervisionreg/files/' + remote)
              for name, remote in [
                  ('fed_2026_historic_domestic.csv', '2026_Final_Historic_Domestic.csv'),
                  ('fed_2026_adverse_domestic.csv', '2026_Final_Supervisory_Severely_Adverse_Domestic.csv'),
                  ('fed_2026_baseline_domestic.csv', '2026_Final_Supervisory_Baseline_Domestic.csv'),
                  ('fed_results_2013_2026.csv', 'public_results_DFAST_2026.csv'),
                  ('fed_2026_nine_quarter_paths.csv', '2026_Detailed_Nine_Quarter_Paths.csv'),
                  ('fed_domestic_definitions.pdf', 'domestic-data-definitions-2025.pdf'),
              ]]
    records, failures = [landing], []
    def safe(item):
        try:
            return download(item)
        except Exception as exc:
            return dict(file=item[0], url=item[1], error=str(exc))
    with ThreadPoolExecutor(max_workers=4) as pool:
        for record in pool.map(safe, items):
            (failures if 'error' in record else records).append(record)
    (ROOT / 'data' / 'source_manifest.json').write_text(json.dumps({'sources': records, 'failures': failures}, indent=2), encoding='utf-8')
    print(json.dumps({'success': len(records), 'failures': failures, 'bank_files': [r['file'] for r in records if r['file'].endswith('.pdf')]}, indent=2))


if __name__ == '__main__':
    main()
