"""
Agent 11: Price Alerts
Evaluates user-defined price level alerts (ABOVE / BELOW) and high-importance / red-flag
news alerts on refresh or while the app is open. Supports optional Telegram Bot notifications.
"""

import os
from typing import Any, Dict, List, Optional

import requests

from database import TradingDatabase


def send_telegram_alert(message: str, bot_token: Optional[str] = None, chat_id: Optional[str] = None) -> bool:
    """Send an optional Telegram notification if token and chat_id are configured.

    chat_id may hold several IDs separated by commas (e.g. "111111,222222") so
    alerts can go to the owner and friends who have started the bot. Returns True
    if at least one message was delivered.
    """
    token = (bot_token or os.getenv("TELEGRAM_BOT_TOKEN", "")).strip()
    cid = (chat_id or os.getenv("TELEGRAM_CHAT_ID", "")).strip()
    if not token or not cid:
        return False
    chat_ids = [c.strip() for c in cid.split(",") if c.strip()]
    sent_any = False
    for one_id in chat_ids:
        try:
            url = f"https://api.telegram.org/bot{token}/sendMessage"
            resp = requests.post(url, json={"chat_id": one_id, "text": message}, timeout=8)
            if resp.status_code == 200:
                sent_any = True
        except Exception:
            continue
    return sent_any


def check_price_alerts(
    db: TradingDatabase,
    live_prices_inr: Dict[str, float],
    bot_token: Optional[str] = None,
    chat_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Check all active price alerts against current INR prices and trigger matches."""
    triggered_list: List[Dict[str, Any]] = []
    active_alerts = db.get_alerts(active_only=True)

    for alert in active_alerts:
        if alert["alert_type"] != "PRICE":
            continue
        sym = alert["symbol"].upper()
        if sym not in live_prices_inr or alert["target_price_inr"] is None:
            continue

        cur_price = float(live_prices_inr[sym])
        target = float(alert["target_price_inr"])
        cond = (alert["condition"] or "BELOW").upper()

        hit = (cond == "BELOW" and cur_price <= target) or (cond == "ABOVE" and cur_price >= target)
        if hit:
            db.mark_alert_triggered(alert["id"])
            msg = (
                f"PRICE ALERT TRIGGERED: {sym} is now Rs. {cur_price:,.2f} "
                f"({cond} your target Rs. {target:,.2f}). Note: {alert.get('note', '')}"
            )
            send_telegram_alert(msg, bot_token=bot_token, chat_id=chat_id)
            db.log_audit("ALERT_TRIGGERED", sym, msg)
            triggered_list.append({**alert, "current_price_inr": cur_price, "message": msg})

    return triggered_list


def check_news_alerts(
    symbol: str,
    news_result: Dict[str, Any],
    held_symbols: List[str],
    bot_token: Optional[str] = None,
    chat_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Flag importance 4–5 stories or any red flag on an asset the user holds."""
    alerts: List[Dict[str, Any]] = []
    is_held = symbol.upper() in {s.upper() for s in held_symbols}

    for story in news_result.get("stories", []):
        if story["has_red_flag"] or (story["importance"] >= 4 and is_held):
            severity = "RED FLAG" if story["has_red_flag"] else f"HIGH IMPORTANCE ({story['importance']}/5)"
            msg = f"[{severity}] {symbol}: {story['title']} ({story['link']})"
            if is_held:
                send_telegram_alert(msg, bot_token=bot_token, chat_id=chat_id)
            alerts.append({"symbol": symbol, "severity": severity, "title": story["title"], "link": story["link"]})

    return alerts
