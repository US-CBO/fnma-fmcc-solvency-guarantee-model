"""Monte Carlo simulator for the cost of a federal solvency guarantee of the GSEs.

The guarantee is valued like a put option written by the government on the GSEs'
assets (Merton 1974; Lucas and McDonald 2006). A single representative GSE
(Fannie Mae and Freddie Mac combined) is simulated, normalized to a starting
asset value of ``initial_assets``. Each path tracks market-value assets and
liabilities:

* Assets follow a geometric random walk. When assets fall below
  ``stress_vol_trigger`` times liabilities, their volatility is multiplied by
  ``stress_vol_multiplier``. The default multiplier is 1 (no volatility
  feedback), the setting used for the report's tables; the sensitivity grid
  also runs a multiplier of 2.
* Liabilities accrue at the risk-free rate plus ``liability_funding_spread`` and
  are gradually adjusted toward a target liability-to-asset ratio (set by the
  target capital ratio). The adjustment speeds are annual rates: each of the
  ``liability_adjustments_per_year`` adjustment dates closes (annual rate /
  ``liability_adjustments_per_year``) of the gap, so a rate of 0.15 closes
  3.75 percent of the gap on each of four quarterly dates.
* Solvency is checked ``solvency_checks_per_year`` times a year. If assets fall
  below ``default_trigger`` times liabilities, the government injects the
  shortfall and the path ends.

The simulation is run twice with identical random shocks: under risk-neutral
pricing (assets drift at the risk-free rate; this produces the fair-value cost)
and under the physical measure (assets drift at ``expected_asset_return``).

Dividends are set from the starting market equity, not from each path's
equity: ``dividend_yield_on_equity`` x ``market_equity`` / ``initial_assets``
(0.1 percent a year with the default parameters) is subtracted from the asset
drift. Because it enters the drift, the payout is a constant share of current
assets; it does not rise or fall with a path's equity.

Units: money values are in the arbitrary units of ``initial_assets``; rates,
volatilities and ratios are decimals per year.
"""

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm


def load_parameters(path):
    """Read the parameter file and return it as a nested dictionary."""
    with open(path, "r") as f:
        return json.load(f)


def flatten_parameters(params, **run_settings):
    """Combine the fixed model parameters with one run's settings.

    Args:
        params: Nested dictionary from ``load_parameters``.
        **run_settings: Any of ``asset_vol``, ``target_capital_ratio`` and
            ``stress_vol_multiplier``. Missing settings come from
            ``params["run_defaults"]``.

    Returns:
        A flat dictionary of everything ``GSEGuaranteeSimulator`` needs. It also
        contains ``target_liability_asset_ratio`` (one minus the capital ratio).
    """
    flat = {}
    for section in ("simulation", "market", "gse", "solvency_rules", "run_defaults"):
        flat.update(params[section])
    flat.update(run_settings)
    # Rounding keeps, e.g., 1 - 0.07 equal to the decimal 0.93 exactly.
    flat["target_liability_asset_ratio"] = round(1.0 - flat["target_capital_ratio"], 10)
    return flat


def annualized_cost_bp(avg_cost_rn, initial_assets, risk_free_rate, n_years):
    """Convert the average present value of guarantee payments to basis points per year.

    1. Express the present value as a share of initial assets.
    2. Annualize it: find the constant annual rate (as a share of initial assets)
       whose present value over the ``n_years`` horizon, discounted continuously at
       the risk-free rate, equals that present value. The present value of a
       payment of 1 per year is (1 - exp(-r * n_years)) / r.
    3. Multiply by 10,000 to express the rate in basis points.

    Returns:
        Tuple ``(share_of_assets, annuity_factor, cost_bp_per_year)``.
    """
    share_of_assets = avg_cost_rn / initial_assets
    annuity_factor = (1.0 - np.exp(-risk_free_rate * n_years)) / risk_free_rate
    return share_of_assets, annuity_factor, share_of_assets / annuity_factor * 1e4


def safe_filename(label):
    """Turn a run label into a safe file-name stem.

    Labels can contain spaces, slashes and other characters (for example,
    "Prime / Current Standards"); each run of such characters becomes one
    underscore.
    """
    return re.sub(r"[^\w.-]+", "_", label).strip("_")


