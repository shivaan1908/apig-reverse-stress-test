"""Independent report calculations: deliberately does not import the model engine."""
from pathlib import Path
import json
import hashlib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
OUT = ROOT/'report_evidence'
OUT.mkdir(exist_ok=True)
r = json.loads((ROOT/'results/results.json').read_text())
models = json.loads((ROOT/'results/models.json').read_text())
bank = pd.read_csv(ROOT/'data/model_fed_aligned_quarterly.csv').set_index('quarter')
history = pd.read_csv(ROOT/'data/fed_macro_historical.csv').set_index('quarter')
start = bank.iloc[-1]
checks = []


def check(name, actual, expected, atol=1e-9):
    error = float(np.max(np.abs(np.asarray(actual)-np.asarray(expected))))
    passed = bool(np.allclose(actual,expected,atol=atol,rtol=0))
    checks.append(dict(check=name, passed=passed, max_absolute_error=error))
    if not passed:
        raise AssertionError(name)


def inputs(macro, lag, index):
    a = np.column_stack([macro.unemployment_pct, -macro.real_gdp_growth_qoq_saar_pct,
                         -100*(macro.hpi_index/macro.hpi_index.shift(1)-1),
                         -100*(macro.cre_price_index/macro.cre_price_index.shift(1)-1),
                         macro.bbb_spread_bps/100])
    return pd.DataFrame(a,index=macro.index).shift(lag).loc[index].to_numpy()


def equation(m,x):
    c = np.asarray(m['coefficients'])
    return c[0]+np.sum(((x-m['mean'])/m['scale'])*c[1:],axis=1)


hashes = {name:hashlib.sha256((ROOT/'data'/name).read_bytes()).hexdigest()==value for name,value in r['input_hashes'].items()}
assert all(hashes.values())
assert not bank.index.has_duplicates
assert list(bank.index)==list(pd.period_range('2014Q1','2025Q4',freq='Q').astype(str))
check('Portfolio loan balances sum to retained loans',bank[[f'{p}_avg_loans_usd_bn' for p in ['card','consumer_ex_card','wholesale']]].sum(axis=1),bank.total_avg_retained_loans_usd_bn,atol=.0021)
scenario_summary, paths, bridges, portfolio = [], [], [], []
for name in r['scenarios']:
    macro = pd.read_csv(ROOT/f'results/{name}_macro.csv').set_index('quarter')
    combined = pd.concat([history,macro])
    rates = {}
    for target,m in models.items():
        y = equation(m,inputs(combined,m['lag'],macro.index))
        rates[target] = np.clip(y,0,1) if target!='ppnr' else -y*start.total_avg_retained_loans_usd_bn
    nco = sum(rates[p]*start[f'{p}_avg_loans_usd_bn']/4 for p in ['card','consumer_ex_card','wholesale'])
    allowance = np.array([max(start.loan_allowance_close_usd_bn,sum(nco[i+1:i+5])) for i in range(9)])
    provision = nco[:9]+allowance-np.r_[start.loan_allowance_close_usd_bn,allowance[:-1]]
    pretax = rates['ppnr'][:9]-provision
    tax = np.maximum(pretax,0)*.25
    capital = start.cet1_capital_usd_bn+np.cumsum(pretax-tax)
    ratios = capital/start.rwa_standardized_usd_bn
    saved = pd.read_csv(ROOT/f'results/{name}_capital.csv')
    for field,calculated in [('ppnr',rates['ppnr'][:9]),('net_charge_offs',nco[:9]),('ending_allowance',allowance),('provisions',provision),('tax',tax),('ending_cet1',capital),('cet1_ratio',ratios)]:
        check(f'{name}: independent {field}',calculated,saved[field])
    check(f'{name}: summary minimum',ratios.min(),r['scenarios'][name]['minimum_cet1_ratio'])
    row=dict(scenario=name,starting_cet1_pct=100*start.cet1_capital_usd_bn/start.rwa_standardized_usd_bn,
             projected_minimum_pct=100*ratios.min(),minimum_including_start_pct=100*min(ratios.min(),start.cet1_capital_usd_bn/start.rwa_standardized_usd_bn),
             terminal_cet1_pct=100*ratios[-1],total_nco=float(nco[:9].sum()),total_ppnr=float(rates['ppnr'][:9].sum()),
             provisions=float(provision.sum()),pretax=float(pretax.sum()),tax=float(tax.sum()),
             ending_capital=float(capital[-1]),reserve_increase=float(allowance[-1]-start.loan_allowance_close_usd_bn))
    scenario_summary.append(row)
    paths.append(dict(scenario=name,quarter='2025Q4',cet1_pct=row['starting_cet1_pct'],capital=float(start.cet1_capital_usd_bn),rwa=float(start.rwa_standardized_usd_bn)))
    for i,q in enumerate(macro.index[:9]):
        paths.append(dict(scenario=name,quarter=q,cet1_pct=float(100*ratios[i]),capital=float(capital[i]),rwa=float(start.rwa_standardized_usd_bn)))
    for p in ['card','consumer_ex_card','wholesale']:
        portfolio.append(dict(scenario=name,portfolio=p,exposure=float(start[f'{p}_avg_loans_usd_bn']),nco=float((rates[p][:9]*start[f'{p}_avg_loans_usd_bn']/4).sum())))
    if name=='adverse':
        bridges=saved.to_dict('records')

