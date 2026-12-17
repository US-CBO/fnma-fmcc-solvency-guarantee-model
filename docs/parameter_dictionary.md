# Parameter dictionary

All parameters are in `inputs/gse_parameters.json`. Money values are in the
arbitrary units of `initial_assets`; rates, volatilities and ratios are decimals.

## simulation

| Key | Value | Meaning |
|---|---|---|
| `n_paths` | 10,000 | Number of simulated paths. |
| `n_years` | 10 | Length of each path in years. |
| `steps_per_year` | 12 | Time steps per year. |
| `random_seed` | 12345 | Seed for the random shocks. The same seed is used in every run. |
| `solvency_checks_per_year` | 4 | How often regulators check solvency. |
| `liability_adjustments_per_year` | 4 | How often liabilities are adjusted toward target. |
| `save_path_logs` | false | If true, write path-level results to `outputs/path_logs/`. |

## market

| Key | Value | Meaning |
|---|---|---|
| `risk_free_rate` | 0.025 | Risk-free rate used for discounting and risk-neutral drift. |
| `expected_asset_return` | 0.035 | Asset drift in the physical (non-risk-neutral) run. |
| `liability_funding_spread` | 0.005 | Spread over the risk-free rate at which liabilities accrue. |

## gse

| Key | Value | Meaning |
|---|---|---|
| `initial_assets` | 100,000 | Starting assets of the representative GSE (normalization). |
| `initial_liabilities` | 95,000 | Starting liabilities (5 percent initial capital ratio). |
| `market_equity` | 5,000 | Market equity, used to compute dividends. |
| `dividend_yield_on_equity` | 0.02 | Annual dividends as a share of **market equity** (not of assets): 2 percent of 5,000 is 100 a year. The drag on assets is `dividend_yield_on_equity * market_equity / initial_assets`, or 0.1 percent of assets a year. |
| `asset_growth_rate` | 0.01 | Annual growth of assets when below the target liability-to-asset ratio. |
| `new_liabilities_per_new_asset` | 1.0 | Liabilities added per unit of new assets. |

## solvency_rules

| Key | Value | Meaning |
|---|---|---|
| `default_trigger` | 0.99 | A path defaults if assets < trigger x liabilities. |
| `stress_vol_trigger` | 1.01 | Volatility is raised if assets < trigger x liabilities. |
| `liability_adjust_rate_down` | 0.15 | Annual rate for lowering liabilities toward target (used when the liability-to-asset ratio is above target). |
| `liability_adjust_rate_up` | 0.30 | Annual rate for raising liabilities toward target (used when the ratio is below target). |

The rates are annual. On each of the `liability_adjustments_per_year` adjustment
dates, liabilities close (rate / `liability_adjustments_per_year`) of the gap
between target and actual liabilities. With quarterly adjustments, a rate of 0.15
closes 3.75 percent of the gap each quarter (about 14 percent over a year if the
gap were left unchanged) and a rate of 0.30 closes 7.5 percent each quarter
(about 27 percent over a year).

## run_defaults and run settings

These three settings vary from run to run; the defaults apply when a run does not set them.

| Key | Default | Meaning |
|---|---|---|
| `asset_vol` | 0.025 | Annual volatility of the asset-to-liability ratio. |
| `target_capital_ratio` | 0.07 | Target capital as a share of assets. The simulator's target liability-to-asset ratio is one minus this. |
| `stress_vol_multiplier` | 1 | Factor by which volatility rises under stress. 1 means no feedback and is the setting used for the report's tables; 2 doubles volatility when assets are close to liabilities (see the sensitivity grid). |

## Cost measures in the output files

| Column | Definition |
|---|---|
| `avg_cost_rn` | Average present value of the government's payments per path, in the units of `initial_assets`. |
| `cost_pv_share_of_assets` | `avg_cost_rn / initial_assets`: the present value as a share of initial assets. |
| `cost_bp_per_year` | The constant annual rate, as a share of initial assets, whose present value over the horizon equals `cost_pv_share_of_assets`, in basis points: `cost_pv_share_of_assets / annuity_factor * 10,000`, where `annuity_factor = (1 - exp(-risk_free_rate * n_years)) / risk_free_rate` (about 8.85 for 2.5 percent and 10 years). |

## sensitivity_grid and scenario_runs

`sensitivity_grid` lists the values of the three run settings that
`gse_guarantee_main.py --only grid` crosses (Table A-2).
`scenario_runs` gives the capital targets, volatility multiplier and bank
volatility used to price the six scenarios and the bank benchmark (Table 2-2).