class GSEGuaranteeSimulator:
    """Simulates one parameter configuration and summarizes the guarantee's cost."""

    def __init__(self, settings, run_label="GSE", output_dir=None):
        """
        Args:
            settings: Flat dictionary from ``flatten_parameters``.
            run_label: Short label used in the names of any saved path logs.
                Characters that are not safe in file names are replaced with
                underscores (see ``safe_filename``).
            output_dir: Folder for path logs. Only used if
                ``settings["save_path_logs"]`` is true.
        """
        self.p = settings
        self.run_label = run_label
        self.output_dir = Path(output_dir) if output_dir else None
        self.dt = 1.0 / self.p["steps_per_year"]
        self.n_steps = self.p["n_years"] * self.p["steps_per_year"]
        self.seed = self.p.get("random_seed", 12345)

    def simulate(self):
        """Run the risk-neutral and physical simulations and return a summary.

        Returns:
            Dictionary with the share of paths that default under each measure
            (``avg_prob_rn``, ``avg_prob_phys``), the average present value of
            the government's payments per path under risk-neutral pricing
            (``avg_cost_rn``, in the units of ``initial_assets``), and each
            measure's average asset volatility.
        """
        paths_rn = self._run_paths(risk_neutral=True)
        paths_phys = self._run_paths(risk_neutral=False)

        if self.p.get("save_path_logs") and self.output_dir is not None:
            log_dir = self.output_dir / "path_logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            stem = safe_filename(self.run_label)
            paths_rn.to_csv(log_dir / f"{stem}_rn.csv", index=False)
            paths_phys.to_csv(log_dir / f"{stem}_phys.csv", index=False)

        return {
            "avg_prob_rn": paths_rn["defaulted"].mean(),
            "avg_prob_phys": paths_phys["defaulted"].mean(),
            "avg_cost_rn": paths_rn["discounted_loss"].mean(),
            "avg_vol_rn": paths_rn["vol_avg"].mean(),
            "avg_vol_phys": paths_phys["vol_avg"].mean(),
        }

    def _run_paths(self, risk_neutral):
        p = self.p
        n_paths = p["n_paths"]
        dt = self.dt
        # Same seed for both measures, so both use identical random shocks.
        rng = np.random.default_rng(self.seed)

        assets = np.full(n_paths, p["initial_assets"], dtype=float)
        liabilities = np.full(n_paths, p["initial_liabilities"], dtype=float)
        # Running scale of the asset base, used to size growth increments.
        asset_base = np.full(n_paths, p["initial_assets"], dtype=float)
        defaulted = np.zeros(n_paths, dtype=bool)
        default_step = np.full(n_paths, -1)
        loss = np.zeros(n_paths)
        vol_sum = np.zeros(n_paths)
        vol_count = np.zeros(n_paths)

        vol_normal = p["asset_vol"]
        vol_stress = p["asset_vol"] * p["stress_vol_multiplier"]
        rf = p["risk_free_rate"]
        # Dividend drag on the asset drift: the starting dividend (yield x
        # starting market equity) per dollar of initial assets. It applies to
        # current assets and does not vary with a path's equity.
        dividend = p["dividend_yield_on_equity"] * p["market_equity"] / p["initial_assets"]
        growth_factor = (1 + p["asset_growth_rate"]) ** dt
        target_ratio = p["target_liability_asset_ratio"]
        new_liab_per_asset = p["new_liabilities_per_new_asset"]
        # The adjustment rates are annual. Liabilities are adjusted only on
        # ``liability_adjustments_per_year`` dates a year, so each adjustment
        # closes (annual rate / adjustments per year) of the gap to target.
        rate_down = p["liability_adjust_rate_down"] / p["liability_adjustments_per_year"]
        rate_up = p["liability_adjust_rate_up"] / p["liability_adjustments_per_year"]
        adjust_every = p["steps_per_year"] // p["liability_adjustments_per_year"]
        check_every = p["steps_per_year"] // p["solvency_checks_per_year"]

        for step in range(self.n_steps):
            elapsed_years = step * dt

            uniforms = rng.random(n_paths)
            shocks = norm.ppf(np.clip(uniforms, 1e-6, 1 - 1e-6))

            active_idx = np.where(~defaulted)[0]
            a = assets[active_idx]
            liab = liabilities[active_idx]
            base = asset_base[active_idx]

            # Asset volatility is higher when assets are close to liabilities.
            vol = np.where(a < p["stress_vol_trigger"] * liab, vol_stress, vol_normal)
            vol_sum[active_idx] += vol
            vol_count[active_idx] += 1

            drift = (rf if risk_neutral else p["expected_asset_return"]) - dividend - 0.5 * vol ** 2
            a_new = a * np.exp(drift * dt + vol * np.sqrt(dt) * shocks[active_idx])

            # The GSE grows (adds assets and matching liabilities) only when its
            # liability-to-asset ratio is below target.
            growing = (target_ratio - liab / a_new) > 0
            asset_growth = np.zeros_like(a_new)
            liab_growth = np.zeros_like(liab)
            asset_growth[growing] = base[growing] * (growth_factor - 1)
            liab_growth[growing] = base[growing] * (growth_factor - 1) * new_liab_per_asset

            a = a_new + asset_growth
            liab = liab + liab_growth
            base = base * growth_factor

            # Liabilities accrue interest at the risk-free rate plus a funding spread.
            liab = liab * np.exp((rf + p["liability_funding_spread"]) * dt)

            # Gradual adjustment of liabilities toward the target ratio.
            if step % adjust_every == 0:
                rate = np.where(growing, rate_up, rate_down)
                liab = liab + rate * (target_ratio - liab / a) * a

            # Periodic regulatory solvency check.
            if step % check_every == 0:
                default_now = a < p["default_trigger"] * liab
                idx = active_idx[default_now]
                defaulted[idx] = True
                default_step[idx] = step
                shortfall = liab[default_now] - a[default_now]
                loss[idx] = np.exp(-rf * elapsed_years) * shortfall if risk_neutral else shortfall

            assets[active_idx] = a
            liabilities[active_idx] = liab
            asset_base[active_idx] = base

        vol_avg = np.divide(vol_sum, vol_count, out=np.zeros_like(vol_sum), where=vol_count != 0)
        return pd.DataFrame({
            "path_id": np.arange(n_paths),
            "defaulted": defaulted,
            "default_step": default_step,
            "discounted_loss": loss,
            "vol_avg": vol_avg,
        })
