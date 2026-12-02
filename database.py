"""
database.py — Local SQLite database layer for AI Trading Advisor.
Stores settings, virtual paper account, open/closed paper trades,
trade journal, watchlist, price/news alerts, and full audit log.
"""

import json
import os
import sqlite3
from datetime import datetime, date
from typing import Any, Dict, List, Optional

from config import DEFAULT_SETTINGS, PRESET_ASSETS

DB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
DEFAULT_DB_PATH = os.path.join(DB_DIR, "trading_advisor.db")


class TradingDatabase:
    """Manages all local SQLite persistence for the app."""

    def __init__(self, db_path: str = DEFAULT_DB_PATH):
        self.db_path = db_path
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_schema()
        self._seed_defaults()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.executescript(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS paper_account (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    starting_capital_inr REAL NOT NULL,
                    cash_inr REAL NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    asset_name TEXT NOT NULL,
                    asset_type TEXT NOT NULL,
                    sector TEXT DEFAULT 'Unknown',
                    side TEXT NOT NULL DEFAULT 'BUY',
                    status TEXT NOT NULL DEFAULT 'OPEN',
                    units REAL NOT NULL,
                    entry_price_inr REAL NOT NULL,
                    stop_loss_inr REAL NOT NULL,
                    initial_stop_inr REAL NOT NULL,
                    target1_inr REAL NOT NULL,
                    target2_inr REAL NOT NULL,
                    trailing_stop_inr REAL,
                    time_stop_days INTEGER DEFAULT 20,
                    fees_inr REAL DEFAULT 0.0,
                    risk_inr REAL NOT NULL,
                    estimated_win_pct REAL DEFAULT 0.0,
                    verdict_score REAL DEFAULT 0.0,
                    market_light TEXT DEFAULT 'AMBER',
                    entry_reason TEXT DEFAULT '',
                    exit_price_inr REAL,
                    exit_reason TEXT,
                    pnl_inr REAL DEFAULT 0.0,
                    r_multiple REAL DEFAULT 0.0,
                    stop_moved_wider INTEGER DEFAULT 0,
                    opened_at TEXT NOT NULL,
                    closed_at TEXT
                );

                CREATE TABLE IF NOT EXISTS journal (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    trade_id INTEGER,
                    symbol TEXT NOT NULL,
                    entry_reason TEXT NOT NULL,
                    emotion TEXT DEFAULT 'Calm',
                    followed_plan INTEGER DEFAULT 1,
                    notes TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(trade_id) REFERENCES trades(id)
                );

                CREATE TABLE IF NOT EXISTS watchlist (
                    symbol TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    asset_type TEXT NOT NULL,
                    sector TEXT DEFAULT 'Unknown',
                    added_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    alert_type TEXT NOT NULL,
                    target_price_inr REAL,
                    condition TEXT DEFAULT 'BELOW',
                    note TEXT DEFAULT '',
                    active INTEGER DEFAULT 1,
                    triggered INTEGER DEFAULT 0,
                    triggered_at TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    action TEXT NOT NULL,
                    symbol TEXT,
                    details TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            conn.commit()

    def _seed_defaults(self) -> None:
        with self._connect() as conn:
            cur = conn.cursor()
            for k, v in DEFAULT_SETTINGS.items():
                cur.execute(
                    "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                    (k, json.dumps(v)),
                )
            cur.execute("SELECT COUNT(*) FROM paper_account")
            if cur.fetchone()[0] == 0:
                cap = float(DEFAULT_SETTINGS["starting_capital_inr"])
                cur.execute(
                    "INSERT INTO paper_account (id, starting_capital_inr, cash_inr, updated_at) VALUES (1, ?, ?, ?)",
                    (cap, cap, datetime.utcnow().isoformat()),
                )
            cur.execute("SELECT COUNT(*) FROM watchlist")
            if cur.fetchone()[0] == 0:
                now = datetime.utcnow().isoformat()
                for item in PRESET_ASSETS:
                    cur.execute(
                        "INSERT OR IGNORE INTO watchlist (symbol, name, asset_type, sector, added_at) VALUES (?, ?, ?, ?, ?)",
                        (item["symbol"], item["name"], item["asset_type"], item["sector"], now),
                    )
            conn.commit()

    # ---------------- Settings ----------------
    def get_all_settings(self) -> Dict[str, Any]:
        settings = dict(DEFAULT_SETTINGS)
        with self._connect() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
            for r in rows:
                try:
                    settings[r["key"]] = json.loads(r["value"])
                except json.JSONDecodeError:
                    settings[r["key"]] = r["value"]
        return settings

    def set_setting(self, key: str, value: Any) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (key, json.dumps(value)),
            )
            conn.commit()

    # ---------------- Paper Account ----------------
    def get_account(self) -> Dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM paper_account WHERE id = 1").fetchone()
            return dict(row) if row else {"starting_capital_inr": 1000.0, "cash_inr": 1000.0}

    def update_cash(self, new_cash_inr: float) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE paper_account SET cash_inr = ?, updated_at = ? WHERE id = 1",
                (round(float(new_cash_inr), 2), datetime.utcnow().isoformat()),
            )
            conn.commit()

    def reset_account(self, new_capital_inr: float) -> None:
        cap = max(100.0, float(new_capital_inr))
        with self._connect() as conn:
            conn.execute("DELETE FROM trades")
            conn.execute("DELETE FROM journal")
            conn.execute(
                "UPDATE paper_account SET starting_capital_inr = ?, cash_inr = ?, updated_at = ? WHERE id = 1",
                (cap, cap, datetime.utcnow().isoformat()),
            )
            conn.commit()
        self.set_setting("starting_capital_inr", cap)
        self.log_audit("RESET_ACCOUNT", None, f"Virtual paper account reset to Rs. {cap:.2f}")

    # ---------------- Trades ----------------
    def add_trade(self, trade: Dict[str, Any]) -> int:
        now = datetime.utcnow().isoformat()
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO trades (
                    symbol, asset_name, asset_type, sector, side, status, units,
                    entry_price_inr, stop_loss_inr, initial_stop_inr, target1_inr, target2_inr,
                    trailing_stop_inr, time_stop_days, fees_inr, risk_inr,
                    estimated_win_pct, verdict_score, market_light, entry_reason, opened_at
                ) VALUES (?, ?, ?, ?, 'BUY', 'OPEN', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    trade["symbol"],
                    trade["asset_name"],
                    trade["asset_type"],
                    trade.get("sector", "Unknown"),
                    float(trade["units"]),
                    float(trade["entry_price_inr"]),
                    float(trade["stop_loss_inr"]),
                    float(trade["stop_loss_inr"]),
                    float(trade["target1_inr"]),
                    float(trade["target2_inr"]),
                    float(trade["stop_loss_inr"]),
                    int(trade.get("time_stop_days", 20)),
                    float(trade.get("fees_inr", 0.0)),
                    float(trade["risk_inr"]),
                    float(trade.get("estimated_win_pct", 0.0)),
                    float(trade.get("verdict_score", 0.0)),
                    str(trade.get("market_light", "AMBER")),
                    trade.get("entry_reason", ""),
                    now,
                ),
            )
            trade_id = cur.lastrowid
            conn.commit()
        return int(trade_id)

    def get_trades(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM trades WHERE status = ? ORDER BY id DESC", (status,)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM trades ORDER BY id DESC").fetchall()
            return [dict(r) for r in rows]

    def get_trade_by_id(self, trade_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM trades WHERE id = ?", (trade_id,)).fetchone()
            return dict(row) if row else None

    def update_trade_stop(self, trade_id: int, new_stop_inr: float) -> None:
        trade = self.get_trade_by_id(trade_id)
        if not trade:
            return
        moved_wider = 1 if new_stop_inr < float(trade["initial_stop_inr"]) else int(trade["stop_moved_wider"])
        with self._connect() as conn:
            conn.execute(
                "UPDATE trades SET stop_loss_inr = ?, trailing_stop_inr = ?, stop_moved_wider = ? WHERE id = ?",
                (float(new_stop_inr), float(new_stop_inr), moved_wider, trade_id),
            )
            conn.commit()

    def close_trade(self, trade_id: int, exit_price_inr: float, exit_reason: str, exit_fees_inr: float = 0.0) -> Optional[Dict[str, Any]]:
        trade = self.get_trade_by_id(trade_id)
        if not trade or trade["status"] != "OPEN":
            return None
        units = float(trade["units"])
        entry_val = units * float(trade["entry_price_inr"])
        exit_val = units * float(exit_price_inr)
        total_fees = float(trade["fees_inr"]) + float(exit_fees_inr)
        pnl_inr = round((exit_val - entry_val) - total_fees, 2)
        risk_inr = max(0.01, float(trade["risk_inr"]))
        r_mult = round(pnl_inr / risk_inr, 2)
        now = datetime.utcnow().isoformat()

        with self._connect() as conn:
            conn.execute(
                """
                UPDATE trades
                SET status = 'CLOSED', exit_price_inr = ?, exit_reason = ?,
                    fees_inr = ?, pnl_inr = ?, r_multiple = ?, closed_at = ?
                WHERE id = ?
                """,
                (float(exit_price_inr), exit_reason, round(total_fees, 2), pnl_inr, r_mult, now, trade_id),
            )
            conn.commit()

        # Credit proceeds back to paper cash
        acct = self.get_account()
        new_cash = float(acct["cash_inr"]) + exit_val - float(exit_fees_inr)
        self.update_cash(new_cash)
        self.log_audit(
            "CLOSE_PAPER_TRADE",
            trade["symbol"],
            f"Closed trade #{trade_id} at Rs. {exit_price_inr:.2f} ({exit_reason}). P&L: Rs. {pnl_inr:+.2f} ({r_mult:+.2f}R)",
        )
        return self.get_trade_by_id(trade_id)

    def get_today_realized_pnl(self) -> float:
        today_prefix = date.today().isoformat()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(pnl_inr), 0.0) as total FROM trades WHERE status = 'CLOSED' AND closed_at LIKE ?",
                (f"{today_prefix}%",),
            ).fetchone()
            return float(row["total"]) if row else 0.0

    # ---------------- Journal ----------------
    def add_journal_entry(
        self,
        symbol: str,
        entry_reason: str,
        emotion: str = "Calm",
        followed_plan: bool = True,
        notes: str = "",
        trade_id: Optional[int] = None,
    ) -> int:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO journal (trade_id, symbol, entry_reason, emotion, followed_plan, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (trade_id, symbol, entry_reason, emotion, 1 if followed_plan else 0, notes, datetime.utcnow().isoformat()),
            )
            conn.commit()
            return int(cur.lastrowid)

    def get_journal_entries(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM journal ORDER BY id DESC").fetchall()
            return [dict(r) for r in rows]

    # ---------------- Watchlist ----------------
    def get_watchlist(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM watchlist ORDER BY symbol ASC").fetchall()
            return [dict(r) for r in rows]

    def add_to_watchlist(self, symbol: str, name: str, asset_type: str, sector: str = "Unknown") -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO watchlist (symbol, name, asset_type, sector, added_at) VALUES (?, ?, ?, ?, ?)",
                (symbol.upper(), name, asset_type, sector, datetime.utcnow().isoformat()),
            )
            conn.commit()

    def remove_from_watchlist(self, symbol: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM watchlist WHERE symbol = ?", (symbol.upper(),))
            conn.commit()

    # ---------------- Alerts ----------------
    def add_alert(
        self,
        symbol: str,
        alert_type: str,
        target_price_inr: Optional[float] = None,
        condition: str = "BELOW",
        note: str = "",
    ) -> int:
        with self._connect() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO alerts (symbol, alert_type, target_price_inr, condition, note, active, triggered, created_at)
                VALUES (?, ?, ?, ?, ?, 1, 0, ?)
                """,
                (symbol.upper(), alert_type, target_price_inr, condition, note, datetime.utcnow().isoformat()),
            )
            conn.commit()
            return int(cur.lastrowid)

    def get_alerts(self, active_only: bool = False) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            if active_only:
                rows = conn.execute("SELECT * FROM alerts WHERE active = 1 ORDER BY id DESC").fetchall()
            else:
                rows = conn.execute("SELECT * FROM alerts ORDER BY id DESC").fetchall()
            return [dict(r) for r in rows]

    def mark_alert_triggered(self, alert_id: int) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE alerts SET triggered = 1, active = 0, triggered_at = ? WHERE id = ?",
                (datetime.utcnow().isoformat(), alert_id),
            )
            conn.commit()

    def delete_alert(self, alert_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM alerts WHERE id = ?", (alert_id,))
            conn.commit()

    # ---------------- Audit Log ----------------
    def log_audit(self, action: str, symbol: Optional[str], details: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO audit_log (action, symbol, details, created_at) VALUES (?, ?, ?, ?)",
                (action, symbol, details, datetime.utcnow().isoformat()),
            )
            conn.commit()

    def get_audit_log(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]
