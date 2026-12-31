# Video 3 - 20/50 EMA backtest on NIFTY 50 (daily): long while EMA20 > EMA50.
# Uses historical data only. This file never places an order.
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".claude" / "skills" / "fyers-trading" / "scripts"))
from fyers_client import FyersClient  # noqa: E402

# ---------- Settings ----------
SYMBOL = "NSE:NIFTY50-INDEX"
START, END = "2022-01-01", "2025-12-31"
FAST, SLOW = 20, 50
CAPITAL = 100_000
CHARGES = 0.0012        # per side
SLIPPAGE = 0.0005       # per side
FEE = 20                # Rs per order
WARMUP = 50             # no trades in the first 50 candles of each period
PERIODS = {
    "2022-2024": ("2022-01-01", "2024-12-31"),
    "2025": ("2025-01-01", "2025-12-31"),
    "Full 2022-2025": (START, END),
}


def fetch():
    """Daily candles, one request per year (FYERS allows max 366 days per request)."""
    client, rows = FyersClient(), []
    for year in range(int(START[:4]), int(END[:4]) + 1):
        resp = client.history(SYMBOL, "D", max(START, f"{year}-01-01"), min(END, f"{year}-12-31"))
        if resp.get("s") != "ok" or not resp.get("candles"):
            raise SystemExit(f"No data for {year}: {resp}")
        rows += [c[:6] for c in resp["candles"]]
    df = pd.DataFrame(rows, columns=["epoch", "open", "high", "low", "close", "volume"])
    df["date"] = (pd.to_datetime(df["epoch"], unit="s", utc=True)
                  .dt.tz_convert("Asia/Kolkata").dt.tz_localize(None).dt.normalize())
    df = df.drop_duplicates("date").set_index("date").sort_index().loc[START:END]
    if df[["open", "high", "low", "close"]].isna().any().any():
        raise SystemExit("Missing prices in the data")
    return df


def buy(cash, open_price):
    """Invest all cash (fractional units), leaving exactly enough for the costs."""
    return (cash - FEE) / (open_price * (1 + SLIPPAGE) * (1 + CHARGES))


def sell(units, open_price):
    return units * open_price * (1 - SLIPPAGE) * (1 - CHARGES) - FEE


def summary(equity):
    curve = pd.Series([CAPITAL, *equity], dtype=float)   # include starting capital
    return {"return": (curve.iloc[-1] / CAPITAL - 1) * 100,
            "max_dd": (curve / curve.cummax() - 1).min() * 100}


def run_strategy(df):
    # EMAs start fresh inside each period, so no earlier data leaks in.
    fast = df["close"].ewm(span=FAST).mean()
    slow = df["close"].ewm(span=SLOW).mean()
    above = fast > slow                       # long whenever this is True at the close

    cash, units, entry_cash, entry_date = float(CAPITAL), 0.0, 0.0, None
    trades, equity = [], []
    for i, (date, row) in enumerate(df.iterrows()):
        if i >= WARMUP:                       # yesterday's signal, today's open
            if units == 0 and above.iloc[i - 1]:
                entry_cash, entry_date = cash, date
                units, cash = buy(cash, row["open"]), 0.0
            elif units > 0 and not above.iloc[i - 1]:
                cash, units = sell(units, row["open"]), 0.0
                trades.append({"entry": entry_date.date(), "exit": date.date(),
                               "pnl": cash - entry_cash})
        equity.append(cash + units * row["close"])

    open_trade = None
    if units > 0:                             # valued at last close, not counted as closed
        open_trade = {"entry": entry_date.date(), "pnl": equity[-1] - entry_cash}
    return {**summary(equity), "trades": trades, "open": open_trade}


def run_buy_hold(df):
    """First close to last close, no costs."""
    return summary(CAPITAL * df["close"] / df["close"].iloc[0])


def main():
    data = fetch()
    print(f"{SYMBOL} daily: {len(data)} candles, "
          f"{data.index[0].date()} to {data.index[-1].date()}\n")
    table, details = [], []
    for name, (start, end) in PERIODS.items():
        df = data.loc[start:end]
        s = run_strategy(df)
        rows = [("EMA 20/50", s), ("Buy & hold", run_buy_hold(df))]
        for label, r in rows:
            is_ema = "trades" in r
            table.append({"Period": name, "Strategy": label,
                          "Return %": f"{r['return']:.2f}", "Max DD %": f"{r['max_dd']:.2f}",
                          "Closed": len(r["trades"]) if is_ema else "-",
                          "Wins": sum(t["pnl"] > 0 for t in r["trades"]) if is_ema else "-"})
        details.append(f"\n{name} ({len(df)} candles)")
        details += [f"  {t['entry']} -> {t['exit']}  Rs {t['pnl']:>10,.2f}" for t in s["trades"]]
        if s["open"]:
            details.append(f"  {s['open']['entry']} -> still open   Rs {s['open']['pnl']:>10,.2f}"
                           " (at last close, before exit costs)")
    print(pd.DataFrame(table).to_string(index=False))
    print("\nTrades (P&L after costs)", *details, sep="\n")


if __name__ == "__main__":
    main()
