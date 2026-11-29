"""Offline HTML research report generated from model outputs; no network dependencies."""
from html import escape
import pandas as pd


LIMITATIONS = [
    'This is a fitted research prototype, not a regulatory model or an estimate suitable for investment decisions.',
    'The bank sample is 2014–2025 and misses the global financial crisis. Revised historical data cannot establish real-time forecasting performance.',
    'The model has three mutually exclusive portfolios: cards, non-card consumer, and wholesale. Mortgage and CRE are not separately identified.',
    'Positive stress slopes are imposed economic assumptions. Zero slopes are allowed; sparse recession experience and pandemic policy distort the fitted response.',
    'PPNR is modeled as a share of retained loans, a size proxy. Exceptional revenues, CECL, the First Republic acquisition and reporting changes remain unadjusted.',
    'Loan losses use rounded annualized portfolio loss rates divided by four and fixed average retained loans. These are approximations, not extracted dollar charge-offs.',
    'Allowance is the greater of the opening loan allowance and projected losses in the next four quarters by default. This is a transparent research reserve rule, not a CECL implementation.',
    'Default distributions, AOCI changes, regulatory deductions, trading/counterparty and other losses are zero. Preferred/minority allocations and full deferred-tax treatment are absent. Positive profits incur 25% tax; losses receive no tax credit.',
    'The 10% default threshold is a research choice, not JPMorgan’s legal capital requirement. Default RWA and loan balances are static.',
    'Fed comparisons do not match portfolio scope, capital actions, adjustments or modeling methodology. Differences must not be described as validation success or model error alone.',
    'Reverse searches are conditional on the fitted equations and stated assumptions. Scalar sampling may miss a narrow crossing. Multivariate solutions are local and bounded; failure to find a breach does not prove that none exists.',
    'Mahalanobis distance uses regularized covariance of overlapping historical nine-quarter shocks. It is a relative distance, not a probability, percentile or return period.',
]


def write_report(result, out):
    scenarios = result['scenarios']
    rows = []
    for name, s in scenarios.items():
        rows.append({'Scenario':name.replace('_',' ').title(), 'Minimum CET1':f"{s['minimum_cet1_ratio']:.2%}",
                     'Quarter':s['minimum_period'], 'NCO ($bn)':f"{s['total_nco']:.2f}",
                     'PPNR ($bn)':f"{s['total_ppnr']:.2f}", 'Breach':'Yes' if s['breached'] else 'No'})
    table = pd.DataFrame(rows).to_html(index=False, border=0)
    validation = pd.DataFrame(result['validation'])[['target','lag','alpha','holdout_rmse','mean_holdout_rmse','beats_mean']]
    comparison = result['fed_comparison']
    scalar = result['reverse_search']['scalar']
    multi = result['reverse_search']['multivariate']
    scalar_text = (f"First sampled scalar breach: {scalar['severity']:.4f} × the baseline-to-adverse displacement."
                   if scalar['severity'] is not None else 'No scalar breach found within the configured bounds.')
    multi_text = escape(multi['status'].replace('_',' '))
    if 'severity' in multi:
        multi_text += f". Multipliers (recession, property, financial): {', '.join(f'{v:.4f}' for v in multi['severity'])}. Distance: {multi['mahalanobis_distance']:.3f}. Minimum CET1: {multi['minimum_cet1_ratio']:.2%}."
    capital = pd.DataFrame({name:pd.read_csv(out/f'{name}_capital.csv').set_index('period').cet1_ratio*100 for name in scenarios})
    capital.columns = [s.replace('_',' ').title() for s in capital.columns]
    assumptions = pd.DataFrame([{'Assumption':k,'Value':v} for k,v in result['assumptions'].items()])
    diagnostics = pd.DataFrame([{'scenario':name,'target':target,**d} for name,s in scenarios.items() for target,d in s['diagnostics'].items()])
    html = f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>APIG | JPMorgan reverse stress model</title><style>
