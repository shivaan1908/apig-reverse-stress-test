"""Exploratory lag analysis and chronological univariate regression benchmark.

This does not calibrate the capital stress engines or establish causal effects.
"""
from pathlib import Path
import json
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'analysis'
TARGETS = ['card_nco_rate_annualized_decimal', 'wholesale_nco_rate_annualized_decimal',
           'consumer_ex_card_nco_rate_annualized_decimal', 'ppnr_gaap_proxy_usd_bn']
DRIVERS = ['unemployment_pct', 'real_gdp_growth_qoq_saar_pct', 'hpi_growth_qoq_decimal',
           'cre_growth_qoq_decimal', 'short_rate_pct', 'term_spread_pp',
           'bbb_spread_bps', 'equity_return_qoq_decimal', 'vix']


def fit_predict(x_train, y_train, x_test):
    design = np.column_stack([np.ones(len(x_train)), x_train])
    coefficient = np.linalg.lstsq(design, y_train, rcond=None)[0]
    return coefficient, coefficient[0] + coefficient[1] * x_test


def main():
    OUT.mkdir(exist_ok=True)
    data = pd.read_csv(ROOT / 'data/model_fed_aligned_quarterly.csv').set_index('quarter')
    macro = pd.read_csv(ROOT / 'data/fed_macro_historical.csv').set_index('quarter')
    if data.index.duplicated().any() or not data.index.is_monotonic_increasing:
        raise ValueError('Bank-quarter index must be unique and chronological')
    for field, source in [('hpi', 'hpi_index'), ('cre', 'cre_price_index')]:
        macro[f'{field}_growth_qoq_decimal'] = macro[source]/macro[source].shift(1)-1
    # Shift complete macro history before joining, preserving the pre-2014 lag seeds.
    features = pd.DataFrame(index=macro.index)
    for driver in DRIVERS:
        for lag in range(4):
            features[f'{driver}_lag{lag}'] = macro[driver].shift(lag)
    panel = data[TARGETS].join(features, validate='one_to_one')
    panel.to_csv(OUT / 'lagged_analysis_panel.csv')
    training = panel.loc[panel.index <= '2023Q4']
    holdout = panel.loc[panel.index >= '2024Q1']
    correlations, scores, selected, predictions = [], [], [], []
    for target in TARGETS:
        for feature in features:
            pair = training[[target, feature]].dropna()
            correlations.append(dict(target=target, feature=feature, sample='2014Q1-2023Q4 training only',
                                     n=len(pair), pearson=pair[target].corr(pair[feature])))
            # Expanding origin: initial 20 quarters; one-quarter predictions through 2023Q4.
            residuals, benchmark_residuals = [], []
            for i in range(20, len(training)):
                past = training.iloc[:i][[target,feature]].dropna()
                next_row = training.iloc[i]
                if pd.isna(next_row[feature]) or pd.isna(next_row[target]) or len(past) < 16:
                    continue
                _, prediction = fit_predict(past[feature].to_numpy(), past[target].to_numpy(), np.array([next_row[feature]]))
                residuals.append(float(prediction[0]-next_row[target]))
                benchmark_residuals.append(float(past[target].mean()-next_row[target]))
            if residuals:
                scores.append(dict(target=target, feature=feature, cv_quarters=len(residuals),
                                   cv_rmse=float(np.sqrt(np.mean(np.square(residuals)))),
                                   mean_benchmark_cv_rmse=float(np.sqrt(np.mean(np.square(benchmark_residuals))))))
        candidates = sorted([r for r in scores if r['target'] == target], key=lambda r:r['cv_rmse'])
        best = candidates[0]
        feature = best['feature']
        train = training[[target,feature]].dropna()
        test = holdout[[target,feature]].dropna()
        coefficient, predicted = fit_predict(train[feature].to_numpy(), train[target].to_numpy(), test[feature].to_numpy())
        actual = test[target].to_numpy()
        baseline = np.repeat(train[target].mean(), len(test))
        rmse = float(np.sqrt(np.mean((predicted-actual)**2)))
        baseline_rmse = float(np.sqrt(np.mean((baseline-actual)**2)))
        selected.append(dict(**best, intercept=float(coefficient[0]), slope=float(coefficient[1]),
                             train_n=len(train), holdout_n=len(test), holdout_rmse=rmse,
                             mean_benchmark_holdout_rmse=baseline_rmse,
                             beats_mean_holdout=rmse < baseline_rmse,
                             negative_holdout_predictions=int((predicted<0).sum()),
                             feature_outside_training_range=int(((test[feature]<train[feature].min())|(test[feature]>train[feature].max())).sum())))
        for quarter,a,p,b in zip(test.index,actual,predicted,baseline):
            predictions.append(dict(quarter=quarter,target=target,actual=a,prediction=p,mean_benchmark=b))
    pd.DataFrame(correlations).to_csv(OUT/'training_lag_correlations.csv',index=False)
    pd.DataFrame(scores).to_csv(OUT/'expanding_window_scores.csv',index=False)
    pd.DataFrame(selected).to_csv(OUT/'selected_univariate_models.csv',index=False)
    pd.DataFrame(predictions).to_csv(OUT/'holdout_predictions.csv',index=False)
    result = dict(training_period='2014Q1-2023Q4', holdout_period='2024Q1-2025Q4',
                  candidates_per_target=36, selected_models=selected,
                  caveats=['Latest source vintages, not point-in-time data',
                           'Same-quarter macro values are not necessarily available when predicting a quarter',
                           'COVID, CECL, acquisitions and exceptional income remain unadjusted',
                           'Only one held-out eight-quarter period; no causal inference',
                           'Unconstrained equations are diagnostic only; never feed directly to stress engine'])
    (OUT/'pattern_summary.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(pd.DataFrame(selected)[['target','feature','holdout_rmse','mean_benchmark_holdout_rmse','beats_mean_holdout']].to_string(index=False))


if __name__ == '__main__':
    main()
