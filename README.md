# CBO's Fannie Mae (FNMA) and Freddie Mac (FMCC) Solvency Guarantee Model

Code for [*Valuing Federal Guarantees for Fannie Mae and Freddie Mac After Conservatorship*](https://www.cbo.gov/publication/62885).

## What this code does

The Congressional Budget Office estimates the cost of a federal guarantee of the solvency of Fannie Mae (FNMA) and Freddie Mac (FMCC) after conservatorship, using an options-pricing model, as reported in its December 2026 report [*Valuing Federal Guarantees for Fannie Mae and Freddie Mac After Conservatorship*](https://www.cbo.gov/publication/62885).
 
Fannie Mae and Freddie Mac are government sponsored enterprises (GSEs). In the code here, they are combined into a single, representative GSE. The code estimates how volatile the representative GSE's ratio of assets to liabilities would be under alternative business practices, using public market data, and simulates the model to price the guarantee, in basis points of assets per year. See [docs/methodology.md](./docs/methodology.md) for details.

## Requirements

Python 3.12 with NumPy, pandas, SciPy and Requests, as listed in
`environment.yml`. To create and activate the environment with conda, from this
folder:

    conda env create -f environment.yml
    conda activate cbo-gse-solvency-guarantee

Without conda, install the same packages into a Python 3.12 environment with pip:

    pip install "numpy>=1.24" "pandas>=2.0" "scipy>=1.10" "requests>=2.28"

No FRED account or API key is needed to replicate the results. A full run takes
well under a minute on an ordinary computer.

## How to run

From this folder:

    python source_code/gse_guarantee_main.py

To run one step, add `--only volatility`, `--only scenarios` or `--only grid`.
The scenarios step prices the guarantee at the volatilities that the volatility
step estimates, so `--only scenarios` runs the volatility step first and also
rewrites its three output files. The grid step uses only the volatilities listed
in `inputs/gse_parameters.json`, so `--only grid` runs on its own.

Settings (number of paths, random seed, capital targets, and so on) are in
`inputs/gse_parameters.json`; there is no need to edit the code.

## Where the report's tables come from

| Report exhibit | File in `outputs/` | Notes |
|---|---|---|
| Table 2-2, volatility column, the six scenarios for the GSEs' risk practices | `table_2_2_volatility.csv` | Percent. Also `factor_volatilities.csv` and `volatility_decomposition.csv`. |
| Table 2-2, cost column, the six scenarios and the large banks row | `table_2_2_scenario_costs.csv` | `cost_bp_per_year` (see `docs/parameter_dictionary.md` for how it is computed); range across the 5 and 6 percent capital targets. The large banks row uses `bank_asset_vol` in `inputs/gse_parameters.json` (3.13 percent, from Pennacchi 2005). |
| Table 2-2, cost column, the "CBO's central estimates" and "GSEs before conservatorship" rows | `table_a2_sensitivity_grid.csv` | Rows with `stress_vol_multiplier` = 1 and `target_capital_ratio` of 0.05 or 0.06. The central estimates are the range across `asset_vol` of 0.015 and 0.02; the before-conservatorship row uses `asset_vol` of 0.02. The volatilities shown in these two rows (1.5–2.0 and 2.0 percent) are inputs to the grid, not estimates produced by the volatility step. |
| Table A-2 | `table_a2_sensitivity_grid.csv` | Rows with `stress_vol_multiplier` = 1 (no volatility feedback, the default) and `target_capital_ratio` of 0.04 to 0.07. The file also has rows that are not in the report: a target capital ratio of 0.08, and `stress_vol_multiplier` = 2, which shows the effect of volatility doubling under stress. |

Results are fully determined by the settings and the random seed (12345).

## Updating the data

`inputs/fred_series.csv` holds the FRED series described in `docs/methodology.md`.
To refresh it, get a free API key from FRED, set it as the environment variable
`FRED_API_KEY`, and run with `--refresh-data`. FRED data are revised over time,
so refreshed data will give somewhat different volatilities. Do not put an API key in any file.

## Data sources

Board of Governors of the Federal Reserve System (US), Market Yield on U.S. Treasury Securities at 2-Year Constant Maturity, Quoted on an Investment Basis [DGS2], retrieved from FRED, Federal Reserve Bank of St. Louis; https://fred.stlouisfed.org/series/DGS2, November 30, 2026.

Board of Governors of the Federal Reserve System (US), Market Yield on U.S. Treasury Securities at 10-Year Constant Maturity, Quoted on an Investment Basis [DGS10], retrieved from FRED, Federal Reserve Bank of St. Louis; https://fred.stlouisfed.org/series/DGS10, November 30, 2026.

Board of Governors of the Federal Reserve System (US), Delinquency Rate on Single-Family Residential Mortgages, Booked in Domestic Offices, All Commercial Banks [DRSFRMACBS], retrieved from FRED, Federal Reserve Bank of St. Louis; https://fred.stlouisfed.org/series/DRSFRMACBS, November 30, 2026.

U.S. Federal Housing Finance Agency, Purchase Only House Price Index for the United States [HPIPONM226S], retrieved from FRED, Federal Reserve Bank of St. Louis; https://fred.stlouisfed.org/series/HPIPONM226S, November 30, 2026.

Freddie Mac, 30-Year Fixed Rate Mortgage Average in the United States [MORTGAGE30US], retrieved from FRED, Federal Reserve Bank of St. Louis; https://fred.stlouisfed.org/series/MORTGAGE30US, November 30, 2026. Copyright, 2016, Freddie Mac.

## Acknowledgements

CBO's GSE solvency model was developed by **Michael Falkenheim**, translated from Visual Basic Code written by **Deborah Lucas** (a consultant to CBO).

CBO staff used generative artificial intelligence tools to help write or review the code and documentation in this repository. Staff reviewed all materials here and CBO is responsible for the final work. Results and analytic appropriateness were verified only for the analyses identified in this repository.

## Contact

Questions about the code or data in this repository may be directed to CBO's Office of Communications at
**communications@cbo.gov**. CBO will respond to inquiries as its workload permits.