validation=[]
saved_holdout=pd.read_csv(ROOT/'results/holdout_predictions.csv')
for target,m in models.items():
    index=bank.index[bank.index>='2024Q1']
    x=inputs(history,m['lag'],index)
    y=equation(m['evaluation_model'],x)
    if target!='ppnr':
        y=np.clip(y,0,1)
        actual=bank.loc[index,f'{target}_nco_rate_annualized_decimal'].to_numpy()
        train=bank.loc[bank.index<='2023Q4',f'{target}_nco_rate_annualized_decimal']
    else:
        full=-bank.ppnr_gaap_proxy_usd_bn/bank.total_avg_retained_loans_usd_bn
        actual=full.loc[index].to_numpy()
        train=full.loc[full.index<='2023Q4']
    subset=saved_holdout[saved_holdout.target==target].set_index('quarter').loc[index]
    check(f'{target}: independently predicted holdout',y,subset.predicted)
    check(f'{target}: actual holdout',actual,subset.actual)
    rmse=float(np.sqrt(np.mean((y-actual)**2)))
    benchmark=float(np.sqrt(np.mean((train.mean()-actual)**2)))
    original=next(v for v in r['validation'] if v['target']==target)
    check(f'{target}: holdout RMSE',rmse,original['holdout_rmse'])
    check(f'{target}: mean benchmark',benchmark,original['mean_holdout_rmse'])
    validation.append(dict(target=target,lag=m['lag'],alpha=m['alpha'],rmse_pp=100*rmse,benchmark_rmse_pp=100*benchmark,
                           relative_rmse_change_pct=100*(rmse/benchmark-1)))

fed=pd.read_csv(ROOT/'data/fed_jpm_validation_targets.csv')
fed=fed[(fed.exercise_name=='2026 Stress Test')&(fed.scenario_id==3)].iloc[0]
adverse=next(s for s in scenario_summary if s['scenario']=='adverse')
baseline=next(s for s in scenario_summary if s['scenario']=='baseline')
decomposition=[dict(component='PPNR difference',amount=adverse['total_ppnr']-fed.revenue_preprovision_net_amt),
               dict(component='Provision difference',amount=fed.provision_amt-adverse['provisions']),
               dict(component='Securities loss omitted',amount=fed.loss_securities_amt),
               dict(component='Trading/counterparty loss omitted',amount=fed.loss_trading_counterparty_amt),
               dict(component='Other losses omitted',amount=fed.loss_other_amt)]
# Fed published component totals are rounded to one decimal billion.
check('Fed pretax comparison reconciles within published rounding',sum(x['amount'] for x in decomposition),adverse['pretax']-fed.income_pretax_net_amt,atol=.15)
sens=pd.read_csv(ROOT/'results/sensitivities.csv')
for i,s in sens.iterrows():
    pretax=np.array([v['pretax_income'] for v in bridges])
    cap=start.cet1_capital_usd_bn+np.cumsum(pretax-np.maximum(pretax,0)*.25-s.distributions)
    rwa=start.rwa_standardized_usd_bn*(1+s.rwa_growth)**np.arange(1,10)
    # All tested next-quarter reserves are below the opening allowance in this path.
    check(f'Sensitivity {i}: independently recomputed minimum',(cap/rwa).min(),s.minimum_cet1_ratio)

out=dict(prepared_date='2026-11-26',hashes_match=hashes,checks=checks,start={k:float(start[k]) for k in ['cet1_capital_usd_bn','rwa_standardized_usd_bn','loan_allowance_close_usd_bn','total_avg_retained_loans_usd_bn']},
         scenarios=scenario_summary,capital_paths=paths,portfolios=portfolio,validation=validation,
         adverse_bridge=bridges,sensitivities=sens.to_dict('records'),fed= {k:float(fed[k]) for k in ['common_equity_tier1_actual_rat','common_equity_tier1_min_rat','common_equity_tier1_end_rat','loss_total_loan_amt','revenue_preprovision_net_amt','provision_amt','loss_securities_amt','loss_trading_counterparty_amt','loss_other_amt','income_pretax_net_amt']},
         pretax_gap_decomposition=decomposition,
         comparisons=dict(nco_below_fed_pct=100*(1-adverse['total_nco']/fed.loss_total_loan_amt),
                          ppnr_above_fed_pct=100*(adverse['total_ppnr']/fed.revenue_preprovision_net_amt-1),
                          adverse_vs_baseline_terminal_pp=adverse['terminal_cet1_pct']-baseline['terminal_cet1_pct'],
                          adverse_vs_baseline_minimum_bps=100*(adverse['projected_minimum_pct']-baseline['projected_minimum_pct'])))
(OUT/'audit.json').write_text(json.dumps(out,indent=2,allow_nan=False),encoding='utf-8')
pd.DataFrame(checks).to_csv(OUT/'checks.csv',index=False)
print(json.dumps({k:v for k,v in out.items() if k not in ['capital_paths','adverse_bridge','checks','sensitivities']},indent=2))
print(f'Independent checks passed: {len(checks)}')
