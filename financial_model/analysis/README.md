# Initial pattern analysis

This is an exploratory screening of the saved Fed-aligned bank/macro panel, not a calibrated stress model. Run `python financial_model/pattern_analysis.py` from the project root to regenerate the files.

## Design

Training uses 40 quarters, 2014Q1–2023Q4. The eight quarters from 2024Q1–2025Q4 are held out. For each of four targets, compare nine macro drivers at lags 0–3 (36 candidates). Lag 3 means the macro observation three quarters before the bank outcome. House/CRE price drivers use quarter-on-quarter changes rather than trending index levels. Macroeconomic history before 2014 supplies the early lag values.

Each equation has an intercept and one macro feature. Candidate selection uses expanding-window, one-quarter-ahead predictions within training, with an initial 20-quarter window. Choose the lowest training cross-validation RMSE; then fit once on training and evaluate once on the holdout. Every cross-validation prediction is compared with a training-only historical-mean benchmark. The holdout does not select the driver or lag.

Same-quarter macro observations may only be released after the outcome quarter. The exercise is a chronological explanatory/stress-mapping diagnostic, not an operational forecast. The source data are revised vintages, not information available at the historical prediction dates.

## First observations

| Target | Selected feature | Holdout RMSE | Historical-mean RMSE |
|---|---|---:|---:|
| Credit-card annualized NCO rate | House-price QoQ growth, lag 3 | 0.526 percentage points | 0.757 percentage points |
| Wholesale annualized NCO rate | Yield curve, lag 3 | 0.102 percentage points | 0.136 percentage points |
| Non-card consumer annualized NCO rate | Yield curve, lag 3 | 0.200 percentage points | 0.031 percentage points |
| GAAP PPNR proxy | Yield curve, same quarter | USD 7.179 billion | USD 10.009 billion |

Three selected equations beat the historical-mean benchmark in this holdout. The non-card consumer equation does not. RMSE is the size of typical prediction error in the target's units; it is not a confidence interval. Results are not comparable across targets with different units.

Do not interpret selected predictors as established economic causes. COVID-period stimulus and loan forbearance, CECL changes, the First Republic acquisition, and one-time income/expense remain unadjusted. A dollar PPNR series also reflects growth in bank size. Selecting among 36 candidates can overfit even with chronological cross-validation; the single short holdout does not establish stability. Wholesale is broader than C&I, and non-card consumer is broader than mortgage.

## Inspectable outputs

- `training_lag_correlations.csv`: training-sample Pearson correlations; descriptive, with no causal or significance claim.
- `expanding_window_scores.csv`: all candidate cross-validation errors and benchmark comparisons.
- `selected_univariate_models.csv`: selected feature, intercept, slope, holdout error and diagnostics for negative predictions or extrapolation.
- `holdout_predictions.csv`: quarter-level actuals, predictions and mean benchmarks.
- `lagged_analysis_panel.csv`: exact target/feature inputs used.
- `pattern_summary.json`: machine-readable scope, results and caveats.

These unconstrained regressions are diagnostic only. Do not feed their equations into the nine-quarter CET1 engine yet. No macroeconomic breaking point has been estimated. Next: inspect structural breaks and exceptional items, compare regime stability and economically sensible signs, then specify parsimonious portfolio models with meaningful stress behavior. The bundled runtime lacks Matplotlib and notebook tooling, so this pass saves reproducible Python and CSV outputs without chart or notebook artifacts.

Source lineage is retained in `../DATA_GUIDE.md`, `../data/source_manifest.json`, and `../data/jpm_value_provenance.csv`. The source panel is `../data/model_fed_aligned_quarterly.csv` with `../data/fed_macro_historical.csv` for lag seeds.
