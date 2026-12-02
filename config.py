"""
config.py — Central constants, default starter risk rules, preset assets,
sector correlation map, and beginner glossary for AI Trading Advisor.
"""

APP_NAME = "AI Trading Advisor"
DISCLAIMER_TEXT = "Educational tool, not financial advice. Trading can lose money."

# Enforced starter risk rules for Rs. 1,000 beginner account
DEFAULT_SETTINGS = {
    "starting_capital_inr": 1000.0,
    "risk_per_trade_pct": 2.0,          # Max 2% = Rs. 20 on Rs. 1,000
    "daily_loss_limit_pct": 5.0,        # Max 5% = Rs. 50 daily lock
    "max_open_trades": 2,               # Maximum 2 concurrent positions
    "cash_reserve_pct": 30.0,           # Minimum 30% stays in cash
    "min_reward_risk": 2.0,             # Minimum 2:1 reward-to-risk
    "max_cost_pct_of_profit": 10.0,     # Skip trade if costs > 10% of expected profit
    "sim_horizon_days": 20,             # Default 20-day Monte Carlo horizon
    "sim_drift": 0.0,                   # Default 0 drift (conservative)
    "sim_runs": 10000,                  # 10,000 Monte Carlo paths
    "language": "en",                   # en, hi, te, ur
    "theme": "light",                   # light (cream) or dark
    "ethical_screen_enabled": False,    # Optional Shariah / Halal screen
    "penny_filter_enabled": True,       # Filter penny/illiquid/pump-and-dump
    "ai_provider": "none",              # none, openai, gemini, claude
    "onboarding_completed": False,
    "risk_profile": "Conservative Beginner",
}

# Preset acceptance-test and starter watchlist assets
PRESET_ASSETS = [
    {"symbol": "NVDA", "name": "Nvidia", "asset_type": "us_stock", "sector": "Semiconductors"},
    {"symbol": "INTC", "name": "Intel", "asset_type": "us_stock", "sector": "Semiconductors"},
    {"symbol": "MSFT", "name": "Microsoft", "asset_type": "us_stock", "sector": "Software"},
    {"symbol": "TSLA", "name": "Tesla", "asset_type": "us_stock", "sector": "Auto & EV"},
    {"symbol": "BTC-USD", "name": "Bitcoin", "asset_type": "crypto", "sector": "Crypto"},
    {"symbol": "RELIANCE.NS", "name": "Reliance Industries", "asset_type": "in_stock", "sector": "Energy & Conglomerate"},
    {"symbol": "TCS.NS", "name": "Tata Consultancy Services", "asset_type": "in_stock", "sector": "IT Services"},
    {"symbol": "INFY.NS", "name": "Infosys", "asset_type": "in_stock", "sector": "IT Services"},
    {"symbol": "ITC.NS", "name": "ITC Limited", "asset_type": "in_stock", "sector": "FMCG"},
    {"symbol": "TATAMOTORS.NS", "name": "Tata Motors", "asset_type": "in_stock", "sector": "Auto & EV"},
    # Extra free markets: commodities, ETFs, forex (prices shown in Rs.)
    {"symbol": "GC=F", "name": "Gold (COMEX Future)", "asset_type": "commodity", "sector": "Commodity"},
    {"symbol": "SI=F", "name": "Silver (COMEX Future)", "asset_type": "commodity", "sector": "Commodity"},
    {"symbol": "SPY", "name": "SPDR S&P 500 ETF", "asset_type": "etf", "sector": "US ETF"},
    {"symbol": "QQQ", "name": "Invesco QQQ (Nasdaq-100 ETF)", "asset_type": "etf", "sector": "US ETF"},
    {"symbol": "NIFTYBEES.NS", "name": "Nippon Nifty BeES ETF", "asset_type": "etf", "sector": "Indian ETF"},
    {"symbol": "GOLDBEES.NS", "name": "Nippon Gold BeES ETF", "asset_type": "etf", "sector": "Indian ETF"},
    {"symbol": "USDINR=X", "name": "US Dollar / Indian Rupee", "asset_type": "forex", "sector": "Forex"},
    {"symbol": "EURUSD=X", "name": "Euro / US Dollar", "asset_type": "forex", "sector": "Forex"},
    {"symbol": "GBPUSD=X", "name": "British Pound / US Dollar", "asset_type": "forex", "sector": "Forex"},
]