body{{font:16px/1.6 system-ui,sans-serif;color:#172c3e;background:#f4f6f8;margin:0}}main{{max-width:1080px;margin:auto;padding:48px 24px}}
h1{{font-size:38px;line-height:1.2}}h2{{margin-top:40px}}.tag{{color:#586c7d;font-weight:600;letter-spacing:.1em}}.note{{background:#fff3d5;padding:18px;border-left:4px solid #b87900}}
table{{border-collapse:collapse;width:100%;font-size:14px;background:white;display:block;overflow:auto}}th,td{{padding:10px 14px;text-align:left;border-bottom:1px solid #dce4ea}}th{{background:#e8eef2}}a{{color:#075c9f}}li{{margin:8px 0}}code{{background:#e8eef2;padding:3px}}@media print{{body{{background:white}}main{{padding:0}}h2{{break-after:avoid}}}}
</style><main><p class="tag">APIG · RESEARCH MODEL · 2026 EXERCISE</p><h1>JPMorgan capital under macroeconomic stress</h1>
<p>Fitted quarterly loan-loss and PPNR equations feed a nine-quarter capital bridge, followed by bounded reverse stress searches. Bank starting position: 2025Q4. Projection: 2026Q1–2028Q1.</p>
<p class="note">Complete runnable research workflow. Regulatory replication and investment-grade validation remain outside the evidence supported by this dataset. Read the limitations before interpreting the results.</p>
<h2>Scenario results</h2>{table}<p>Starting CET1: {scenarios['baseline']['starting_ratio']:.2%}. Research threshold: {result['assumptions']['threshold']:.2%}. All money amounts are USD billions.</p>
<h2>Nine-quarter capital path (%)</h2>{capital.to_html(border=0,float_format=lambda v:f'{v:.2f}')}
<h2>Reverse stress results</h2><p>{scalar_text}</p><p>Multivariate search: {multi_text}</p>
<p>Zero multipliers reproduce the baseline; one reproduces the supplied Fed adverse path. Higher multipliers extend its displacement. Property/equity levels interpolate geometrically; rates and GDP growth interpolate linearly. Covariance uses maximum unemployment rise, maximum house-price log decline and maximum BBB spread rise relative to the starting quarter, with the same nine-quarter definition in history and candidate paths.</p>
<h2>Chronological validation</h2><p>Selection uses expanding windows within 2014–2023, starting with 20 quarters. Twelve candidates per target combine lags 0–2 with four ridge penalties. Scaling is fitted inside each training window. The untouched 2024–2025 holdout is evaluated once; scenario equations are then refitted through 2025Q4 with those choices frozen.</p>
{validation.to_html(index=False,border=0,float_format=lambda v:f'{v:.6f}')}<p>NCO errors are annualized decimal rates. PPNR errors are quarterly negative PPNR/retained-loan margins. The comparator is the training-period mean. Same-quarter macro data make these conditional stress equations, not real-time forecasts. Poor holdout performance is retained visibly and is not tuned away.</p>
<h2>Fed benchmark: context only</h2><p>Published Fed minimum: {comparison['fed_minimum']:.2%}; model adverse minimum: {comparison['model_minimum']:.2%}; difference: {comparison['gap_percentage_points']:+.2f} percentage points. Fed starting CET1: {comparison['fed_start']:.2%}; model starting CET1: {comparison['model_start']:.2%}.</p>
<p>Fed loan losses: ${comparison['fed_total_loan_losses']:.1f}bn versus model ${comparison['model_total_loan_losses']:.1f}bn. Fed PPNR: ${comparison['fed_ppnr']:.1f}bn versus model ${comparison['model_ppnr']:.1f}bn. These comparisons expose scope and response differences; they do not establish like-for-like validation.</p>
<h2>Assumptions and sensitivity</h2>{assumptions.to_html(index=False,border=0)}<p>Distributions are quarterly USD billions; other loss is first-quarter USD billions. RWA growth is a quarterly decimal. The sensitivity table varies distributions, RWA growth and reserve horizon under the adverse macro path.</p>
{pd.read_csv(out/'sensitivities.csv').to_html(index=False,border=0,float_format=lambda v:f'{v:.4f}')}
<h2>Extrapolation and loss-rate clipping</h2>{diagnostics.to_html(index=False,border=0)}<p>Counts cover all 13 scenario quarters, including allowance lookahead. Clipping bounds annualized loss rates to [0, 100%]. Extrapolation means at least one feature exceeds its full-fit historical range.</p>
<h2>Limitations and remaining evidence gaps</h2><ul>{''.join('<li>'+escape(s)+'</li>' for s in LIMITATIONS)}</ul>
<h2>Reproduce and inspect</h2><p>From the project root: <code>python financial_model/stress_model.py</code>. Run checks with <code>python -m unittest discover -s financial_model -v</code>.</p>
<p><a href="results.json">All results and input hashes</a> · <a href="models.json">Fitted coefficients</a> · <a href="holdout_predictions.csv">Holdout predictions</a> · <a href="calibration_search.csv">Selection scores</a> · <a href="adverse_capital.csv">Adverse accounting bridge</a></p>
<p>Source lineage: <a href="../DATA_GUIDE.md">Data guide</a>, <a href="../data/source_manifest.json">download manifest</a> and <a href="../data/jpm_value_provenance.csv">bank field provenance</a>. Official references: <a href="https://www.federalreserve.gov/supervisionreg/dfa-stress-tests-2026.htm">Fed 2026 exercise</a>, <a href="https://www.federalreserve.gov/publications/2026-stress-test-scenarios.htm">scenario definitions</a>, <a href="https://www.jpmorganchase.com/ir/quarterly-earnings">JPMorgan disclosures</a>.</p></main></html>'''
    (out/'report.html').write_text(html, encoding='utf-8')
