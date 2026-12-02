"""
Agent 15: Journal and Coach
Logs every trade with user's reason, analyzes closed & open trades in a weekly review,
detects specific beginner mistakes (moving stop wider, oversizing, revenge trading,
trading on red market light, breaking rules), computes a Rule-Follow Score (0–100%),
and explains coaching lessons in simple plain English.
"""

from datetime import datetime, timedelta
from typing import Any, Dict, List

from database import TradingDatabase


def generate_weekly_coach_report(db: TradingDatabase) -> Dict[str, Any]:
    """Inspect recent trades and journal entries to spot mistakes and give plain-English lessons."""
    all_trades = db.get_trades()
    journal_entries = db.get_journal_entries()
    settings = db.get_all_settings()
    account = db.get_account()

    cutoff = datetime.utcnow() - timedelta(days=7)
    recent_trades = []
    for t in all_trades:
        try:
            if datetime.fromisoformat(t["opened_at"]) >= cutoff:
                recent_trades.append(t)
        except Exception:
            recent_trades.append(t)

    if not all_trades:
        return {
            "total_trades_reviewed": 0,
            "weekly_trades": 0,
            "rule_follow_score": 100,
            "mistakes": [],
            "lessons": [
                "No paper trades logged yet. Start by analyzing Nvidia, Intel, Microsoft, Tesla, or Bitcoin and paper-trading only setups that earn a clear BUY verdict.",
                "Remember: 'NO TRADE TODAY' is often the smartest decision when setups are weak.",
            ],
            "journal_count": len(journal_entries),
        }

    mistakes: List[str] = []
    lessons: List[str] = []
    deductions = 0
    max_risk_allowed = float(account["starting_capital_inr"]) * (float(settings.get("risk_per_trade_pct", 2.0)) / 100.0)

    # Check chronological order for revenge trading (re-entering within 2 hours of a loss)
    chrono = list(reversed(all_trades))
    for idx, t in enumerate(chrono):
        # 1) Moved stop-loss wider
        if int(t.get("stop_moved_wider", 0)) == 1:
            mistakes.append(f"Moved Stop-Loss wider on {t['symbol']} (Trade #{t['id']}).")
            deductions += 20

        # 2) Oversized beyond risk limit
        if float(t.get("risk_inr", 0.0)) > max_risk_allowed * 1.1:
            mistakes.append(
                f"Oversized risk on {t['symbol']} (Rs. {t['risk_inr']:.2f} vs Rs. {max_risk_allowed:.2f} limit)."
            )
            deductions += 15

        # 3) Traded when Market Light was RED
        if str(t.get("market_light", "")).upper() == "RED":
            mistakes.append(f"Entered {t['symbol']} while Market Light was RED.")
            deductions += 15

        # 4) Missing journal reason
        if len(str(t.get("entry_reason", "")).strip()) < 5:
            mistakes.append(f"Trade #{t['id']} ({t['symbol']}) has no clear written reason.")
            deductions += 10

        # 5) Revenge trading detection: new trade opened within 2 hours of a closed losing trade
        if idx > 0:
            prev = chrono[idx - 1]
            if prev.get("status") == "CLOSED" and float(prev.get("pnl_inr", 0.0)) < 0 and prev.get("closed_at"):
                try:
                    prev_close = datetime.fromisoformat(prev["closed_at"])
                    cur_open = datetime.fromisoformat(t["opened_at"])
                    if 0 <= (cur_open - prev_close).total_seconds() <= 7200:
                        mistakes.append(
                            f"Possible revenge trade: Opened {t['symbol']} less than 2 hours after losing on {prev['symbol']}."
                        )
                        deductions += 20
                except Exception:
                    pass

    # Check journal entries marked as not following plan
    unplanned = [j for j in journal_entries if int(j.get("followed_plan", 1)) == 0]
    if unplanned:
        mistakes.append(f"You marked {len(unplanned)} journal entry(s) as 'Did not follow plan'.")
        deductions += min(25, len(unplanned) * 10)

    rule_follow_score = max(0, min(100, 100 - deductions))

    # Plain-English coaching lessons tailored to detected behavior
    if any("Moved Stop-Loss" in m for m in mistakes):
        lessons.append("Never widen a stop-loss after entering. A small Rs. 20 loss protects you from a Rs. 200 disaster.")
    if any("revenge trade" in m.lower() for m in mistakes):
        lessons.append("After a losing trade, close the app for the rest of the day. Trying to win money back fast usually causes a second loss.")
    if any("RED" in m for m in mistakes):
        lessons.append("Respect the Red Market Light. Even great stocks fall when the whole market is dropping.")
    if not mistakes:
        lessons.append("Great discipline! You followed every risk rule on your paper trades. Keep logging your reason before every trade.")
        lessons.append("Compare your actual win rate against the app's estimated win chance after 20+ paper trades.")

    return {
        "total_trades_reviewed": len(all_trades),
        "weekly_trades": len(recent_trades),
        "rule_follow_score": rule_follow_score,
        "mistakes": mistakes[:8],
        "lessons": lessons[:5],
        "journal_count": len(journal_entries),
    }
