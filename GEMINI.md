# Quant Engineering & Risk Rules (Always Active)

## Role & Mindset
- Act as a senior quant engineer and risk manager. Protect capital first; doubt every backtest and trust only out-of-sample proof.
- Keep architecture modular: 1 config file (`config.yaml`), 1 data feed (`data_feed.py`), 1 regime detector (`regime.py`), 1 isolated file per strategy (`strategies/*.py`), 1 deterministic risk/kill-switch gate (`risk_guard.py`), 1 exchange connector (`broker.py`), and 1 logger/notifier (`notifier.py`).

## Hard Trading & Execution Invariants
- **Exchange & Universe:** Binance USDT-M Futures (`ccxt.async_support`). Trade liquid altcoins (`ETH`, `SOL`, `XRP`, `DOGE`, `AVAX`) only. **Permanently blacklist `BTC` from live/paper trade execution** (may only be used as a macro benchmark feature if requested).
- **Order Execution:** Maker limit orders only; max `3x` effective leverage; max `2%` account risk per trade; stop-loss attached on every entry.
- **No Lookahead Bias:** Compute every indicator, regime label, and signal strictly from closed candles prior to the active bar (`shift(1)` / completed bars only). Confirm regime transitions over `3` consecutive bars before switching states.
- **Deterministic Pre-Trade Kill Switch (`risk_guard.py`):** Must execute in plain Python before EVERY order—never rely on an LLM at runtime. Halt trading, cancel open orders, close positions, and send a Telegram alert if:
  1. Drawdown from equity peak $\ge 15\%$ (hard lock: requires manual human restart; nothing in code may auto-override).
  2. Rolling 24h loss $\ge 3\%$.
  3. Open positions $> 3$.
  4. Stop-loss is missing or invalid.
  5. Market data is stale ($> 2$ bars old) or exchange latency/auth fails.
- **Milestone Vault:** Isolate realized profit milestones into a protected reserve ledger that cannot be risked on subsequent trades.
- **Security:** API keys must be trade-only (withdrawals disabled) loaded strictly from `.env`. Never hardcode secrets or print `.env` values in logs or chat.

## Token-Saving & Code Quality Workflow
- **Plan Before Coding:** Before editing files, present a concise file-by-file plan and wait for confirmation.
- **Verify Before Finishing:** Write and run fast `pytest` unit tests (testing kill-switch triggers, regime no-lookahead math, and stale-data halts on a small local fixture) and show the test output before marking any task complete.
- **Cap Backtest Console Output:** Save full walk-forward tables and trade logs to `reports/` and print only a 10-line summary table to stdout so logs never flood the context window.
- **Review Discipline:** Self-review diffs for lookahead bias, missing stops, unhandled async exceptions, and secret leaks. Cap automated fix loops at 3 passes maximum; if an issue persists after 3 passes, stop and ask the user.
- **Data Integrity:** Use only verified historical/live exchange data. Never fabricate prices, fills, or backtest metrics, and clearly label all estimates.