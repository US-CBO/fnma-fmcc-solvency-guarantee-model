# Methodology notes

This document supplements the appendix of *Valuing Federal Guarantees for Fannie
Mae and Freddie Mac After Conservatorship* (CBO Publication 62885). It describes
how the code in `source_code/` implements the model.

## 1. Cost of the solvency guarantee (`gse_simulator.py`)

A federal guarantee of the GSEs' solvency is treated as a put option on the
GSEs' assets (Merton 1974; Lucas and McDonald 2006). The code simulates a single
representative GSE that stands for Fannie Mae and Freddie Mac combined,
normalized to 100,000 units of assets, 95,000 of liabilities and 5,000 of
market equity. Only ratios matter, so the choice of units has no effect on the
results.

On each of 10,000 paths, monthly for 10 years:

1. **Assets** follow a geometric random walk with annual volatility `asset_vol`.
   If assets fall below `stress_vol_trigger` times liabilities, volatility is
   multiplied by `stress_vol_multiplier` (a multiplier of 1 turns this feedback off).
   Assets drift at the risk-free rate (risk-neutral run) or at
   `expected_asset_return` (physical run), less dividends. Dividends are set
   from the starting market equity: `dividend_yield_on_equity` (2 percent) times
   `market_equity` (5,000) is 0.1 percent of initial assets. That share is
   subtracted from the asset drift every year, so the payout is a constant
   0.1 percent of current assets and does not change with a path's equity.
2. **Growth.** When the liability-to-asset ratio is below target, the GSE adds
   assets at `asset_growth_rate` per year, financed by new liabilities.
3. **Liabilities** accrue at the risk-free rate plus `liability_funding_spread`
   and are adjusted toward the target liability-to-asset ratio (one minus
   `target_capital_ratio`) on each liability adjustment date. The adjustment
   speeds are annual rates: each of the four quarterly adjustments closes
   one-fourth of the annual rate times the gap (for example, 3.75 percent of the
   gap per quarter at a rate of 0.15).
4. **Solvency checks** occur `solvency_checks_per_year` times a year. A path
   defaults if assets are below `default_trigger` times liabilities. The
   government then pays the shortfall, discounted at the risk-free rate in the
   risk-neutral run.

The risk-neutral average of those discounted payments is the fair-value cost
(`avg_cost_rn`). It is converted to an annual premium rate in three steps:

1. Express it as a share of initial assets (`cost_pv_share_of_assets`).
2. Annualize it: find the constant annual rate, as a share of initial assets,
   whose present value over the 10-year horizon equals that share. Payments
   are discounted continuously at the risk-free rate, so the present value of
   paying 1 a year is (1 - exp(-r x 10)) / r, about 8.85 at r = 2.5 percent.
3. Multiply by 10,000 to express the rate in basis points (`cost_bp_per_year`).

The physical run uses the expected-return assumption and is used only to report
default probabilities; it does not enter the fair-value cost. Both runs use the
same random seed, so they share identical shocks.

## 2. Estimating asset-to-liability volatility (`volatility_calibration.py`)

The simulator needs the volatility of the ratio of assets to liabilities. The
code builds it from five market risk factors, using public FRED data
(`fred_data.py`), each measured as the annualized standard deviation of monthly changes.
With the data in `inputs/fred_series.csv`, the monthly changes run from February 2000
through September 2026; the sample ends with the latest month of house price data.

| Factor | Series |
|---|---|
| Interest rate level | 10-year Treasury yield (DGS10) |
| Interest rate slope | 10-year minus 2-year yield (DGS10 - DGS2) |
| Mortgage spread | 30-year mortgage rate (MORTGAGE30US) minus 10-year yield |
| Credit | Delinquency rate, single-family mortgages (DRSFRMACBS), quarterly, carried forward to monthly |
| House prices | Log change in the FHFA purchase-only index (HPIPONM226S) |

Net worth volatility is the square root of the sum of squared (exposure x factor
volatility) terms. The calculation, a simplified version of one proposed by
Davidson and Levin (2014), treats the factors as independent. On these data that
simplification tends to overstate volatility: monthly changes in the interest
rate level and the mortgage spread are negatively correlated (about -0.5).
Allowing for the correlations among the factors, and assuming that higher rates,
a wider mortgage spread, higher delinquency and lower house prices each reduce
net worth, would lower the six scenario volatilities by roughly 0.1 to 0.7
percentage points. The largest reduction is for the higher-risk retained
portfolio, from 4.8 percent to between 4.1 and 4.4 percent, depending on the
assumed direction of the exposure to the yield curve's slope.

**Scenarios.** Two underwriting regimes ("prime / current standards" and
"higher risk / pre-crisis") are crossed with three ways of holding risk:
guarantee with credit-risk transfers (CRTs), guarantee without CRTs, and
retained portfolio. The exposure assumptions are in `EXPOSURES` in
`volatility_calibration.py`.

- **CRTs** reduce the credit risk the GSEs keep to 89 percent of the total,
  following CBO's 2017 analysis of CRT transactions.
- **Interest rate risk** is assumed to be hedged at 85 percent for the guarantee
  business and unhedged for the retained portfolio (an upper bound).
- **House prices** enter through a credit-loss channel only: a decline in house
  prices raises defaults and losses. The code does not capture mark-to-market
  effects of house prices on the retained portfolio.

**Limitations.**

- Delinquency data are quarterly and are carried forward to monthly. The latest
  quarterly value is also carried forward to the end of the sample, so the
  second-quarter 2026 rate fills July through September 2026, and those months
  show no change in delinquency.
- Prepayment model risk is not separately identified; it is only partly captured
  by the mortgage spread factor, so the retained portfolio estimates are probably low.
- Exposures are informed estimates calibrated to published loss data, not
  market observations. Operational risk is not included.

## References

- Congressional Budget Office. *Transferring Credit Risk on Mortgages Guaranteed
  by Fannie Mae or Freddie Mac.* December 2017. www.cbo.gov/publication/53380.
- Davidson, Andrew, and Alexander Levin. *Mortgage Valuation Models: Embedded
  Options, Risk, and Uncertainty.* Oxford University Press, 2014.
- Lucas, Deborah, and Robert L. McDonald. "An Options-Based Approach to
  Evaluating the Risk of Fannie Mae and Freddie Mac." *Journal of Monetary
  Economics* 53, no. 1 (January 2006): 155-176.
- Merton, Robert C. "On the Pricing of Corporate Debt: The Risk Structure of
  Interest Rates." *Journal of Finance* 29, no. 2 (1974): 449-470.
- Pennacchi, George G. "Risk-Based Capital Standards, Deposit Insurance, and
  Procyclicality." *Journal of Financial Intermediation* 14, no. 4 (October 2005): 432-465.
