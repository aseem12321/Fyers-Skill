"""20/10-day breakout backtest on NIFTY 50 daily candles. Long only.

Read-only: fetches FYERS history and never places orders.
Run from the project root:  .venv/Scripts/python video05_breakout/skill_backtest.py
Needs today's FYERS login token (fyers_login.py).
"""
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".claude/skills/fyers-trading/scripts"))
from fyers_client import FyersClient  # noqa: E402

SYMBOL = "NSE:NIFTY50-INDEX"
START, END = date(2022, 1, 1), date(2025, 12, 31)
ENTRY_LOOKBACK, EXIT_LOOKBACK = 20, 10
CAPITAL = 100_000.0
CHARGES = 0.0012     # per side, on traded value
SLIPPAGE = 0.0005    # per side, on price
ORDER_FEE = 20.0     # per order

PERIODS = [
    ("2022-2024", "2022-01-01", "2024-12-31"),
    ("2025", "2025-01-01", "2025-12-31"),
    ("Full period", "2022-01-01", "2025-12-31"),
]


def fetch_candles():
    """Daily candles, one request per calendar year (FYERS cap: 366 days)."""
    client, rows, start = FyersClient(), [], START
    while start <= END:
        end = min(date(start.year, 12, 31), END)
        resp = client.history(SYMBOL, "D", start.isoformat(), end.isoformat())
        if resp.get("s") != "ok" or not resp.get("candles"):
            raise RuntimeError(f"History failed for {start} to {end}: {resp}")
        rows += [c[:6] for c in resp["candles"]]
        start = end + timedelta(days=1)
    df = pd.DataFrame(rows, columns=["epoch", "open", "high", "low", "close", "volume"])
    stamp = pd.to_datetime(df["epoch"], unit="s", utc=True).dt.tz_convert("Asia/Kolkata")
    df.index = pd.DatetimeIndex(stamp.dt.tz_localize(None).dt.normalize(), name="date")
    df = df[~df.index.duplicated()].sort_index().loc[str(START):str(END)]
    prices = df[["open", "high", "low", "close"]]
    if prices.isna().any().any() or (prices <= 0).any().any():
        raise RuntimeError("Missing or non-positive prices in the candles")
    if (df["high"] < prices.max(axis=1)).any() or (df["low"] > prices.min(axis=1)).any():
        raise RuntimeError("Inconsistent OHLC values in the candles")
    return df


def backtest(df):
    """Signal at a candle's close, fill at the next candle's open."""
    # shift(1) leaves the current candle out of its own breakout level.
    upper = df["high"].rolling(ENTRY_LOOKBACK).max().shift(1)
    lower = df["low"].rolling(EXIT_LOOKBACK).min().shift(1)

    cash, units, pending = CAPITAL, 0.0, None
    entry, trades, equity = None, [], []
    for day, bar in df.iterrows():
        if pending == "BUY":
            price = bar["open"] * (1 + SLIPPAGE)
            units = (cash - ORDER_FEE) / (price * (1 + CHARGES))
            entry = {"entry_date": day, "entry_price": price, "cost": cash}
            cash = 0.0
        elif pending == "SELL":
            price = bar["open"] * (1 - SLIPPAGE)
            cash = units * price * (1 - CHARGES) - ORDER_FEE
            trades.append({**entry, "exit_date": day, "exit_price": price,
                           "pnl": cash - entry["cost"]})
            units, entry = 0.0, None

        pending = None
        if units == 0 and bar["close"] > upper[day]:
            pending = "BUY"
        elif units > 0 and bar["close"] < lower[day]:
            pending = "SELL"
        equity.append(cash + units * bar["close"])

    # A signal on the last candle has no next open, so it is not filled.
    # A position still open is valued at the last close, without exit costs.
    curve = pd.Series(equity, index=df.index)
    peak = curve.cummax().clip(lower=CAPITAL)
    return {
        "final": curve.iloc[-1],
        "return": curve.iloc[-1] / CAPITAL - 1,
        "max_dd": (curve / peak - 1).min(),
        "trades": pd.DataFrame(trades),
        "open": entry,
        "unfilled": pending,
        "buy_hold": df["close"].iloc[-1] / df["close"].iloc[0] - 1,
    }


def main():
    candles = fetch_candles()
    rows = []
    for name, start, end in PERIODS:
        df = candles.loc[start:end]
        r = backtest(df)
        t = r["trades"]
        print(f"\n{name}: {len(df)} candles, {df.index[0]:%d %b %Y} to {df.index[-1]:%d %b %Y}")
        if len(t):
            print(t.drop(columns="cost").to_string(index=False, float_format="{:.2f}".format))
        if r["open"]:
            print(f"Still open: bought {r['open']['entry_date']:%d %b %Y} "
                  f"at {r['open']['entry_price']:.2f}, valued at last close")
        if r["unfilled"]:
            print(f"Unfilled {r['unfilled']} signal on the last candle")
        rows.append({
            "Period": name, "Final Rs": f"{r['final']:,.0f}",
            "Return": f"{r['return']:.2%}", "Max DD": f"{r['max_dd']:.2%}",
            "Closed": len(t), "Wins": int((t["pnl"] > 0).sum()) if len(t) else 0,
            "Open": "yes" if r["open"] else "no", "Buy & hold": f"{r['buy_hold']:.2%}",
        })
    print("\n" + pd.DataFrame(rows).to_string(index=False))


if __name__ == "__main__":
    main()
