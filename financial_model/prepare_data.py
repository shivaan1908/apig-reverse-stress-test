"""Extract disclosed rows, normalize quarterly macro series, and audit joins."""
import json
import re
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent
RAW = ROOT / 'data' / 'raw'
OUT = ROOT / 'data'
NUMBER = re.compile(r'\([\d,]+(?:\.\d+)?\)|-?\d[\d,]*(?:\.\d+)?|[—–\ufffd]')


def values(line, label):
    tail = re.sub(r'\([a-z](?:,[a-z])*\)', '', line[len(label):], flags=re.I)
    found = NUMBER.findall(tail)
    if len(found) < 5:
        raise ValueError(f'Fewer than five quarterly cells: {line}')
    return [0.0 if v in '—–\ufffd' else float(v.replace(',', '').replace('(', '-').replace(')', '')) for v in found[:5]]


def extract_bank():
    manifest = json.loads((OUT / 'source_manifest.json').read_text())
    sources = {r['file']: r for r in manifest['sources']}
    observations, errors = [], []
    for file in sorted(RAW.glob('jpm_*supplement.pdf')):
        year = int(file.name.split('_')[1])
        q = 2 if '2nd-quarter' in file.name else 4
        periods = [str(pd.Period(f'{year}Q{q}')-i) for i in range(5)]
        cached = RAW / (file.stem + '.txt')
        if cached.exists():
            pages = re.split(r'(?:^|\n\n)PDF PAGE \d+\n', cached.read_text(encoding='utf-8'))[1:]
        else:
            from pypdf import PdfReader
            pages = [p.extract_text() or '' for p in PdfReader(file).pages]
        # 2015 PDF has fragmented content ordering; extract its three source tables spatially.
        if year == 2015:
            import pdfplumber
            with pdfplumber.open(file) as pdf:
                for i,t in enumerate(pages):
                    if ('CONSOLIDATED STATEMENTS OF INCOME' in t and 'Interest income' in t) or ('CAPITAL AND OTHER SELECTED' in t and 'Risk-weighted assets' in t) or ('SUMMARY OF CHANGES IN THE ALLOWANCES' in t and 'Beginning balance' in t):
                        pages[i] = pdf.pages[i].extract_text()
        (RAW / (file.stem + '.txt')).write_text('\n\n'.join(f'PDF PAGE {i+1}\n{t}' for i,t in enumerate(pages)), encoding='utf-8')
        income = next((i for i,t in enumerate(pages) if 'CONSOLIDATED STATEMENTS OF INCOME' in t and 'Interest income' in t), None)
        capital = next((i for i,t in enumerate(pages) if 'CAPITAL AND OTHER SELECTED' in t and 'Risk-weighted assets' in t), None)
        reserve = next((i for i,t in enumerate(pages) if 'SUMMARY OF CHANGES IN THE ALLOWANCES' in t and 'Beginning balance' in t), None)
        expected_headers = [f'{p[-1]}Q{p[2:4]}' for p in periods]
        for page in [income, reserve]:
            if page is not None and not re.search(r'\s+'.join(expected_headers), pages[page]):
                raise ValueError(f'Quarter header mismatch in {file.name}, page {page+1}')
        specs = [
            (income, 'Net interest income', 'net_interest_income_usd_bn', .001, None),
            (income, 'Noninterest revenue', 'noninterest_income_usd_bn', .001, None),
            (income, 'TOTAL NONINTEREST EXPENSE', 'noninterest_expense_usd_bn', .001, None),
            (income, 'TOTAL NET REVENUE', 'net_revenue_gaap_usd_bn', .001, None),
            (income, 'Provision for credit losses', 'provisions_total_usd_bn', .001, None),
            (income, 'Income before income tax expense', 'pretax_income_usd_bn', .001, None),
            (capital, 'CET1 capital', 'cet1_capital_usd_bn', .001, None),
            (capital, 'Risk-weighted assets', 'rwa_standardized_usd_bn', .001, None),
            (capital, 'CET1 capital ratio', 'cet1_ratio_decimal', .01, None),
            (reserve, 'Beginning balance', 'loan_allowance_open_usd_bn', .001, None),
            (reserve, 'Net charge-offs', 'net_charge_offs_usd_bn', .001, None),
            (reserve, 'Provision for loan losses', 'provisions_loan_usd_bn', .001, None),
            (reserve, 'Other', 'loan_allowance_other_usd_bn', .001, None),
            (reserve, 'Write-offs of PCI loans', 'pci_writeoffs_usd_bn', .001, None),
            (reserve, 'Ending balance', 'loan_allowance_close_usd_bn', .001, None),
            (reserve, 'Provision for lending-related commitments', 'provisions_commitments_usd_bn', .001, None),
            (reserve, 'Total allowance for credit losses', 'total_acl_disclosed_usd_bn', .001, None),
            (reserve, 'Credit card retained loans', 'card_nco_rate_annualized_decimal', .01, 'NET CHARGE-OFF'),
            (reserve, 'Wholesale retained loans', 'wholesale_nco_rate_annualized_decimal', .01, 'NET CHARGE-OFF'),
            (reserve, 'Consumer retained, excluding credit card loans', 'consumer_ex_card_nco_rate_annualized_decimal', .01, 'NET CHARGE-OFF'),
            (reserve, 'Credit card retained loans', 'card_avg_loans_usd_bn', .001, 'Memo: Average retained loans'),
            (reserve, 'Wholesale retained loans', 'wholesale_avg_loans_usd_bn', .001, 'Memo: Average retained loans'),
            (reserve, 'Consumer retained, excluding credit card loans', 'consumer_ex_card_avg_loans_usd_bn', .001, 'Memo: Average retained loans'),
            (reserve, 'Total average retained loans', 'total_avg_retained_loans_usd_bn', .001, 'Memo: Average retained loans'),
        ]
        for page, label, field, factor, after in specs:
            if page is None:
                errors.append({'file':file.name, 'field':field, 'error':'page not found'})
                continue
            text = pages[page]
            if after:
                if after not in text:
                    errors.append({'file':file.name, 'field':field, 'error':'section not found'})
                    continue
                text = text.split(after,1)[1]
            # Reject a heading such as "Net charge-offs:" and use the numeric row.
            lines = [line.strip() for line in text.splitlines() if line.strip().startswith(label)
                     and len(NUMBER.findall(re.sub(r'\([a-z]\)', '', line.strip()[len(label):]))) >= 5]
            if not lines:
                if field != 'pci_writeoffs_usd_bn':
                    errors.append({'file':file.name, 'field':field, 'error':'row not found'})
                continue
            try:
                nums = values(lines[0], label)
                for period, num in zip(periods, nums):
                    if period < '2014Q1':
                        continue
                    observations.append(dict(quarter=period, field=field, value=num*factor,
                                             source_file=file.name, source_url=sources[file.name]['url'],
                                             pdf_page=page+1, source_line=lines[0],
                                             source_vintage=f'{year}Q{q}',
                                             basis='reported GAAP' if page == income else 'disclosed; see source footnotes'))
            except ValueError as exc:
                errors.append({'file':file.name, 'field':field, 'error':str(exc)})
    long = pd.DataFrame(observations).sort_values(['quarter','field','source_vintage'])
    long.to_csv(OUT / 'jpm_observations_all_vintages.csv', index=False)
    chosen = long.drop_duplicates(['quarter','field'], keep='last')
    chosen.to_csv(OUT / 'jpm_value_provenance.csv', index=False)
    bank = chosen.pivot(index='quarter', columns='field', values='value').sort_index()
    bank['ppnr_gaap_proxy_usd_bn'] = bank.net_interest_income_usd_bn + bank.noninterest_income_usd_bn - bank.noninterest_expense_usd_bn
    bank['capital_basis_flag'] = ['2014 transitional; Basel I with 2.5 RWA' if q < '2015Q1' else 'Basel III transitional standardized' if q < '2019Q1' else 'standardized; review CECL transition' for q in bank.index]
    bank.to_csv(OUT / 'jpm_quarterly.csv')
    (OUT / 'extraction_issues.json').write_text(json.dumps(errors, indent=2), encoding='utf-8')
    return bank, long, errors


