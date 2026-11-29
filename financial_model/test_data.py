"""Regression checks for the source extraction and period-safe joins."""
import unittest
import pandas as pd
from prepare_data import ROOT, values


class DataTests(unittest.TestCase):
    def test_signed_values_and_footnotes(self):
        self.assertEqual(values('Example $ 2,544 (a) (1,214) — 3.14 100 999', 'Example'), [2544, -1214, 0, 3.14, 100])

    def test_short_row_is_rejected(self):
        with self.assertRaises(ValueError):
            values('Example 1 2', 'Example')

    def test_panel_integrity(self):
        bank = pd.read_csv(ROOT / 'data/jpm_quarterly.csv')
        self.assertEqual(len(bank), 50)
        self.assertFalse(bank.quarter.duplicated().any())
        self.assertTrue((bank.rwa_standardized_usd_bn > 0).all())
        checks = pd.read_csv(ROOT / 'data/quality_checks.csv').set_index('quarter')
        self.assertTrue((checks.cet1_ratio_error_bps.abs() <= 5.05).all())
        self.assertTrue((checks.drop(columns='cet1_ratio_error_bps').abs() <= .0021).all().all())

    def test_fed_alignment(self):
        panel = pd.read_csv(ROOT / 'data/model_fed_aligned_quarterly.csv')
        self.assertEqual(len(panel), 48)
        self.assertFalse(panel.quarter.duplicated().any())
        self.assertEqual(panel.quarter.iloc[-1], '2025Q4')
        self.assertTrue(panel[['bbb_spread_bps', 'equity_return_qoq_decimal', 'cre_price_index']].notna().all().all())
        adverse = pd.read_csv(ROOT / 'data/fed_macro_adverse.csv')
        self.assertEqual(adverse.quarter.iloc[0], '2026Q1')
        self.assertEqual(len(adverse), 13)


if __name__ == '__main__':
    unittest.main()
