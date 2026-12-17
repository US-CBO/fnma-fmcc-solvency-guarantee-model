"""Estimate the volatility of the GSEs' ratio of assets to liabilities.

Volatility is built from five market risk factors and assumed sensitivities
("exposures") of the GSEs' net worth to each factor, for six scenarios: two
underwriting regimes (current standards, pre-conservatorship) crossed with three
ways of holding risk (guarantee with credit-risk transfers, guarantee without
them, and retained portfolio). The result feeds the simulator's ``asset_vol``.

See docs/methodology.md for the reasoning behind the exposure assumptions.
"""

import numpy as np
import pandas as pd

# Share of credit risk the GSEs keep when they use credit-risk transfers (CRTs).
# Source: Congressional Budget Office (2017) analysis of CRT transactions.
CRT_RETAINED = 0.89
NO_CRT_RETAINED = 1.00

# Share of interest rate risk hedged. The guarantee business is assumed to be
# mostly hedged; the retained portfolio is shown unhedged (an upper bound).
IR_HEDGE_GUARANTEE = 0.85
IR_HEDGE_PORTFOLIO = 0.00

# Sensitivity of net worth to each risk factor, by underwriting regime.
#   ir_duration: interest rate duration gap, years (before hedging)
#   ir_slope:    sensitivity to the 10-year-minus-2-year yield spread (before hedging)
#   mbs_spread:  sensitivity to the mortgage-rate-minus-Treasury spread
#   credit:      credit loss per unit rise in the delinquency rate
#   hpi:         credit loss per unit decline in house prices (credit channel only)
EXPOSURES = {
    "prime": {"ir_duration": 4.5, "ir_slope": 0.4, "mbs_spread": 0.8, "credit": 0.25, "hpi": 0.30},
    "higher_risk": {"ir_duration": 5.0, "ir_slope": 0.6, "mbs_spread": 1.4, "credit": 0.65, "hpi": 0.75},
}

FACTORS = ["ir_level", "ir_slope", "mbs_spread", "credit", "hpi"]
FACTOR_LABELS = {
    "ir_level": "IR level (10yr Treasury)",
    "ir_slope": "IR slope (10yr - 2yr)",
    "mbs_spread": "MBS spread (mortgage - Treasury)",
    "credit": "Credit (mortgage delinquency rate)",
    "hpi": "HPI log-change (FHFA purchase-only)",
}

ROW_LABELS = ["Guarantee + CRT", "Guarantee, No CRT", "Retained Portfolio"]
COL_LABELS = ["Prime / Current Standards", "Higher Risk / Pre-Crisis"]

# (row label, loan type, share of credit risk retained, interest rate hedge ratio)
SCENARIO_SPECS = [
    ("Guarantee + CRT", "prime", CRT_RETAINED, IR_HEDGE_GUARANTEE),
    ("Guarantee + CRT", "higher_risk", CRT_RETAINED, IR_HEDGE_GUARANTEE),
    ("Guarantee, No CRT", "prime", NO_CRT_RETAINED, IR_HEDGE_GUARANTEE),
    ("Guarantee, No CRT", "higher_risk", NO_CRT_RETAINED, IR_HEDGE_GUARANTEE),
    ("Retained Portfolio", "prime", NO_CRT_RETAINED, IR_HEDGE_PORTFOLIO),
    ("Retained Portfolio", "higher_risk", NO_CRT_RETAINED, IR_HEDGE_PORTFOLIO),
]


def _to_month_end(raw):
    """Resample to month-end values (pandas 2.2+ uses 'ME'; older versions 'M')."""
    try:
        return raw.resample("ME").last()
    except ValueError:
        return raw.resample("M").last()


def annualized_factor_volatilities(raw):
    """Annualized volatility of monthly changes in each risk factor.

    Args:
        raw: DataFrame from ``fred_data.load_series``.

    Returns:
        Dictionary keyed by the names in ``FACTORS``.
    """
    df = _to_month_end(raw)
    # Delinquency rates are quarterly; carry them forward to monthly.
    df["delinquency"] = df["delinquency"].ffill()
    df = df.dropna(subset=["rates_10y", "rates_2y", "mortgage_rate", "delinquency", "hpi"])

    df["ir_level"] = df["rates_10y"] / 100.0
    df["ir_slope"] = (df["rates_10y"] - df["rates_2y"]) / 100.0
    df["mbs_spread"] = (df["mortgage_rate"] - df["rates_10y"]) / 100.0
    df["credit"] = df["delinquency"] / 100.0
    df["log_hpi"] = np.log(df["hpi"].where(df["hpi"] > 0))

    changes = df[["ir_level", "ir_slope", "mbs_spread", "credit"]].diff().dropna()
    hpi_change = df["log_hpi"].diff().dropna()
    common = changes.index.intersection(hpi_change.index)
    changes, hpi_change = changes.loc[common], hpi_change.loc[common]

    scale = np.sqrt(12)
    vols = {f: changes[f].std() * scale for f in ["ir_level", "ir_slope", "mbs_spread", "credit"]}
    vols["hpi"] = hpi_change.std() * scale
    return vols


def build_exposures(loan_type, crt_retained, ir_hedge):
    """Net worth exposure to each factor for one scenario (keyed by ``FACTORS``)."""
    e = EXPOSURES[loan_type]
    return {
        "ir_level": (1.0 - ir_hedge) * e["ir_duration"],
        "ir_slope": (1.0 - ir_hedge) * e["ir_slope"],
        "mbs_spread": crt_retained * e["mbs_spread"],
        "credit": crt_retained * e["credit"],
        "hpi": crt_retained * e["hpi"],
    }


def factor_contributions(exposures, factor_vols):
    """Each factor's contribution to net worth volatility (exposure x factor vol)."""
    return {f: exposures[f] * factor_vols[f] for f in FACTORS}


def net_worth_volatility(exposures, factor_vols):
    """Annual net worth volatility, assuming the factors are independent."""
    contributions = factor_contributions(exposures, factor_vols)
    return float(np.sqrt(sum(c ** 2 for c in contributions.values())))


def volatility_table(factor_vols):
    """Volatility for the six scenarios.

    Returns:
        DataFrame with rows ``ROW_LABELS`` and columns ``COL_LABELS`` (decimals).
    """
    table = pd.DataFrame(index=ROW_LABELS, columns=COL_LABELS, dtype=float)
    for row, loan_type, crt, hedge in SCENARIO_SPECS:
        col = COL_LABELS[0] if loan_type == "prime" else COL_LABELS[1]
        table.loc[row, col] = net_worth_volatility(build_exposures(loan_type, crt, hedge), factor_vols)
    return table


def decomposition(factor_vols):
    """Share of each scenario's variance due to each factor.

    Returns:
        DataFrame with one row per (scenario, column) and a column per factor,
        in percent of total variance.
    """
    rows = {}
    for row, loan_type, crt, hedge in SCENARIO_SPECS:
        col = COL_LABELS[0] if loan_type == "prime" else COL_LABELS[1]
        contrib = factor_contributions(build_exposures(loan_type, crt, hedge), factor_vols)
        total_var = sum(c ** 2 for c in contrib.values())
        rows[f"{row} / {col}"] = {f: 100 * c ** 2 / total_var for f, c in contrib.items()}
    return pd.DataFrame(rows).T[FACTORS]
