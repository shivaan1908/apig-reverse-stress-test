import unittest
from dataclasses import replace
from cet1_engine import StartingPosition, Quarter, project
from reverse_stress import first_breach


class CapitalTests(unittest.TestCase):
    def setUp(self):
        self.start = StartingPosition(100, 1000, 10)
        self.q = Quarter('Q1', 10, 3, 12, 1, 2, -1, 0.5, 0)

    def path(self, q=None):
        return [replace(q or self.q, period=f'Q{i}') for i in range(1, 10)]

    def test_accounting_bridge(self):
        rows = project(self.start, self.path(), .08, .25)
        self.assertEqual(rows[0]['provisions'], 5)
        self.assertEqual(rows[0]['pretax_income'], 4)
        self.assertEqual(rows[0]['ending_cet1'], 99.5)
        self.assertEqual(rows[1]['provisions'], 3)
        for row in rows:
            expected = row['opening_cet1'] + row['retained_income'] + row['aoci_change'] - row['regulatory_deductions']
            self.assertAlmostEqual(row['ending_cet1'], expected)

    def test_reserve_release_not_double_counted(self):
        rows = project(self.start, self.path(replace(self.q, ending_allowance=8)), .08, 0)
        self.assertEqual(rows[0]['provisions'], 1)

    def test_losses_do_not_create_automatic_tax_credit(self):
        q = replace(self.q, ppnr=0)
        rows = project(self.start, self.path(q), .08, .25)
        self.assertEqual(rows[0]['tax'], 0)
        benefited = project(self.start, self.path(q), .08, .25, True)
        self.assertLess(benefited[0]['tax'], 0)

    def test_rwa_denominator(self):
        rows = project(self.start, self.path(replace(self.q, rwa_growth=.1)), .08, .25)
        self.assertAlmostEqual(rows[0]['rwa'], 1100)
        self.assertAlmostEqual(rows[0]['cet1_ratio'], rows[0]['ending_cet1']/1100)

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            project(self.start, self.path()[:8], .08, .25)
        with self.assertRaises(ValueError):
            project(self.start, self.path(replace(self.q, rwa_growth=-1)), .08, .25)
        with self.assertRaises(ValueError):
            project(self.start, self.path(replace(self.q, ppnr=float('nan'))), .08, .25)

    def test_search(self):
        result = first_breach(lambda x: .15-.01*x, .08, 10)
        self.assertAlmostEqual(result['severity'], 7, places=5)
        self.assertEqual(first_breach(lambda x: .15, .08, 10)['status'], 'no_breach_in_bounds')
        self.assertEqual(first_breach(lambda x: .07, .08, 10)['status'], 'already_breached')


if __name__ == '__main__':
    unittest.main()