# Nifty 50 constituents (NSE tickers) used by the Home morning auto-scan.
# Note: index membership changes over time; this preset list is a starting
# point and the app never invents prices for symbols that stop trading.
NIFTY50_TICKERS = [
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ICICIBANK.NS", "INFY.NS",
    "HINDUNILVR.NS", "ITC.NS", "SBIN.NS", "BHARTIARTL.NS", "KOTAKBANK.NS",
    "LT.NS", "AXISBANK.NS", "ASIANPAINT.NS", "MARUTI.NS", "SUNPHARMA.NS",
    "TITAN.NS", "BAJFINANCE.NS", "WIPRO.NS", "ULTRACEMCO.NS", "NESTLEIND.NS",
    "POWERGRID.NS", "NTPC.NS", "ONGC.NS", "M&M.NS", "HCLTECH.NS",
    "TATAMOTORS.NS", "TATASTEEL.NS", "ADANIPORTS.NS", "ADANIENT.NS", "COALINDIA.NS",
    "JSWSTEEL.NS", "BAJAJFINSV.NS", "GRASIM.NS", "HINDALCO.NS", "TECHM.NS",
    "DRREDDY.NS", "CIPLA.NS", "DIVISLAB.NS", "EICHERMOT.NS", "BRITANNIA.NS",
    "APOLLOHOSP.NS", "HEROMOTOCO.NS", "BAJAJ-AUTO.NS", "INDUSINDBK.NS", "SBILIFE.NS",
    "HDFCLIFE.NS", "LTIM.NS", "BPCL.NS", "TATACONSUM.NS", "SHRIRAMFIN.NS",
]

# Friendly name-to-symbol shortcuts so beginners can type "Nvidia" or "Bitcoin"
SYMBOL_ALIASES = {
    "nvidia": "NVDA",
    "nvda": "NVDA",
    "intel": "INTC",
    "intc": "INTC",
    "microsoft": "MSFT",
    "msft": "MSFT",
    "tesla": "TSLA",
    "tsla": "TSLA",
    "apple": "AAPL",
    "aapl": "AAPL",
    "google": "GOOGL",
    "alphabet": "GOOGL",
    "amazon": "AMZN",
    "meta": "META",
    "amd": "AMD",
    "bitcoin": "BTC-USD",
    "btc": "BTC-USD",
    "btc-usd": "BTC-USD",
    "ethereum": "ETH-USD",
    "eth": "ETH-USD",
    "solana": "SOL-USD",
    "sol": "SOL-USD",
    "dogecoin": "DOGE-USD",
    "doge": "DOGE-USD",
    "reliance": "RELIANCE.NS",
    "tcs": "TCS.NS",
    "infosys": "INFY.NS",
    "infy": "INFY.NS",
    "hdfc": "HDFCBANK.NS",
    "hdfcbank": "HDFCBANK.NS",
    "icici": "ICICIBANK.NS",
    "sbi": "SBIN.NS",
    "itc": "ITC.NS",
    "tatamotors": "TATAMOTORS.NS",
    "tata motors": "TATAMOTORS.NS",
    "wipro": "WIPRO.NS",
    "zomato": "ZOMATO.NS",
    "suzlon": "SUZLON.NS",
    # Commodities, ETFs, forex (free Yahoo Finance symbols)
    "gold": "GC=F",
    "gc=f": "GC=F",
    "silver": "SI=F",
    "si=f": "SI=F",
    "spy": "SPY",
    "qqq": "QQQ",
    "niftybees": "NIFTYBEES.NS",
    "nifty bees": "NIFTYBEES.NS",
    "goldbees": "GOLDBEES.NS",
    "gold bees": "GOLDBEES.NS",
    "usdinr": "USDINR=X",
    "usd/inr": "USDINR=X",
    "dollar rupee": "USDINR=X",
    "eurusd": "EURUSD=X",
    "eur/usd": "EURUSD=X",
    "gbpusd": "GBPUSD=X",
    "gbp/usd": "GBPUSD=X",
}

