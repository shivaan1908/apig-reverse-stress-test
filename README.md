<p align="center">
  <img src="docs/assets/cover.png" alt="APIG — How strong is JPMorgan’s capital? Three loan portfolios, nine projection quarters, 54 independent audit checks." width="100%">
</p>

<p align="center">
  <a href="https://github.com/shivaan1908/apig-reverse-stress-test/actions/workflows/tests.yml"><img src="https://github.com/shivaan1908/apig-reverse-stress-test/actions/workflows/tests.yml/badge.svg" alt="Model checks"></a>
  <img src="https://img.shields.io/badge/Python-3.12%2B-527b63?style=flat-square" alt="Python 3.12 or newer">
  <img src="https://img.shields.io/badge/status-research%20implementation-b18343?style=flat-square" alt="Research implementation">
</p>

<p align="center">
  <a href="docs/APIG_Project_Report.pdf"><strong>Read the report</strong></a> &nbsp;·&nbsp;
  <a href="#quick-start">Run the model</a> &nbsp;·&nbsp;
  <a href="financial_model/DATA_GUIDE.md">Explore the data</a> &nbsp;·&nbsp;
  <a href="financial_model/report_evidence/checks.csv">Inspect the audit</a>
</p>

## The question

**How much macroeconomic stress would push JPMorgan’s CET1 capital ratio below 10%?**

APIG maps economic scenarios into portfolio losses and earnings, projects the capital balance quarter by quarter, and searches for a threshold breach. The repository includes the prepared data, fitted equations, validation results and an independently reconstructed capital bridge.

## The result

![Projected CET1 paths for baseline, adverse and twice-adverse scenarios](docs/assets/capital-paths.png)

| Scenario | Projected minimum CET1 | Terminal CET1 |
|:---|---:|---:|
| Baseline | **15.17%** | 20.07% |
| Fed adverse | **15.17%** | 19.29% |
| Twice the adverse displacement | **15.16%** | 18.53% |

The projection covers **2026Q1–2028Q1**, starting from **2025Q4**. Projected minima exclude the 14.56% starting ratio; the chart includes it.

> **No validated breaking point.** No scalar breach was found on the sampled grid from 0 to 4. None of the six multivariate attempts converged or found a feasible breach. These results depend on the equations and assumptions; they do not prove that a breach is impossible. The 10% threshold is a research assumption, not a stated regulatory requirement.

### What is checked

| Validation layer | Included evidence |
|:---|:---|
| **16 software tests** | Accounting, scenario endpoints, lags, constraints and a known-crossing search |
| **54 numerical checks** | Independent reconstruction of projections, errors and sensitivities |
| **5 input hashes** | Saved-run consistency with the prepared data snapshot |
| **8 held-out quarters** | Chronological evaluation on 2024–2025 data |

These checks establish calculation integrity and document model performance. They do not establish regulatory equivalence or reliable performance in an unobserved crisis.

## Quick start

Use Python 3.12 or newer. From the repository root:

```bash
python -m venv .venv
```

Activate with `.venv\Scripts\activate.bat` in Windows Command Prompt, `.venv\Scripts\Activate.ps1` in PowerShell, or `source .venv/bin/activate` on macOS/Linux. Then:

```bash
python -m pip install -r requirements.txt
python financial_model/stress_model.py
python financial_model/audit_report.py
python -m unittest discover -s financial_model -v
```

Open `financial_model/results/report.html` in a browser. The prepared data and saved outputs are included; the model does not require an API key or network access after dependencies are installed. The audit checks the default run, so run it before changing assumptions.

## From macro shocks to capital

1. Load the bank panel and consistently defined Fed macro history.
2. Fit nonnegative ridge slopes for three loan-loss portfolios and negative PPNR margin.
3. Select lag and penalty with expanding windows within 2014–2023; evaluate on held-out 2024–2025 quarters.
4. Refit through 2025Q4, project scenarios, and reconcile the income, reserve and capital bridges.
5. Run scalar and covariance-aware multivariate reverse searches, then save diagnostics and sensitivities.

The portfolios are cards, non-card consumer and wholesale. Mortgage remains inside consumer and CRE inside wholesale. Default loans and RWA are fixed, payouts are zero, and positive after-tax earnings are retained. The 10% threshold is a research assumption.

<details>
<summary><strong>Run a sensitivity scenario</strong></summary>



```bash
python financial_model/stress_model.py --distributions 6 --rwa-growth 0.01 --output runs/payout-sensitivity
```

Payouts are USD billions per quarter; RWA growth and the threshold are decimal fractions. Run `python financial_model/stress_model.py --help` for options. Keep alternative runs separate from the default results used by the audit.

</details>

## Explore the repository

| Location | Contents |
|---|---|
| `financial_model/stress_model.py` | Calibration, projections and reverse searches |
| `financial_model/cet1_engine.py` | Capital accounting |
| `financial_model/reverse_stress.py` | Bounded scalar search |
| `financial_model/audit_report.py` | Independent reconstruction of saved calculations |
| `financial_model/data/` | Prepared inputs, checks and source provenance |
| `financial_model/results/` | Saved coefficients, validation, scenarios and HTML report |
| `financial_model/analysis/` | Exploratory lag screening, separate from the final model |
| `financial_model/report_evidence/` | Audit results |
| `docs/` | Shareable PDF report |

## Data and limitations

The bank panel covers 2014Q1–2026Q2; the calibration panel ends at 2025Q4. It excludes bank outcomes from the global financial crisis. Revised historical data do not establish real-time forecasting performance. Consumer and wholesale holdout errors exceed their historical-mean benchmarks. The Fed comparison has different portfolio and capital assumptions.

Source URLs, hashes and row/page provenance are retained. Raw third-party downloads are excluded. To reacquire sources and rebuild the prepared data:

```bash
python -m pip install -r requirements-data.txt
python financial_model/acquire_data.py
python financial_model/prepare_data.py
```

Acquisition requires internet access and depends on source availability. Revised downloads can change the snapshot and results. See [DATA_GUIDE.md](financial_model/DATA_GUIDE.md) for definitions and remaining validation work. Third-party data retain their source terms; no third-party ownership is claimed.

---

Maintained by [shivaan1908](https://github.com/shivaan1908). Source citations and data provenance are retained throughout the repository.
