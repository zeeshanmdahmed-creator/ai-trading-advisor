"""
Agent 16: Compliance and Ethics Screen
Optional filter that blocks:
1) Penny stocks (< Rs. 20 or < $1 native)
2) Illiquid assets (average daily turnover < Rs. 5,00,000)
3) Pump-and-dump patterns (extreme parabolic 10-day surge > 60% with sudden volume blowoff)
4) Optional Shariah / Halal screen (excludes interest-based finance/banking, alcohol,
   gambling, tobacco, adult entertainment, pork/non-halal, and conventional weapons).
"""

from typing import Any, Dict, List, Optional

import pandas as pd

NON_HALAL_KEYWORDS = [
    "bank",
    "banking",
    "financial services",
    "credit services",
    "insurance",
    "mortgage",
    "alcohol",
    "breweries",
    "distillers",
    "wineries",
    "beverages - wineries",
    "tobacco",
    "gambling",
    "casino",
    "resorts & casinos",
    "adult",
    "aerospace & defense",
    "weapons",
    "pork",
    "nbfc",
    "microfinance",
]

NON_HALAL_SYMBOLS = {
    "HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS", "KOTAKBANK.NS", "AXISBANK.NS",
    "BAJFINANCE.NS", "ITC.NS", "UBL.NS", "UNITDSPR.NS", "JPM", "BAC", "WFC",
    "C", "GS", "MS", "MO", "PM", "BTI", "LVS", "MGM", "WYNN", "BUD", "DEO",
}


def run_compliance_and_ethics_screen(
    symbol: str,
    asset_type: str,
    df_inr: pd.DataFrame,
    latest_price_native: float,
    latest_price_inr: float,
    sector: str,
    industry: str,
    info: Optional[Dict[str, Any]] = None,
    penny_filter_enabled: bool = True,
    ethical_screen_enabled: bool = False,
) -> Dict[str, Any]:
    """Screen asset for safety (penny/illiquid/pump-and-dump) and optional Shariah/halal rules."""
    info = info or {}
    failures: List[str] = []
    warnings: List[str] = []

    # 1) Penny stock filter
    if penny_filter_enabled and asset_type != "crypto":
        if (asset_type == "in_stock" and latest_price_inr < 20.0) or (
            asset_type == "us_stock" and latest_price_native < 1.0
        ):
            failures.append(
                f"Penny stock filter: Price (Rs. {latest_price_inr:,.2f}) is below the beginner safety floor."
            )

    # 2) Illiquidity filter
    if penny_filter_enabled and "Volume" in df_inr.columns and len(df_inr) >= 10:
        avg_vol = float(df_inr["Volume"].tail(20).mean())
        avg_turnover_inr = avg_vol * latest_price_inr
        if avg_vol > 0 and avg_turnover_inr < 500_000:
            failures.append(
                f"Illiquid asset: Average daily turnover (Rs. {avg_turnover_inr:,.0f}) is too low for clean exits."
            )

    # 3) Pump-and-dump pattern check
    if penny_filter_enabled and len(df_inr) >= 15:
        price_10d_ago = float(df_inr["Close"].iloc[-11])
        gain_10d_pct = ((latest_price_inr - price_10d_ago) / max(price_10d_ago, 1e-9)) * 100.0
        recent_vol = float(df_inr["Volume"].tail(3).mean())
        base_vol = float(df_inr["Volume"].iloc[-20:-3].mean()) if len(df_inr) >= 20 else recent_vol
        vol_spike = recent_vol / max(base_vol, 1.0)
        if gain_10d_pct > 60.0 and vol_spike > 3.5:
            failures.append(
                f"Pump-and-dump warning: Price jumped {gain_10d_pct:.1f}% in 10 days on {vol_spike:.1f}x volume spike."
            )

    # 4) Optional Shariah / Halal screen
    shariah_status = "Not Enabled"
    if ethical_screen_enabled:
        combined_text = f"{sector} {industry} {info.get('longBusinessSummary', '')[:400]}".lower()
        matched = [kw for kw in NON_HALAL_KEYWORDS if kw in combined_text]
        if symbol.upper() in NON_HALAL_SYMBOLS or matched:
            shariah_status = "Failed"
            reason_kw = ", ".join(matched[:3]) if matched else "conventional finance/tobacco/alcohol sector"
            failures.append(f"Shariah/Halal screen excluded this asset ({reason_kw}).")
        else:
            # Check debt-to-market-cap ratio if available (standard ~33% AAOIFI heuristic)
            total_debt = info.get("totalDebt")
            mkt_cap = info.get("marketCap")
            if isinstance(total_debt, (int, float)) and isinstance(mkt_cap, (int, float)) and mkt_cap > 0:
                debt_ratio = (total_debt / mkt_cap) * 100.0
                if debt_ratio > 33.0:
                    shariah_status = "Failed (High Interest Debt)"
                    failures.append(
                        f"Shariah/Halal screen: Total debt is {debt_ratio:.1f}% of market cap (exceeds 33% threshold)."
                    )
                else:
                    shariah_status = "Passed (Basic Sector & Debt Check)"
            else:
                shariah_status = "Passed (Basic Sector Check — verify financials independently)"
                warnings.append("Shariah screen uses free sector/debt data; verify detailed scholarly screening before live investing.")

    return {
        "passed": len(failures) == 0,
        "failures": failures,
        "warnings": warnings,
        "shariah_status": shariah_status,
    }
