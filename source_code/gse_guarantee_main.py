"""Run the full GSE solvency-guarantee analysis.

Usage (from the project folder):

    python source_code/gse_guarantee_main.py                 # everything
    python source_code/gse_guarantee_main.py --only grid     # one step
    python source_code/gse_guarantee_main.py --refresh-data  # re-download FRED data
                                                             # (needs FRED_API_KEY)

Steps and the outputs they write (all in ``outputs/``):

1. volatility  - Estimate asset-to-liability volatility for six scenarios from
                 FRED data.                  -> table_2_2_volatility.csv,
                                                factor_volatilities.csv,
                                                volatility_decomposition.csv
2. scenarios   - Price the guarantee at each scenario's volatility and at the
                 bank volatility.            -> table_2_2_scenario_costs.csv
3. grid        - Price the guarantee over a grid of volatility and capital
                 targets.                    -> table_a2_sensitivity_grid.csv

All settings are in ``inputs/gse_parameters.json``.
"""

import argparse
from itertools import product
from pathlib import Path

import pandas as pd

import fred_data
import volatility_calibration as vc
from gse_simulator import (GSEGuaranteeSimulator, annualized_cost_bp, flatten_parameters,
                           load_parameters)

PROJECT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_PARAMS = PROJECT_DIR / "inputs" / "gse_parameters.json"
FRED_CACHE = PROJECT_DIR / "inputs" / "fred_series.csv"
OUTPUT_DIR = PROJECT_DIR / "outputs"


def run_one(params, label, **run_settings):
    """Simulate one configuration; return its summary, including the cost in basis points per year."""
    settings = flatten_parameters(params, **run_settings)
    summary = GSEGuaranteeSimulator(settings, run_label=label, output_dir=OUTPUT_DIR).simulate()
    share, _, summary["cost_bp_per_year"] = annualized_cost_bp(
        summary["avg_cost_rn"], settings["initial_assets"],
        settings["risk_free_rate"], settings["n_years"])
    summary["cost_pv_share_of_assets"] = share
    return summary


def _rounded(df):
    """Round the simulation outputs to a sensible number of decimals."""
    decimals = {
        "asset_vol": 5, "avg_prob_rn": 5, "avg_prob_phys": 5, "avg_cost_rn": 3,
        "avg_vol_rn": 5, "avg_vol_phys": 5, "cost_pv_share_of_assets": 7,
        "cost_bp_per_year": 2,
    }
    return df.round({k: v for k, v in decimals.items() if k in df.columns})


def step_volatility(raw):
    """Estimate scenario volatilities. Returns the DataFrame of volatilities."""
    factor_vols = vc.annualized_factor_volatilities(raw)
    table = vc.volatility_table(factor_vols)

    (pd.Series({vc.FACTOR_LABELS[k]: v for k, v in factor_vols.items()}, name="annualized_vol")
     .round(5).to_csv(OUTPUT_DIR / "factor_volatilities.csv", index_label="factor"))
    (table * 100).round(2).to_csv(OUTPUT_DIR / "table_2_2_volatility.csv",
                                  index_label="scenario (volatility, percent)")
    vc.decomposition(factor_vols).round(1).to_csv(
        OUTPUT_DIR / "volatility_decomposition.csv", index_label="scenario (percent of variance)")

    print("\nAsset-to-liability volatility by scenario (percent):")
    print((table * 100).round(2).to_string())
    return table


def step_scenarios(params, table):
    """Price the guarantee at each scenario volatility and at bank volatility."""
    cfg = params["scenario_runs"]
    rows = []
    for row, col in product(vc.ROW_LABELS, vc.COL_LABELS):
        vol = float(table.loc[row, col])
        for capital in cfg["target_capital_ratio"]:
            summary = run_one(
                params, f"GSE_{row}_{col}_cap{capital}", asset_vol=vol,
                target_capital_ratio=capital, stress_vol_multiplier=cfg["stress_vol_multiplier"])
            rows.append({"scenario": row, "underwriting": col, "asset_vol": vol,
                         "target_capital_ratio": capital,
                         "stress_vol_multiplier": cfg["stress_vol_multiplier"], **summary})
    for capital in cfg["target_capital_ratio"]:
        summary = run_one(
            params, f"GSE_bank_cap{capital}", asset_vol=cfg["bank_asset_vol"],
            target_capital_ratio=capital, stress_vol_multiplier=cfg["stress_vol_multiplier"])
        rows.append({"scenario": "Bank (Pennacchi)", "underwriting": "", "asset_vol": cfg["bank_asset_vol"],
                     "target_capital_ratio": capital,
                     "stress_vol_multiplier": cfg["stress_vol_multiplier"], **summary})
    out = _rounded(pd.DataFrame(rows))
    out.to_csv(OUTPUT_DIR / "table_2_2_scenario_costs.csv", index=False)
    print("\nScenario costs (basis points per year):")
    print(out[["scenario", "underwriting", "asset_vol", "target_capital_ratio",
               "cost_bp_per_year"]].to_string(index=False))


def step_grid(params):
    """Price the guarantee over the grid of volatility and capital targets."""
    grid = params["sensitivity_grid"]
    rows = []
    for vol, capital, mult in product(grid["asset_vol"], grid["target_capital_ratio"],
                                      grid["stress_vol_multiplier"]):
        summary = run_one(params, f"GSE_vol{vol}_cap{capital}_mult{mult}", asset_vol=vol,
                          target_capital_ratio=capital, stress_vol_multiplier=mult)
        rows.append({"asset_vol": vol, "target_capital_ratio": capital,
                     "stress_vol_multiplier": mult, **summary})
    out = _rounded(pd.DataFrame(rows))
    out.to_csv(OUTPUT_DIR / "table_a2_sensitivity_grid.csv", index=False)
    print("\nSensitivity grid, no volatility feedback (basis points per year):")
    no_feedback = out[out["stress_vol_multiplier"] == 1]
    print(no_feedback.pivot(index="target_capital_ratio", columns="asset_vol",
                            values="cost_bp_per_year").to_string())


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--params", default=str(DEFAULT_PARAMS), help="parameter file (JSON)")
    parser.add_argument("--only", choices=["volatility", "scenarios", "grid"],
                        help="run a single step (default: all)")
    parser.add_argument("--refresh-data", action="store_true",
                        help="download fresh FRED data (requires FRED_API_KEY)")
    args = parser.parse_args()

    OUTPUT_DIR.mkdir(exist_ok=True)
    params = load_parameters(args.params)
    steps = [args.only] if args.only else ["volatility", "scenarios", "grid"]

    table = None
    if "volatility" in steps or "scenarios" in steps:
        table = step_volatility(fred_data.load_series(FRED_CACHE, refresh=args.refresh_data))
    if "scenarios" in steps:
        step_scenarios(params, table)
    if "grid" in steps:
        step_grid(params)


if __name__ == "__main__":
    main()
