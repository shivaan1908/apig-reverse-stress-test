import unittest
import json
import tempfile
from pathlib import Path
import numpy as np
from dataclasses import replace
from stress_model import Assumptions, StressModel, read_panel, fit, predict, macro_features, shock_vector, reverse_search, PORTFOLIOS


class StressTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank = read_panel('model_fed_aligned_quarterly.csv')
        cls.macro = read_panel('fed_macro_historical.csv')
        x = macro_features(cls.macro, 1).loc[cls.bank.index].to_numpy()
        cls.models = {}
        for p in PORTFOLIOS:
            cls.models[p] = dict(**fit(x, cls.bank[f'{p}_nco_rate_annualized_decimal'].to_numpy(), 10), lag=1)
        cls.models['ppnr'] = dict(**fit(x, (-cls.bank.ppnr_gaap_proxy_usd_bn/cls.bank.total_avg_retained_loans_usd_bn).to_numpy(),10),lag=1)
        cls.engine = StressModel(cls.bank,cls.macro,read_panel('fed_macro_baseline.csv'),read_panel('fed_macro_adverse.csv'),cls.models,Assumptions())

    def test_sign_constraint_and_training_scaling(self):
        x = np.arange(40.).reshape(20,2)
        m = fit(x, -x[:,0], .1)
        self.assertTrue((np.array(m['coefficients'][1:]) >= 0).all())
        self.assertTrue(np.allclose(m['mean'], x.mean(axis=0)))
        self.assertTrue(np.isfinite(predict(m,np.array([[100.,101.]]))).all())

    def test_scenario_endpoints(self):
        for s, expected in [(0,self.engine.baseline),(1,self.engine.adverse)]:
            actual = self.engine.scenario([s]*3)
            for field in ['hpi_index','cre_price_index','equity_price_index','unemployment_pct','bbb_spread_bps']:
                np.testing.assert_allclose(actual[field],expected[field])
        self.assertTrue((self.engine.scenario([4]*3).hpi_index > 0).all())

    def test_bridge_and_distribution_sensitivity(self):
        base, result, _ = self.engine.run([1]*3)
        json.dumps(result, allow_nan=False)
        paid, _, _ = self.engine.run([1]*3,replace(Assumptions(),distributions=3))
        self.assertEqual(len(base),9)
        for i,(b,p) in enumerate(zip(base,paid)):
            self.assertAlmostEqual(b['ending_cet1']-p['ending_cet1'],3*(i+1))
            self.assertAlmostEqual(sum(b[f'{k}_nco'] for k in PORTFOLIOS), b['net_charge_offs'])
        self.assertAlmostEqual(sum(r['provisions'] for r in base),sum(r['net_charge_offs'] for r in base)+base[-1]['ending_allowance']-self.bank.iloc[-1].loan_allowance_close_usd_bn)

    def test_lag_has_no_future_leakage(self):
        original = macro_features(self.macro,2)
        changed = self.macro.copy()
        changed.loc['2025Q4','unemployment_pct'] = 99
        np.testing.assert_allclose(original.iloc[-1],macro_features(changed,2).iloc[-1])

    def test_shock_definition_and_bounds(self):
        start = self.macro.iloc[-1]
        constant = self.macro.iloc[-9:].copy()
        for col in ['unemployment_pct','hpi_index','bbb_spread_bps']:
            constant[col] = start[col]
        np.testing.assert_allclose(shock_vector(constant,start),[0,0,0])
        with self.assertRaises(ValueError):
            self.engine.scenario([float('nan')]*3)
        with self.assertRaises(ValueError):
            Assumptions(threshold=10).validate()

    def test_reverse_search_known_crossing(self):
        # A known responsive fixture tests solver branches independently of fit quality.
        models = {k:dict(v,lag=0) for k,v in self.models.items()}
        models['ppnr'] = dict(models['ppnr'],coefficients=[-.01,.005,0,0,0,0])
        fixture = StressModel(self.bank,self.macro,self.engine.baseline,self.engine.adverse,models,Assumptions())
        baseline = fixture.run([0]*3)[1]['minimum_cet1_ratio']
        adverse = fixture.run([1]*3)[1]['minimum_cet1_ratio']
        self.assertLess(adverse, baseline)
        assumptions = replace(Assumptions(), threshold=(baseline+adverse)/2, max_severity=1)
        engine = StressModel(self.bank,self.macro,self.engine.baseline,self.engine.adverse,models,assumptions)
        with tempfile.TemporaryDirectory() as folder:
            result = reverse_search(engine,Path(folder))
            self.assertEqual(result['scalar']['status'],'breached')
            self.assertEqual(result['multivariate']['status'],'feasible_local_solution')
            self.assertLessEqual(result['multivariate']['minimum_cet1_ratio'],assumptions.threshold+1e-8)
            self.assertTrue((Path(folder)/'scalar_reverse_capital.csv').exists())


if __name__ == '__main__':
    unittest.main()
