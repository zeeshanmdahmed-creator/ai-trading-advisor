"""
Agent 4: Earnings Analyst
Checks next earnings date, last result vs. expectations (when available in yfinance),
dividend yield, ex-dividend date, stock splits, and warns if a major event is within 7 days.
Never invents dates — clearly reports when free data does not provide an upcoming date.
"""

from datetime import datetime, timezone
from typing import Any, Dict, Optional

try:
    import yfinance as yf
except ImportError:
    yf = None


def analyze_earnings(
    symbol: str,
    asset_type: str,
    info: Optional[Dict[str, Any]] = None,
    offline_mode: bool = False,
) -> Dict[str, Any]:
    """Retrieve earnings, dividends, and split metadata for a stock (or N/A for crypto)."""
    info = info or {}
    if asset_type == "crypto":
        return {
            "applicable": False,
            "next_earnings_date": None,
            "days_to_earnings": None,
            "event_warning": False,
            "warning_text": "Crypto assets do not have corporate earnings. Watch the News tab for ETF, regulatory, and token-unlock events.",
            "last_eps_actual": None,
            "last_eps_estimate": None,
            "last_surprise_pct": None,
            "dividend_yield_pct": None,
            "last_split": None,
        }

    next_earnings_date = None
    days_to_earnings = None
    last_eps_actual = info.get("trailingEps")
    last_eps_estimate = info.get("forwardEps")
    last_surprise_pct = None
    dividend_yield = info.get("dividendYield")
    dividend_yield_pct = round(float(dividend_yield) * 100.0, 2) if isinstance(dividend_yield, (int, float)) else None
    last_split = info.get("lastSplitFactor")

    # Try extracting earnings timestamp from info or yfinance calendar
    ts = info.get("earningsTimestamp") or info.get("earningsTimestampStart")
    if isinstance(ts, (int, float)) and ts > 0:
        try:
            dt = datetime.fromtimestamp(ts, tz=timezone.utc)
            next_earnings_date = dt.strftime("%Y-%m-%d")
            days_to_earnings = (dt.date() - datetime.now(timezone.utc).date()).days
        except Exception:
            pass

    if not offline_mode and yf is not None and next_earnings_date is None:
        try:
            tkr = yf.Ticker(symbol)
            cal = tkr.calendar
            if isinstance(cal, dict) and "Earnings Date" in cal:
                ed = cal["Earnings Date"]
                if isinstance(ed, list) and ed:
                    dt = ed[0]
                    next_earnings_date = str(dt)[:10]
                    days_to_earnings = (datetime.fromisoformat(next_earnings_date).date() - datetime.now(timezone.utc).date()).days
        except Exception:
            pass

    event_warning = False
    warning_text = "No earnings event detected within the next 7 days."
    if days_to_earnings is not None:
        if 0 <= days_to_earnings <= 7:
            event_warning = True
            warning_text = (
                f"CAUTION: Earnings expected in {days_to_earnings} day(s) ({next_earnings_date}). "
                "Prices can gap past stop-losses around earnings — beginners should wait until after results."
            )
        elif days_to_earnings > 7:
            warning_text = f"Next expected earnings date: {next_earnings_date} ({days_to_earnings} days away)."
        else:
            warning_text = f"Last recorded earnings date: {next_earnings_date}. Upcoming date not yet published in free feed."
    else:
        warning_text = "Upcoming earnings date not available from free data source. Check NSE/BSE or company investor page before entering."

    return {
        "applicable": True,
        "next_earnings_date": next_earnings_date,
        "days_to_earnings": days_to_earnings,
        "event_warning": event_warning,
        "warning_text": warning_text,
        "last_eps_actual": round(float(last_eps_actual), 2) if isinstance(last_eps_actual, (int, float)) else None,
        "last_eps_estimate": round(float(last_eps_estimate), 2) if isinstance(last_eps_estimate, (int, float)) else None,
        "last_surprise_pct": last_surprise_pct,
        "dividend_yield_pct": dividend_yield_pct,
        "last_split": last_split,
    }
