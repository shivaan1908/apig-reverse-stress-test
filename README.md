# APIG: JPMorgan Reverse Stress Test

Quarterly macroeconomic scenarios translated into loan losses, earnings and a nine-quarter CET1 capital projection, with a bounded search for a 10% capital-ratio breach.

Maintainer: [shivaan1908](https://github.com/shivaan1908)

[Read the project report](docs/APIG_Project_Report.pdf) · [Data definitions and provenance](financial_model/DATA_GUIDE.md)

## Results

The included snapshot starts at 2025Q4 and projects 2026Q1–2028Q1.

| Scenario | Projected minimum CET1 | Terminal CET1 |
|---|---:|---:|
| Baseline | 15.17% | 20.07% |
| Fed adverse | 15.17% | 19.29% |
| Twice the adverse displacement | 15.16% | 18.53% |

Projected minima exclude the 14.56% starting ratio. No breach was found on the scalar grid from 0 to 4; none of the six multivariate attempts converged or found a feasible breach. This is a research implementation, not a validated regulatory model or a numerical estimate of the bank's breaking point.

## Quick start

Use Python 3.12 or newer. From the repository root:

```bash
python -m venv .venv
```

Activate on Windows PowerShell with `.venv\Scripts\Activate.ps1`, or on macOS/Linux with `source .venv/bin/activate`. Then:

```bash
python -m pip install -r requirements.txt
python financial_model/stress_model.py
python financial_model/audit_report.py
python -m unittest discover -s financial_model -v
```

Open `financial_model/results/report.html` in a browser. The prepared data and saved outputs are included; the model does not require an API key or network access after dependencies are installed. The audit checks the default run, so run it before changing assumptions.

## How it works

1. Load the bank panel and consistently defined Fed macro history.
2. Fit nonnegative ridge slopes for three loan-loss portfolios and negative PPNR margin.
3. Select lag and penalty with expanding windows within 2014–2023; evaluate on held-out 2024–2025 quarters.
4. Refit through 2025Q4, project scenarios, and reconcile the income, reserve and capital bridges.
5. Run scalar and covariance-aware multivariate reverse searches, then save diagnostics and sensitivities.

The portfolios are cards, non-card consumer and wholesale. Mortgage remains inside consumer and CRE inside wholesale. Default loans and RWA are fixed, payouts are zero, and positive after-tax earnings are retained. The 10% threshold is a research assumption.

## Change assumptions

```bash
python financial_model/stress_model.py --distributions 6 --rwa-growth 0.01 --output runs/payout-sensitivity
```

Payouts are USD billions per quarter; RWA growth and the threshold are decimal fractions. Run `python financial_model/stress_model.py --help` for options. Keep alternative runs separate from the default results used by the audit.

## Repository guide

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

## GitHub upload

See [UPLOAD.md](UPLOAD.md) for publishing this folder under `shivaan1908/apig-reverse-stress-test`.
