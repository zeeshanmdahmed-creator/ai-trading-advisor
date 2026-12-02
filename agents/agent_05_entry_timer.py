"""
Agent 5: Entry Timer
Defines the exact buy zone, trigger conditions, and a strict 'Do Not Chase' upper limit
so beginners never buy extended spikes.
"""

from typing import Any, Dict, List


def plan_entry(chart: Dict[str, Any]) -> Dict[str, Any]:
    """
    Compute Buy Zone (low–high), Do-Not-Chase limit, and entry status from Chart Scanner output.
    """
    price = float(chart["price_inr"])
    sma20 = float(chart["sma20"])
    atr = float(chart["atr14"])
    support_20 = float(chart["support_20"])
    is_breakout = bool(chart["is_breakout"])

    # Anchor buy zone near 20-SMA pullback or current breakout zone
    if is_breakout:
        buy_low = round(max(support_20, price - 0.5 * atr), 2)
        buy_high = round(price + 0.35 * atr, 2)
    else:
        anchor = sma20 if price >= sma20 * 0.96 else price
        buy_low = round(max(support_20, anchor - 0.5 * atr), 2)
        buy_high = round(anchor + 0.4 * atr, 2)

    if buy_low > buy_high:
        buy_low, buy_high = round(price * 0.985, 2), round(price * 1.01, 2)

    do_not_chase = round(buy_high + 0.25 * atr, 2)
    entry_price_inr = round(min(price, buy_high), 2)
    if entry_price_inr < buy_low:
        entry_price_inr = round(price, 2)

    # Distance from 20-SMA in %
    extension_pct = round(((price - sma20) / max(sma20, 1e-9)) * 100.0, 2)

    if price > do_not_chase:
        entry_status = "EXTENDED"
        in_buy_zone = False
        trigger_note = f"Price is extended above Rs. {do_not_chase:,.2f}. Wait for a pullback into Rs. {buy_low:,.2f} – Rs. {buy_high:,.2f}."
    elif buy_low <= price <= buy_high:
        entry_status = "IN_BUY_ZONE"
        in_buy_zone = True
        trigger_note = f"Price is inside the buy zone (Rs. {buy_low:,.2f} – Rs. {buy_high:,.2f})."
    else:
        entry_status = "BELOW_ZONE"
        in_buy_zone = False
        trigger_note = f"Price is below the buy zone. Wait for price to reclaim Rs. {buy_low:,.2f} with volume."

    triggers: List[str] = [
        f"Price holds between Rs. {buy_low:,.2f} and Rs. {buy_high:,.2f}",
        f"Do NOT buy if price jumps above Rs. {do_not_chase:,.2f} (Do-Not-Chase limit)",
        "Daily close stays above support with steady or rising volume",
    ]

    return {
        "entry_price_inr": entry_price_inr,
        "buy_zone_low": buy_low,
        "buy_zone_high": buy_high,
        "do_not_chase_limit": do_not_chase,
        "extension_from_sma20_pct": extension_pct,
        "entry_status": entry_status,
        "in_buy_zone": in_buy_zone,
        "trigger_note": trigger_note,
        "triggers": triggers,
    }
