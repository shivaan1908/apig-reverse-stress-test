# APIG data package

All bank observations are sourced from official JPMorgan disclosures; all macro and scenario inputs come from FRED or the Federal Reserve. No synthetic observations, interpolation, or zero-filling of missing datasets were used.

## Data available

| File | Grain and coverage | Intended use |
|---|---|---|
| `data/jpm_quarterly.csv` | 50 quarters, 2014Q1–2026Q2 | Bank capital, GAAP PPNR inputs, reserve rollforwards, retained loan balances and loss rates |
| `data/macro_quarterly.csv` | 87 quarter slots, 2005Q1–2026Q3; some latest-quarter values unavailable | Current-vintage FRED macro research |
| `data/model_quarterly.csv` | 50 bank quarters joined one-to-one to FRED | Bank/macro pilot; incomplete BBB and equity history |
| `data/fed_macro_historical.csv` | 84 quarters, 2005Q1–2025Q4 | Consistent Fed scenario definitions, including long equity and BBB history |
| `data/model_fed_aligned_quarterly.csv` | 48 quarters, 2014Q1–2025Q4; all nine macro drivers populated | Preferred first EDA/calibration candidate after accounting-break checks |
| `data/fed_macro_baseline.csv`, `data/fed_macro_adverse.csv` | 13 scenario quarters, 2026Q1–2029Q1 | Feed first nine quarters into capital projection; reserve estimation may need the extra four quarters |
| `data/fed_jpm_validation_targets.csv` | 22 JPM exercise/scenario records | Future model benchmarking; filter exercise AND scenario |

The latest earnings supplement alone does not establish final regulatory capital as of every date. Source footnotes label some capital amounts estimated. The selected panel uses the most recent downloaded source for each quarter/field, preserving all competing values in `jpm_observations_all_vintages.csv`. This is not a dataset of information available in real time at each historical date.

## Checks completed

- No duplicate bank-quarter keys, missing quarters, or join expansion.
- All 50 quarters reconcile net interest income + noninterest revenue to reported GAAP net revenue, and GAAP PPNR proxy − total provision to reported pretax income.
- Loan allowance rollforwards reconcile after including other movements and pre-2020 PCI write-offs. Tests allow USD 2.1 million of rounding; observed output is recorded in `quality_checks.csv`.
- Card + non-card consumer + wholesale average retained loans reconcile to total average retained loans. These three buckets are mutually exclusive; CRE remains inside wholesale and mortgage inside non-card consumer.
- Capital divided by standardized RWA reconciles to the reported ratio within its one-decimal-percent display tolerance (maximum difference 4.983 basis points).
- 41 quarter/field combinations differ across overlapping source vintages. They are retained in `overlapping_vintage_differences.csv`, with the latest source selected. Differences may reflect revisions or replacement of estimated values; they are not assumed to be extraction errors.
- A 2015 PDF text-order problem was detected by reconciliation and fixed using spatial extraction of its three source tables. Quarter headers are checked before assigning flows.

## Bank definitions

Money is converted from disclosed USD millions to USD billions. CET1 and RWA are period-end, using the first, standardized capital block. All income/provision/NCO observations use the five disclosed quarterly columns, excluding the annual and percentage-change columns. GAAP PPNR is a derived proxy, not a supervisory PPNR estimate, and includes one-time income/expense items until separately adjusted.

Reported portfolio NCO rates are annualized decimal fractions, with recoveries preserved as negative rates. Average retained loans are the disclosed denominator. Portfolio dollar losses have not been reverse-calculated from rounded annualized rates: bank annualization can use actual days and reported rates are rounded. Direct NCO dollars by portfolio still need extraction from detailed filings.

Loan allowance, total disclosed ACL, total provision, loan provision and commitment provision are distinct. Total ACL may exclude receivable allowances in source footnotes. Securities/receivable provisions, acquisition effects, and other movements prevent blindly using total ACL changes plus loan NCO as total provision. The original engine's simplified identity is not sufficient to replay these historical accounts without those adjustments.

## Macro dictionary and parallel definitions

