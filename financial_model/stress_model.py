"""Reproducible, deliberately scoped JPM macro-to-capital research model."""
from dataclasses import dataclass, asdict, replace
from pathlib import Path
import argparse
import hashlib
import json
import numpy as np
import pandas as pd
from scipy.optimize import lsq_linear, minimize
from cet1_engine import StartingPosition, Quarter, project, summary
from reverse_stress import first_breach

ROOT = Path(__file__).resolve().parent
PORTFOLIOS = ['card', 'consumer_ex_card', 'wholesale']
FEATURES = ['unemployment', 'gdp_contraction', 'house_decline', 'cre_decline', 'credit_spread']


@dataclass(frozen=True)
class Assumptions:
    threshold: float = .10  # Research threshold, not a regulatory requirement.
    tax_rate: float = .25
    distributions: float = 0.0  # USD bn / quarter, inclusive of preferred payouts if supplied.
    rwa_growth: float = 0.0
    reserve_quarters: int = 4
    other_loss: float = 0.0  # First-quarter incremental pretax loss.
    max_severity: float = 4.0

    def validate(self):
        if not all(np.isfinite(v) for v in asdict(self).values()):
            raise ValueError('Assumptions must be finite')
        if not 0 < self.threshold < 1 or not 0 <= self.tax_rate <= 1:
            raise ValueError('Threshold/tax rate must be decimal fractions')
        if self.distributions < 0 or self.other_loss < 0 or self.rwa_growth <= -1:
            raise ValueError('Invalid capital assumptions')
        if self.reserve_quarters not in (1, 2, 3, 4) or not 0 < self.max_severity <= 10:
            raise ValueError('Reserve horizon must be 1–4; severity must be in (0,10]')


def read_panel(name):
    df = pd.read_csv(ROOT / 'data' / name).set_index('quarter')
    if df.index.has_duplicates or not df.index.is_monotonic_increasing:
        raise ValueError(f'Invalid quarter index: {name}')
    expected = pd.period_range(df.index[0], df.index[-1], freq='Q').astype(str)
    if list(df.index) != list(expected):
        raise ValueError(f'Missing quarters: {name}')
    return df


def macro_features(macro, lag):
    """Higher values always mean greater stress; signs are imposed, not discovered."""
    f = pd.DataFrame(index=macro.index)
    f['unemployment'] = macro.unemployment_pct
    f['gdp_contraction'] = -macro.real_gdp_growth_qoq_saar_pct
    f['house_decline'] = -100 * macro.hpi_index.pct_change(fill_method=None)
    f['cre_decline'] = -100 * macro.cre_price_index.pct_change(fill_method=None)
    f['credit_spread'] = macro.bbb_spread_bps / 100
    return f.shift(lag)


def fit(x, y, alpha):
    """Training-only standardization and nonnegative ridge slopes; free intercept."""
    mean, scale = x.mean(axis=0), x.std(axis=0)
    scale = np.where(scale < 1e-8, 1., scale)
    z = (x - mean) / scale
    design = np.column_stack([np.ones(len(x)), z])
    penalty = np.column_stack([np.zeros(x.shape[1]), np.sqrt(alpha)*np.eye(x.shape[1])])
    result = lsq_linear(np.vstack([design, penalty]), np.r_[y, np.zeros(x.shape[1])],
                        bounds=(np.r_[-np.inf, np.zeros(x.shape[1])], np.full(x.shape[1]+1, np.inf)))
    if not result.success:
        raise RuntimeError(result.message)
    return dict(mean=mean.tolist(), scale=scale.tolist(), coefficients=result.x.tolist(),
                minimum=x.min(axis=0).tolist(), maximum=x.max(axis=0).tolist())


def predict(model, x):
    c = np.array(model['coefficients'])
    return c[0] + ((np.asarray(x)-model['mean'])/model['scale']) @ c[1:]