# CoinGecko ID map for crypto symbols
COINGECKO_IDS = {
    "BTC-USD": "bitcoin",
    "ETH-USD": "ethereum",
    "SOL-USD": "solana",
    "BNB-USD": "binancecoin",
    "XRP-USD": "ripple",
    "ADA-USD": "cardano",
    "DOGE-USD": "dogecoin",
    "MATIC-USD": "matic-network",
    "AVAX-USD": "avalanche-2",
    "DOT-USD": "polkadot",
    "LINK-USD": "chainlink",
    "LTC-USD": "litecoin",
}

# Sector correlation groups (e.g., 3 chip stocks = 1 bet, not 3)
SECTOR_CORRELATION_MAP = {
    "NVDA": "Semiconductors",
    "INTC": "Semiconductors",
    "AMD": "Semiconductors",
    "AVGO": "Semiconductors",
    "TSM": "Semiconductors",
    "MSFT": "Big Tech / Software",
    "AAPL": "Big Tech / Software",
    "GOOGL": "Big Tech / Software",
    "META": "Big Tech / Software",
    "TSLA": "Auto & EV",
    "TATAMOTORS.NS": "Auto & EV",
    "TCS.NS": "Indian IT",
    "INFY.NS": "Indian IT",
    "WIPRO.NS": "Indian IT",
    "HDFCBANK.NS": "Indian Banking",
    "ICICIBANK.NS": "Indian Banking",
    "SBIN.NS": "Indian Banking",
    "BTC-USD": "Crypto",
    "ETH-USD": "Crypto",
    "SOL-USD": "Crypto",
}

# One-tap plain-English glossary for beginners
GLOSSARY = {
    "Market Light": "A traffic light (Green, Amber, Red) for the whole market. Red means the broader market is stressed, so beginners should reduce size or stay out.",
    "RSI (14)": "Relative Strength Index (0 to 100). Below 30 means price fell fast (oversold); above 70 means price rose fast (overbought); 45–65 in an uptrend is healthy.",
    "MACD": "A momentum gauge comparing fast and slow price averages. When the MACD line rises above its signal line, upward momentum is building.",
    "Moving Average (20/50/200)": "The average closing price over the last 20, 50, or 200 days. Price above these lines generally indicates an uptrend.",
    "ATR (14)": "Average True Range — how much the price normally moves in a single day. Used to place a stop-loss outside normal daily noise.",
    "Support & Resistance": "Support is a price floor where buyers previously stepped in. Resistance is a price ceiling where sellers previously pushed price down.",
    "Buy Zone": "The safe price range to enter a trade. Buying above the 'Do Not Chase' limit reduces your reward and increases your risk.",
    "Stop-Loss": "The automatic exit price where you accept a small, planned loss (max Rs. 20 on Rs. 1,000) to protect your account from big damage.",
    "Reward:Risk (R:R)": "How many rupees you aim to make for every Rs. 1 you risk. A 2:1 ratio means risking Rs. 20 to aim for Rs. 40 profit.",
    "Expected Value (EV)": "The average profit or loss per Rs. 1 risked over many similar trades after fees. Only positive EV trades make sense long-term.",
    "Monte Carlo Simulation": "Running 10,000 computer-generated random price paths using the asset's real volatility to estimate how often Target or Stop gets hit first.",
    "Backtest": "Testing the exact same buy, stop, and target rules on the last 3–5 years of historical prices to see how the setup behaved in the past.",
    "Trailing Stop": "A stop-loss that moves upward as your trade goes into profit, locking in gains while still giving the trade room to grow.",
    "Time Stop": "Exiting a trade if it goes nowhere after a set number of days (default 20), freeing your money instead of staying stuck.",
    "Position Size": "How many shares or crypto units to buy so that if your stop-loss hits, you lose no more than your allowed risk (e.g., Rs. 20).",
    "Drawdown": "The percentage drop from your account's highest peak to its lowest point after a losing streak.",
    "Paper Trading": "Practising with fake (virtual) money on real market prices so you can build discipline before ever risking real rupees.",
}
