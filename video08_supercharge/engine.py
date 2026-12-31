"""Video 8 - shared backtest engine. Historical data only. This file never places an order.

Every candidate is run by the same run() with the same costs, capital and 50-candle skip.
"""
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
SKILLS = HERE.parent / ".claude" / "skills"
for skill in ("fyers-trading", "fyers-supercharge"):
    sys.path.insert(0, str(SKILLS / skill / "scripts"))

SYMBOL = "NSE:NIFTY50-INDEX"
CAPITAL = 100_000
CHARGES, SLIPPAGE, FEE = 0.0012, 0.0005, 20   # per side, per side, Rs per order
WARMUP = 50                                    # no trades in the first 50 candles
TRAIN = ("2022-01-01", "2024-12-31")
TEST = ("2025-01-01", "2025-12-31")


def fetch(start, end):
    """Daily candles, one request per calendar year (FYERS limit: 366 days)."""
    from fyers_client import FyersClient
    client, rows = FyersClient(), []
    for year in range(int(start[:4]), int(end[:4]) + 1):
        r = client.history(SYMBOL, "D", max(start, f"{year}-01-01"), min(end, f"{year}-12-31"))
        if r.get("s") != "ok" or not r.get("candles"):
            raise SystemExit(f"No data for {year}: {r}")
        rows += [c[:5] for c in r["candles"]]
    df = pd.DataFrame(rows, columns=["epoch", "open", "high", "low", "close"])
    df["date"] = (pd.to_datetime(df["epoch"], unit="s", utc=True)
                  .dt.tz_convert("Asia/Kolkata").dt.tz_localize(None).dt.normalize())
    df = df.drop_duplicates("date").set_index("date").sort_index().loc[start:end]
    if df.isna().any().any():
        raise SystemExit("Missing prices in the data")
    return df


def run(df, fast=20, slow=50, stop=0.0, reenter=True):
    """Signals at the close of day i-1 are filled at the open of day i.

    stop: 0.05 = sell at next open once a close is more than 5% below the entry-day open.
    reenter: True  = the entry rule as written, so after a stop it buys again at the next
                     open if fast EMA is still above slow EMA.
             False = after a stop, wait until fast EMA has dropped to or below slow EMA.
    """
    above = df["close"].ewm(span=fast).mean() > df["close"].ewm(span=slow).mean()
    cash, units, entry, blocked = float(CAPITAL), 0.0, None, False
    trades, equity, invested = [], [], 0
    for i, (date, row) in enumerate(df.iterrows()):
        if i >= WARMUP:
            up, prev_close = bool(above.iloc[i - 1]), df["close"].iloc[i - 1]
            if not up:
                blocked = False
            if units > 0:
                stopped = stop > 0 and prev_close < entry["price"] * (1 - stop)
                if stopped or not up:
                    cash = units * row["open"] * (1 - SLIPPAGE) * (1 - CHARGES) - FEE
                    trades.append({"entry": entry["date"], "exit": date.date(),
                                   "pnl": cash - entry["cash"],
                                   "reason": "ema" if not up else "stop"})
                    units, blocked = 0.0, stopped and up and not reenter
            elif up and not blocked:
                entry = {"date": date.date(), "price": row["open"], "cash": cash}
                units = (cash - FEE) / (row["open"] * (1 + SLIPPAGE) * (1 + CHARGES))
                cash = 0.0
        invested += units > 0
        equity.append(cash + units * row["close"])
    curve = pd.Series([float(CAPITAL), *equity])      # drawdown includes starting capital
    out = {"return": curve.iloc[-1] / CAPITAL - 1, "max_dd": (curve / curve.cummax() - 1).min(),
           "trades": trades, "open": None, "exposure": invested / (len(df) - WARMUP),
           "strat_ret": pd.Series(curve.pct_change().iloc[1:].values, index=df.index)}
    if units > 0:                                     # marked at last close, not a closed trade
        out["open"] = {"entry": entry["date"], "pnl": equity[-1] - entry["cash"]}
    return out