def calibrate(bank, macro, out):
    targets = {p: bank[f'{p}_nco_rate_annualized_decimal'] for p in PORTFOLIOS}
    # Negative margin permits the same positive stress coefficient constraint.
    targets['ppnr'] = -bank.ppnr_gaap_proxy_usd_bn / bank.total_avg_retained_loans_usd_bn
    models, metrics, predictions, cv_rows = {}, [], [], []
    for target, yseries in targets.items():
        candidates = []
        for lag in (0, 1, 2):
            x = macro_features(macro, lag).loc[bank.index].to_numpy()
            y = yseries.to_numpy()
            ntrain = int((bank.index <= '2023Q4').sum())
            if not np.isfinite(x).all() or not np.isfinite(y).all():
                raise ValueError('Incomplete calibration data')
            for alpha in (.1, 1., 10., 100.):
                errors = []
                for i in range(20, ntrain):
                    m = fit(x[:i], y[:i], alpha)
                    errors.append(float(predict(m, x[i])-y[i]))
                score = float(np.sqrt(np.mean(np.square(errors))))
                candidates.append((score, lag, alpha))
                cv_rows.append(dict(target=target, lag=lag, alpha=alpha, cv_rmse=score))
        score, lag, alpha = min(candidates)
        x = macro_features(macro, lag).loc[bank.index].to_numpy()
        y = yseries.to_numpy()
        evaluation = fit(x[:ntrain], y[:ntrain], alpha)
        raw = predict(evaluation, x[ntrain:])
        estimated = np.clip(raw, 0, 1) if target != 'ppnr' else raw
        benchmark = np.repeat(y[:ntrain].mean(), len(estimated))
        rmse = float(np.sqrt(np.mean((estimated-y[ntrain:])**2)))
        mean_rmse = float(np.sqrt(np.mean((benchmark-y[ntrain:])**2)))
        metrics.append(dict(target=target, lag=lag, alpha=alpha, cv_rmse=score,
                            holdout_rmse=rmse, mean_holdout_rmse=mean_rmse,
                            beats_mean=rmse < mean_rmse, train_n=ntrain, holdout_n=len(estimated)))
        for q, a, p, b in zip(bank.index[ntrain:], y[ntrain:], estimated, benchmark):
            predictions.append(dict(quarter=q, target=target, actual=float(a), predicted=float(p), mean=float(b)))
        # Freeze selection, then refit for the 2025Q4-anchored scenario exercise.
        models[target] = dict(**fit(x, y, alpha), lag=lag, alpha=alpha,
                              evaluation_model=evaluation, fitted_through=bank.index[-1])
    pd.DataFrame(metrics).to_csv(out/'validation.csv', index=False)
    pd.DataFrame(predictions).to_csv(out/'holdout_predictions.csv', index=False)
    pd.DataFrame(cv_rows).to_csv(out/'calibration_search.csv', index=False)
    (out/'models.json').write_text(json.dumps(models, indent=2), encoding='utf-8')
    return models, metrics


class StressModel:
    def __init__(self, bank, macro, baseline, adverse, models, assumptions):
        assumptions.validate()
        self.bank, self.macro, self.baseline, self.adverse = bank, macro, baseline, adverse
        self.models, self.assumptions = models, assumptions
        self._cache = {}
        self.start = bank.iloc[-1]
        if bank.index[-1] != '2025Q4' or baseline.index[0] != '2026Q1':
            raise ValueError('This exercise requires a 2025Q4 start and 2026Q1 scenario')
        if list(baseline.index) != list(adverse.index) or len(baseline) < 13:
            raise ValueError('Matching 13-quarter scenarios required for reserve lookahead')

    def scenario(self, severity):
        """Three multipliers: recession, property, financial stress. 0=base, 1=Fed adverse.

        Positive index paths use geometric interpolation. GDP and other rate paths
        use linear interpolation. These are scenario assumptions, not forecasts.
        """
        s = np.asarray(severity, dtype=float)
        if s.shape != (3,) or not np.isfinite(s).all() or (s < 0).any():
            raise ValueError('Three finite nonnegative severity multipliers required')
        path = self.baseline.copy()
        groups = [(['unemployment_pct', 'real_gdp_growth_qoq_saar_pct', 'short_rate_pct', 'treasury_10y_pct'], s[0]),
                  (['hpi_index', 'cre_price_index'], s[1]),
                  (['bbb_spread_bps', 'equity_price_index', 'vix'], s[2])]
        for columns, amount in groups:
            for col in columns:
                b, a = self.baseline[col], self.adverse[col]
                path[col] = b * (a/b)**amount if col.endswith('index') else b+amount*(a-b)
        path['bbb_corporate_yield_pct'] = path.treasury_10y_pct + path.bbb_spread_bps/100
        path['term_spread_pp'] = path.treasury_10y_pct-path.short_rate_pct
        previous = float(self.macro.equity_price_index.iloc[-1])
        path['equity_return_qoq_decimal'] = path.equity_price_index / np.r_[previous, path.equity_price_index.iloc[:-1]] - 1
        if (path.unemployment_pct > 100).any() or (path.unemployment_pct < 0).any() or (path.real_gdp_growth_qoq_saar_pct <= -100).any() or (path.bbb_spread_bps < 0).any():
            raise ValueError('Scenario outside economic bounds')
        return path

    def run(self, severity, assumptions=None):
        a = assumptions or self.assumptions
        a.validate()
        key = (tuple(float(v) for v in severity), a)
        if key in self._cache:
            return self._cache[key]
        path = self.scenario(severity)
        history = pd.concat([self.macro, path])
        projected, diagnostics = {}, {}
        for target, model in self.models.items():
            x = macro_features(history, model['lag']).loc[path.index].to_numpy()
            if not np.isfinite(x).all():
                raise ValueError('Non-finite scenario features')
            raw = predict(model, x)
            projected[target] = np.clip(raw, 0, 1) if target != 'ppnr' else -raw*self.start.total_avg_retained_loans_usd_bn
            diagnostics[target] = dict(extrapolated_quarters=int(np.any((x < model['minimum']) | (x > model['maximum']), axis=1).sum()),
                                       clipped_quarters=int(((raw < 0) | (raw > 1)).sum()) if target != 'ppnr' else 0)
        nco = sum(projected[p]*self.start[f'{p}_avg_loans_usd_bn']/4 for p in PORTFOLIOS)
        start = StartingPosition(float(self.start.cet1_capital_usd_bn), float(self.start.rwa_standardized_usd_bn),
                                 float(self.start.loan_allowance_close_usd_bn))
        quarters = []
        for i, q in enumerate(path.index[:9]):
            # Reserve proxy: no release below opening stock; next 1–4 quarters' losses.
            reserve = max(start.allowance, float(nco[i+1:i+1+a.reserve_quarters].sum()))
            quarters.append(Quarter(q, float(projected['ppnr'][i]), float(nco[i]), reserve,
                                    a.other_loss if i == 0 else 0., a.distributions, 0., 0., a.rwa_growth))
        rows = project(start, quarters, a.threshold, a.tax_rate)
        for i, row in enumerate(rows):
            for p in PORTFOLIOS:
                row[f'{p}_nco'] = float(projected[p][i]*self.start[f'{p}_avg_loans_usd_bn']/4)
        result = summary(rows, a.threshold)
        result.update(total_nco=float(nco[:9].sum()), total_ppnr=float(projected['ppnr'][:9].sum()),
                      starting_ratio=start.cet1/start.rwa, diagnostics=diagnostics)
        self._cache[key] = (rows, result, path)
        return self._cache[key]