def prepare_macro():
    index = pd.period_range('2005Q1', '2026Q3', freq='Q')
    macro = pd.DataFrame(index=index)
    counts = pd.DataFrame(index=index)
    config = {
        'UNRATE': ('unemployment_pct', 'mean', 1),
        'GDPC1': ('real_gdp_level_bn_chained_2017_usd', 'last', 1),
        'USSTHPI': ('hpi_index', 'last', 1),
        'FEDFUNDS': ('short_rate_pct', 'mean', 1),
        'DGS10': ('treasury_10y_pct', 'mean', 1),
        'DGS2': ('treasury_2y_pct', 'mean', 1),
        'BAMLC0A4CBBB': ('bbb_spread_bps', 'mean', 100),
        'VIXCLS': ('vix', 'mean', 1),
        'SP500': ('equity_price_index', 'last', 1),
        'BOGZ1FL075035503Q': ('cre_price_index', 'last', .001),
    }
    for series,(field, rule, factor) in config.items():
        raw = pd.read_csv(RAW / f'fred_{series}.csv', parse_dates=['observation_date'])
        raw[series] = pd.to_numeric(raw[series], errors='coerce')
        groups = raw.groupby(raw.observation_date.dt.to_period('Q'))[series]
        macro[field] = groups.agg(rule)*factor
        counts[series] = groups.count().reindex(index)
    macro['real_gdp_growth_qoq_saar_pct'] = ((macro.real_gdp_level_bn_chained_2017_usd / macro.real_gdp_level_bn_chained_2017_usd.shift(1))**4-1)*100
    macro['term_spread_pp'] = macro.treasury_10y_pct-macro.treasury_2y_pct
    macro['equity_return_qoq_decimal'] = macro.equity_price_index / macro.equity_price_index.shift(1)-1
    macro.index = macro.index.astype(str)
    counts.index = counts.index.astype(str)
    macro.index.name = counts.index.name = 'quarter'
    macro.to_csv(OUT / 'macro_quarterly.csv')
    counts.to_csv(OUT / 'macro_observation_counts.csv')
    return macro


