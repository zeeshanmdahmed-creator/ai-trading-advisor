# AI Trading Advisor (Phase 1 + Phase 2 Complete)

> **Educational tool, not financial advice. Trading can lose money.**  
> Paper trading (virtual Rs. 1,000) only. No real broker connection is included in this build.

## 1. Run Locally on Your Computer (Windows / Mac / Linux)

1. Install **Python 3.10 or 3.11** from [python.org](https://www.python.org/downloads/) (on Windows, tick **"Add Python to PATH"**).
2. Unzip `ai_trading_advisor.zip` and open a terminal/Command Prompt inside the `ai_trading_advisor` folder.
3. Run these exact commands:

```bash
python -m venv venv
# Windows:
venv\Scripts\activate
# Mac / Linux:
source venv/bin/activate

pip install -r requirements.txt
streamlit run app.py
```

4. Your browser will open at `http://localhost:8501`.

## 2. Deploy Online for Free (Use from Your Phone via Streamlit Community Cloud)

1. Create a free account at [github.com](https://github.com) and create a new repository named `ai-trading-advisor`.
2. Upload all files from the `ai_trading_advisor` folder to that GitHub repository.
3. Go to [share.streamlit.io](https://share.streamlit.io), sign in with GitHub, click **New app**, pick your repository, set **Main file path** to `app.py`, and click **Deploy**.
4. Open the generated `https://...streamlit.app` link on your phone and tap **Add to Home Screen**.

## 3. Where to Paste Optional Keys (App Works 100% Without Them)

- **Locally:** Copy `.env.example` to `.env` and paste your optional `OPENAI_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, or `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID`.
- **Streamlit Community Cloud:** Open your app dashboard → **Settings** → **Secrets** and paste:
  ```toml
  GEMINI_API_KEY = "your-key-here"
  TELEGRAM_BOT_TOKEN = "your-bot-token"
  TELEGRAM_CHAT_ID = "your-chat-id"
  ```
- **Or inside the app:** Open **Settings** in the sidebar and paste the key for the current session only.

## 4. Run Automated Acceptance Tests

```bash
python tests/test_acceptance.py
```

## 5. Phase 3 Roadmap (Do NOT Build Until Gate Is Met)

Live execution should only be considered after **3+ months of profitable, rule-following paper trading** and a **SEBI compliance review**:
- Connect only via a licensed Indian broker API (e.g., Zerodha Kite Connect / Upstox / Dhan) for NSE/BSE.
- Require explicit manual confirmation on every order (no blind auto-firing).
- Enforce server-side daily loss lock (5%), max open trades (2), and a single-click emergency **Kill Switch**.
- Note: Providing buy/sell recommendations to *other people* in India can require SEBI Research Analyst / Investment Adviser registration; keep personal use strictly personal.