def shock_vector(path, start):
    """Identical nine-quarter level-change definition for history and candidate paths."""
    p = path.iloc[:9]
    return np.array([max(0., float(p.unemployment_pct.max()-start.unemployment_pct)),
                     max(0., float(-100*np.log(p.hpi_index.min()/start.hpi_index))),
                     max(0., float((p.bbb_spread_bps.max()-start.bbb_spread_bps)/100))])


def reverse_search(engine, out):
    a = engine.assumptions
    scalar = first_breach(lambda s: engine.run([s]*3)[1]['minimum_cet1_ratio'],
                          a.threshold, a.max_severity, steps=120)
    historical = np.array([shock_vector(engine.macro.iloc[i+1:i+10], engine.macro.iloc[i])
                           for i in range(len(engine.macro)-9)])
    center, scales = historical.mean(axis=0), historical.std(axis=0)
    scales = np.maximum(scales, 1e-6)
    covariance = np.cov(((historical-center)/scales).T)
    covariance = .8*covariance + .2*np.eye(3)
    inverse = np.linalg.inv(covariance)

    def distance(s):
        z = (shock_vector(engine.scenario(s), engine.macro.iloc[-1])-center)/scales
        return float(z @ inverse @ z)

    def constraint(s):
        return a.threshold-engine.run(s)[1]['minimum_cet1_ratio']

    candidates, attempts = [], []
    base_breached = constraint(np.zeros(3)) >= 0
    for seed in ([0.,0.,0.], [1.,1.,1.], [a.max_severity]*3,
                 [a.max_severity,0.,0.], [0.,a.max_severity,0.], [0.,0.,a.max_severity]):
        r = minimize(distance, seed, method='SLSQP', bounds=[(0,a.max_severity)]*3,
                     constraints=[{'type':'ineq', 'fun':constraint}], options={'maxiter':100, 'ftol':1e-9})
        feasible = bool(np.isfinite(r.x).all() and constraint(r.x) >= -1e-8)
        attempts.append(dict(seed=seed, converged=bool(r.success), feasible=feasible, message=str(r.message)))
        if feasible:
            candidates.append((distance(r.x), r.x))
    multivariate = dict(status='no_feasible_solution_found', attempts=attempts,
                        caveat='Local bounded search; neither global optimality nor infeasibility is proved.')
    if candidates:
        d2, best = min(candidates, key=lambda c:c[0])
        rows, result, path = engine.run(best)
        pd.DataFrame(rows).to_csv(out/'multivariate_capital.csv', index=False)
        path.to_csv(out/'multivariate_macro.csv')
        multivariate.update(status='baseline_already_breached' if base_breached else 'feasible_local_solution',
                            severity=best.tolist(), mahalanobis_distance=float(np.sqrt(d2)),
                            shock_vector=shock_vector(path,engine.macro.iloc[-1]).tolist(), **result)
    if scalar['severity'] is not None:
        rows, _, path = engine.run([scalar['severity']]*3)
        pd.DataFrame(rows).to_csv(out/'scalar_reverse_capital.csv', index=False)
        path.to_csv(out/'scalar_reverse_macro.csv')
    return dict(scalar=scalar, multivariate=multivariate,
                covariance=dict(features=['unemployment rise pp','house price log decline percent','BBB spread rise pp'],
                                windows=len(historical), horizon=9, center=center.tolist(), scales=scales.tolist(),
                                regularized_standardized_covariance=covariance.tolist(),
                                caveat='Overlapping revised-data historical windows; distance is not a probability or return period.'))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT/'results')
    parser.add_argument('--threshold', type=float, default=.10)
    parser.add_argument('--distributions', type=float, default=0.)
    parser.add_argument('--rwa-growth', type=float, default=0.)
    parser.add_argument('--other-loss', type=float, default=0.)
    parser.add_argument('--max-severity', type=float, default=4.)
    args = parser.parse_args(argv)
    a = Assumptions(threshold=args.threshold, distributions=args.distributions,
                    rwa_growth=args.rwa_growth, other_loss=args.other_loss, max_severity=args.max_severity)
    a.validate()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    bank = read_panel('model_fed_aligned_quarterly.csv')
    macro = read_panel('fed_macro_historical.csv')
    models, metrics = calibrate(bank, macro, out)
    engine = StressModel(bank, macro, read_panel('fed_macro_baseline.csv'), read_panel('fed_macro_adverse.csv'), models, a)
    scenarios = {}
    for name, severity in [('baseline',0.), ('adverse',1.), ('double_adverse',2.)]:
        rows, result, path = engine.run([severity]*3)
        pd.DataFrame(rows).to_csv(out/f'{name}_capital.csv', index=False)
        path.to_csv(out/f'{name}_macro.csv')
        scenarios[name] = result
    reverse = reverse_search(engine, out)
    sensitivities = []
    for dist in (0., 3., 6.):
        for growth in (0., .01):
            for reserve in (1, 4):
                _, result, _ = engine.run([1.]*3, replace(a, distributions=dist, rwa_growth=growth, reserve_quarters=reserve))
                sensitivities.append(dict(distributions=dist, rwa_growth=growth, reserve_quarters=reserve,
                                          minimum_cet1_ratio=result['minimum_cet1_ratio']))
    pd.DataFrame(sensitivities).to_csv(out/'sensitivities.csv', index=False)
    targets = pd.read_csv(ROOT/'data/fed_jpm_validation_targets.csv')
    target = targets[(targets.exercise_name == '2026 Stress Test') & (targets.scenario_id == 3)]
    if len(target) != 1:
        raise ValueError('Expected exactly one Fed exercise/scenario target')
    target = target.iloc[0]
    benchmark = dict(status='context_only_not_like_for_like_validation',
                     fed_minimum=float(target.common_equity_tier1_min_rat/100),
                     model_minimum=scenarios['adverse']['minimum_cet1_ratio'],
                     gap_percentage_points=100*(scenarios['adverse']['minimum_cet1_ratio']-target.common_equity_tier1_min_rat/100),
                     fed_start=float(target.common_equity_tier1_actual_rat/100),
                     model_start=scenarios['adverse']['starting_ratio'],
                     fed_total_loan_losses=float(target.loss_total_loan_amt), model_total_loan_losses=scenarios['adverse']['total_nco'],
                     fed_ppnr=float(target.revenue_preprovision_net_amt), model_ppnr=scenarios['adverse']['total_ppnr'])
    result = dict(assumptions=asdict(a), validation=metrics, scenarios=scenarios, reverse_search=reverse,
                  fed_comparison=benchmark, input_hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                      for p in [ROOT/'data'/f for f in ['model_fed_aligned_quarterly.csv','fed_macro_historical.csv',
                               'fed_macro_baseline.csv','fed_macro_adverse.csv','fed_jpm_validation_targets.csv']]})
    (out/'results.json').write_text(json.dumps(result, indent=2, allow_nan=False), encoding='utf-8')
    from report import write_report
    write_report(result, out)
    print(json.dumps(dict(scenarios={k:v['minimum_cet1_ratio'] for k,v in scenarios.items()},
                          scalar=reverse['scalar'], multivariate=reverse['multivariate']['status'], report=str(out/'report.html')), indent=2))
    return result


if __name__ == '__main__':
    main()