def audit(bank, macro, observations, errors):
    merged = bank.join(macro, how='left', validate='one_to_one')
    merged.to_csv(OUT / 'model_quarterly.csv')
    checks = pd.DataFrame(index=bank.index)
    checks['cet1_ratio_error_bps'] = (bank.cet1_capital_usd_bn / bank.rwa_standardized_usd_bn-bank.cet1_ratio_decimal)*10000
    checks['revenue_reconciliation_usd_bn'] = bank.net_interest_income_usd_bn+bank.noninterest_income_usd_bn-bank.net_revenue_gaap_usd_bn
    checks['pretax_reconciliation_usd_bn'] = bank.ppnr_gaap_proxy_usd_bn-bank.provisions_total_usd_bn-bank.pretax_income_usd_bn
    # The presence of a distinct PCI write-off row is schema-defined before CECL.
    pci = bank.get('pci_writeoffs_usd_bn', pd.Series(index=bank.index, dtype=float)).copy()
    pci.loc[pci.index >= '2020Q1'] = 0.0
    checks['loan_allowance_reconciliation_usd_bn'] = bank.loan_allowance_open_usd_bn+bank.provisions_loan_usd_bn-bank.net_charge_offs_usd_bn-pci+bank.loan_allowance_other_usd_bn-bank.loan_allowance_close_usd_bn
    checks['retained_portfolio_sum_error_usd_bn'] = bank.card_avg_loans_usd_bn+bank.wholesale_avg_loans_usd_bn+bank.consumer_ex_card_avg_loans_usd_bn-bank.total_avg_retained_loans_usd_bn
    checks.to_csv(OUT / 'quality_checks.csv')
    overlap = observations.groupby(['quarter','field']).value.agg(['min','max','count'])
    revisions = overlap[(overlap['count']>1)&((overlap['max']-overlap['min']).abs()>1e-9)]
    revisions.to_csv(OUT / 'overlapping_vintage_differences.csv')
    full_index = pd.period_range(bank.index.min(), bank.index.max(), freq='Q').astype(str)
    coverage = []
    for field in merged:
        s = merged[field].dropna()
        coverage.append(dict(field=field, populated_quarters=len(s), missing_quarters=int(merged[field].isna().sum()), first_quarter=s.index.min() if len(s) else None, last_quarter=s.index.max() if len(s) else None))
    pd.DataFrame(coverage).to_csv(OUT / 'coverage.csv', index=False)
    failures = {}
    for c in checks:
        tol = 5.05 if c == 'cet1_ratio_error_bps' else .0021
        failures[c] = checks.index[(checks[c].abs()>tol)|checks[c].isna()].tolist()
    result = dict(bank_quarters=len(bank), bank_start=bank.index.min(), bank_end=bank.index.max(),
                  bank_missing_quarters=sorted(set(full_index)-set(bank.index)),
                  macro_quarters=len(macro), duplicate_bank_keys=int(bank.index.duplicated().sum()),
                  joined_quarters=len(merged), extraction_issues=len(errors),
                  reconciliation_failures=failures, overlapping_vintage_differences=len(revisions),
                  maximum_cet1_rounding_error_bps=float(checks.cet1_ratio_error_bps.abs().max()),
                  calibration_ready=False)
    (OUT / 'quality_summary.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))


def prepare_fed(bank):
    """Keep the Fed vintage separate: different rate, spread, HPI, equity and VIX definitions."""
    mapping = {
        'Real GDP growth': 'real_gdp_growth_qoq_saar_pct',
        'Unemployment rate': 'unemployment_pct',
        '3-month Treasury rate': 'short_rate_pct',
        '10-year Treasury yield': 'treasury_10y_pct',
        'BBB corporate yield': 'bbb_corporate_yield_pct',
        'Dow Jones Total Stock Market Index (Level)': 'equity_price_index',
        'House Price Index (Level)': 'hpi_index',
        'Commercial Real Estate Price Index (Level)': 'cre_price_index',
        'Market Volatility Index (Level)': 'vix',
    }
    panels = {}
    for name, raw_name in [('historical', 'historic'), ('baseline', 'baseline'), ('adverse', 'adverse')]:
        raw = pd.read_csv(RAW / f'fed_2026_{raw_name}_domestic.csv')
        frame = raw.rename(columns=mapping).copy()
        frame['quarter'] = frame.Date.str.replace(' ', '', regex=False)
        frame = frame.set_index('quarter')[list(mapping.values())].apply(pd.to_numeric, errors='raise')
        frame['bbb_spread_bps'] = (frame.bbb_corporate_yield_pct-frame.treasury_10y_pct)*100
        frame['term_spread_pp'] = frame.treasury_10y_pct-frame.short_rate_pct
        # Seed the first scenario return from the historical jump-off equity level.
        prior = frame.equity_price_index.shift(1)
        if name != 'historical':
            prior.iloc[0] = panels['historical'].equity_price_index.iloc[-1]
        frame['equity_return_qoq_decimal'] = frame.equity_price_index/prior-1
        frame['data_vintage'] = '2026 final Fed scenario release'
        frame['estimation_caveat'] = 'Late-2025 historical inputs may include Fed estimates; not a real-time vintage dataset' if name == 'historical' else 'Hypothetical scenario, not observed data'
        frame = frame.loc[frame.index >= '2005Q1']
        panels[name] = frame
        frame.to_csv(OUT / f'fed_macro_{name}.csv')
    matched = bank.join(panels['historical'], how='inner', validate='one_to_one')
    matched.to_csv(OUT / 'model_fed_aligned_quarterly.csv')
    results = pd.read_csv(RAW / 'fed_results_2013_2026.csv')
    jpm = results[results.disclosure_legal_name.str.contains('JPMorgan', case=False, na=False)].copy()
    if not jpm.empty:
        if jpm.duplicated(['exercise_name', 'scenario_id', 'id_rssd']).any():
            raise ValueError('Duplicate Fed JPMorgan result keys')
        jpm.to_csv(OUT / 'fed_jpm_validation_targets.csv', index=False)
    macro_fields = ['unemployment_pct', 'real_gdp_growth_qoq_saar_pct', 'hpi_index', 'cre_price_index', 'short_rate_pct', 'term_spread_pp', 'bbb_spread_bps', 'equity_return_qoq_decimal', 'vix']
    summary = dict(matched_quarters=len(matched), start=matched.index.min(), end=matched.index.max(),
                   complete_nine_macro_quarters=int(matched[macro_fields].notna().all(axis=1).sum()),
                   historical_macro_quarters=len(panels['historical']), scenario_quarters=len(panels['adverse']),
                   jpm_validation_rows=len(jpm), scenario_names=sorted(jpm.scenario_name.unique().tolist()),
                   caveat='Latest-vintage JPM disclosures paired with 2026-release Fed history; not point-in-time backtesting data')
    (OUT / 'fed_alignment_summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    bank, observations, errors = extract_bank()
    audit(bank, prepare_macro(), observations, errors)
    prepare_fed(bank)
