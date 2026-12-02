"""
Agent 9: Trade Simulator
Runs a 10,000-path Geometric Brownian Motion (geometric random walk) Monte Carlo simulation.
- Daily volatility = std dev of last 60 daily log returns
- Drift = 0 by default (user-adjustable)
- Horizon = adjustable (default 20 days); crypto uses 365-day annualization, stocks 252
- Counts exact % hitting Target 1 first, % hitting Stop-Loss first, % still open
- Computes Expected Value per Rs. 1 risked (before and after fees)
- Returns ~150 sample paths for visual fan chart
"""

from typing import Any, Dict

import numpy as np
import pandas as pd


def run_monte_carlo_simulation(
    df_inr: pd.DataFrame,
    entry_inr: float,
    stop_inr: float,
    target_inr: float,
    asset_type: str = "us_stock",
    horizon_days: int = 20,
    drift_annual: float = 0.0,
    n_runs: int = 10000,
    fee_ratio_of_1r: float = 0.05,
    seed: int = 42,
) -> Dict[str, Any]:
    """Run vectorized 10,000-path geometric random walk Monte Carlo simulation."""
    closes = df_inr["Close"].astype(float).dropna()
    log_returns = np.log(closes / closes.shift(1)).dropna()
    recent_returns = log_returns.tail(60)
    daily_vol = float(recent_returns.std(ddof=1)) if len(recent_returns) >= 10 else 0.02
    daily_vol = max(0.002, min(0.20, daily_vol))

    trading_days_per_year = 365 if asset_type == "crypto" else 252
    annual_vol_pct = round(daily_vol * np.sqrt(trading_days_per_year) * 100.0, 2)
    daily_drift = float(drift_annual) / trading_days_per_year

    horizon = max(5, min(90, int(horizon_days)))
    runs = max(1000, int(n_runs))

    rng = np.random.default_rng(seed)
    z = rng.standard_normal(size=(runs, horizon))
    # Geometric random walk: S_t = S_{t-1} * exp((mu - 0.5*sigma^2) + sigma*Z)
    step_log_ret = (daily_drift - 0.5 * (daily_vol ** 2)) + daily_vol * z
    cum_log_ret = np.cumsum(step_log_ret, axis=1)
    paths = np.empty((runs, horizon + 1), dtype=np.float64)
    paths[:, 0] = entry_inr
    paths[:, 1:] = entry_inr * np.exp(cum_log_ret)

    # First-passage check: which barrier (Target or Stop) is hit first on each path?
    hit_target = paths[:, 1:] >= target_inr
    hit_stop = paths[:, 1:] <= stop_inr

    any_target = hit_target.any(axis=1)
    any_stop = hit_stop.any(axis=1)

    first_target_day = np.where(any_target, np.argmax(hit_target, axis=1) + 1, horizon + 99)
    first_stop_day = np.where(any_stop, np.argmax(hit_stop, axis=1) + 1, horizon + 99)

    won_mask = (first_target_day < first_stop_day) & any_target
    lost_mask = (first_stop_day <= first_target_day) & any_stop
    open_mask = (~won_mask) & (~lost_mask)

    target_hit_pct = round(float(won_mask.mean()) * 100.0, 2)
    stop_hit_pct = round(float(lost_mask.mean()) * 100.0, 2)
    still_open_pct = round(float(open_mask.mean()) * 100.0, 2)

    # Expected Value per Rs. 1 risked (using actual terminal R for open paths)
    risk_per_unit = max(1e-6, entry_inr - stop_inr)
    rr = (target_inr - entry_inr) / risk_per_unit

    r_outcomes = np.empty(runs, dtype=np.float64)
    r_outcomes[won_mask] = rr
    r_outcomes[lost_mask] = -1.0
    r_outcomes[open_mask] = (paths[open_mask, -1] - entry_inr) / risk_per_unit

    ev_before_fees = round(float(r_outcomes.mean()), 3)
    ev_after_fees = round(ev_before_fees - float(fee_ratio_of_1r), 3)

    # Select 150 sample paths for plotting
    sample_count = min(150, runs)
    sample_paths = paths[:sample_count, :].tolist()
    median_path = np.median(paths, axis=0).tolist()
    p10_path = np.percentile(paths, 10, axis=0).tolist()
    p90_path = np.percentile(paths, 90, axis=0).tolist()

    return {
        "n_runs": runs,
        "horizon_days": horizon,
        "trading_days_per_year": trading_days_per_year,
        "daily_vol_pct": round(daily_vol * 100.0, 2),
        "annual_vol_pct": annual_vol_pct,
        "drift_annual": drift_annual,
        "target_hit_pct": target_hit_pct,
        "stop_hit_pct": stop_hit_pct,
        "still_open_pct": still_open_pct,
        "ev_before_fees_per_1r": ev_before_fees,
        "ev_after_fees_per_1r": ev_after_fees,
        "sample_paths": sample_paths,
        "median_path": median_path,
        "p10_path": p10_path,
        "p90_path": p90_path,
        "estimate_label": "Estimate from 10,000 geometric random-walk runs (not guaranteed).",
    }
