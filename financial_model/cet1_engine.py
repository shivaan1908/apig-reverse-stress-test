"""Transparent nine-quarter capital bridge. Money uses USD billions; rates decimals."""
from dataclasses import dataclass, asdict
from math import isfinite


@dataclass(frozen=True)
class StartingPosition:
    cet1: float
    rwa: float
    allowance: float


@dataclass(frozen=True)
class Quarter:
    period: str
    ppnr: float
    net_charge_offs: float
    ending_allowance: float
    other_pretax_losses: float
    distributions: float
    aoci_change: float
    regulatory_deductions: float
    rwa_growth: float


def project(start, quarters, threshold, tax_rate, loss_tax_benefit=False):
    """Provision = NCO + allowance change. AOCI input is net of tax.

    Positive deductions/distributions reduce CET1. Negative provision is a release.
    No deferred-tax-asset or regulatory transition treatment is inferred.
    """
    quarters = list(quarters)
    if len(quarters) != 9:
        raise ValueError('Exactly nine projected quarters are required')
    if not 0 < threshold < 1 or not 0 <= tax_rate <= 1:
        raise ValueError('Threshold and tax rate must be decimal fractions')
    if not all(isfinite(v) for v in asdict(start).values()):
        raise ValueError('Starting values must be finite')
    if start.rwa <= 0 or start.cet1 < 0 or start.allowance < 0:
        raise ValueError('Invalid starting balance')
    if len({q.period for q in quarters}) != 9:
        raise ValueError('Quarter labels must be unique and supplied chronologically')
    capital, rwa, allowance = start.cet1, start.rwa, start.allowance
    result = []
    for q in quarters:
        values = asdict(q)
        if not all(isfinite(v) for k, v in values.items() if k != 'period'):
            raise ValueError('Quarter values must be finite')
        if q.ending_allowance < 0 or q.net_charge_offs < 0 or q.distributions < 0 or q.rwa_growth <= -1:
            raise ValueError('Invalid allowance, NCO, distributions or RWA growth')
        provision = q.net_charge_offs + q.ending_allowance - allowance
        pretax = q.ppnr - provision - q.other_pretax_losses
        tax = pretax * tax_rate if pretax >= 0 or loss_tax_benefit else 0.0
        retained = pretax - tax - q.distributions
        opening = capital
        capital += retained + q.aoci_change - q.regulatory_deductions
        rwa *= 1 + q.rwa_growth
        allowance = q.ending_allowance
        result.append(dict(period=q.period, opening_cet1=opening, ppnr=q.ppnr,
                           net_charge_offs=q.net_charge_offs, ending_allowance=allowance,
                           provisions=provision, other_pretax_losses=q.other_pretax_losses,
                           pretax_income=pretax, tax=tax, distributions=q.distributions,
                           retained_income=retained, aoci_change=q.aoci_change,
                           regulatory_deductions=q.regulatory_deductions,
                           ending_cet1=capital, rwa=rwa, cet1_ratio=capital/rwa,
                           headroom=capital/rwa-threshold))
    return result


def summary(rows, threshold):
    minimum = min(rows, key=lambda r: r['cet1_ratio'])
    return dict(minimum_cet1_ratio=minimum['cet1_ratio'], minimum_period=minimum['period'],
                threshold=threshold, breached=minimum['cet1_ratio'] <= threshold)