| Driver | FRED panel | Fed-aligned panel |
|---|---|---|
| Unemployment | UNRATE, average of monthly observations, percent | Fed quarterly average, percent |
| Real GDP | GDPC1 level; growth = 100 × [(level / previous quarter)^4 − 1] | Fed disclosed QoQ annualized growth, percent |
| House prices | USSTHPI, FHFA all-transactions quarterly index | Fed Z.1 owner-occupied real-estate index |
| CRE prices | BOGZ1FL075035503Q / 1000, Z.1 quarter-end level | Fed Z.1 commercial index, fixed release vintage |
| Short rate | FEDFUNDS monthly average, percent | 3-month Treasury quarterly average, percent |
| Yield curve | Average DGS10 − average DGS2, percentage points | 10-year Treasury − 3-month Treasury, percentage points |
| BBB spread | BAMLC0A4CBBB OAS × 100, basis points | BBB 7–10-year yield − 10-year Treasury yield, × 100 basis points |
| Equity | SP500 quarter-end price return, decimal; excludes dividends | Dow Jones Total Stock Market quarter-end price return, decimal |
| VIX | VIXCLS average valid daily observations | Maximum daily close during quarter |

The two panels are alternatives, not interchangeable series. Do not splice their levels or train on average VIX and then feed peak VIX without a mapping. The FRED BBB download only covers 2023Q4 onward and equity returns only 2017Q1 onward in this snapshot. Those limitations are visible in `coverage.csv`; the Fed-aligned history fills the research need by retaining consistent Fed definitions for its own separate panel.

Daily observations omit non-trading-day/missing values before averaging. Monthly averages require three releases for a complete quarter. The current 2026Q4 is excluded. The macro panel includes 2026Q3 quarter slots but GDP/HPI/CRE may not yet be published; missing values are preserved. `macro_observation_counts.csv` records valid observations. GDP growth at the first downloaded quarter is missing because no previous level was fetched.

Fed late-2025 historical inputs may contain estimates at the scenario release date. The `Actual` source label does not prove every input was finalized. Revised FRED data and latest-disclosure bank data cannot establish out-of-time performance without release-date vintages.

## Remaining work before full model calibration

1. Extend pre-2014 PPNR and portfolio losses to cover the 2007–2009 crisis, without treating Basel I Tier 1 common capital as Basel III CET1. The current bank panel captures the pandemic but not the financial crisis.
2. Separate firmwide mortgage, CRE, C&I and residual exposures/losses from 10-Q/10-K or regulatory tables. Current wholesale is broader than C&I, and non-card consumer is broader than mortgages. Do not rename these aggregates or add CRE to wholesale totals.
3. Record source publication dates and final 10-Q/10-K capital confirmation. Build genuine as-of vintages if predictive backtesting is required.
4. Review 2014/2015 RWA-definition transition, 2020 CECL adoption and PCI/PCD changes, CECL capital transition, 2023 First Republic acquisition, and exceptional revenue/provision items. Include break flags or separate samples where needed.
5. Add common dividends, net repurchases, common-equity income, AOCI and regulatory-adjustment movements for a complete historical CET1 bridge. Net income attributable to preferred/minority interests must not be treated as common retained income.
6. Match the selected Fed exercise's actual starting capital and RWA to its own reported vintage. Do not overwrite the bank's historical data with the Fed estimate simply to force agreement. The 2026 CSV shows a 14.6% starting CET1 and a 12.6% severely-adverse minimum; these are published benchmark values, not APIG model estimates.

Regulatory-grade portfolio calibration remains **not ready**; the repository includes a scoped research calibration. The data can support scoped bank PPNR/card/aggregate-loss exploration after the listed breaks and exceptional items are handled.

## Provenance and rerunning

`source_manifest.json` records source URLs, download times, file sizes and SHA256 hashes; `raw/` stores downloaded bytes and text extracts locally after acquisition; it is excluded from this repository. `jpm_value_provenance.csv` maps every selected source value to its PDF page, row text and source vintage. Derived PPNR and macro transformations are defined in `prepare_data.py`.

Use the configured Python runtime with pandas, pypdf and pdfplumber:

1. `python financial_model/acquire_data.py` (network required; existing raw downloads are cached).
2. `python financial_model/prepare_data.py` (offline extraction and preparation).
3. `python -m unittest discover -s financial_model -v`.

Inspect the original sources through [JPM quarterly earnings](https://www.jpmorganchase.com/ir/quarterly-earnings), [Fed 2026 datasets](https://www.federalreserve.gov/supervisionreg/dfa-stress-tests-2026.htm), [Fed domestic definitions](https://www.federalreserve.gov/supervisionreg/files/domestic-data-definitions-2025.pdf), and [FRED CRE series](https://fred.stlouisfed.org/series/BOGZ1FL075035503Q). Source publication and download times are distinct. Raw public datasets remain subject to their source terms; raw downloads were saved for project research, not republished.
