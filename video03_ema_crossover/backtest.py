# Video 3 - Use case: trend following on NIFTY 50. Idea to backtest: a 20/50 EMA crossover on NIFTY 50 with costs,
# then check it on a separate period. Saves a QuantStats report.
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import quantstats as qs
from dotenv import dotenv_values
from fyers_apiv3 import fyersModel

SYMBOL = "NSE:NIFTY50-INDEX"
START, END = "2022-01-01", "2025-12-31"
TEST_FROM = "2025-01-01"           # separate period (out-of-sample)
FAST, SLOW = 20, 50
BROKERAGE = 20                     # Rs per order
CHARGES = 0.0012                   # statutory charges per side (approx, 0.12%)
SLIPPAGE = 0.0005                  # per side (0.05%)

ROOT = Path(__file__).resolve().parents[1]
env = dotenv_values(ROOT / ".env")
fyers = fyersModel.FyersModel(client_id=env["FYERS_APP_ID"], token=(ROOT / "access_token.txt").read_text().strip(), log_path="")

def load_candles(symbol=SYMBOL):
    """Daily candles, one year per request (Fyers limits the date span of one request)."""
    candles, frm = [], date.fromisoformat(START)
    while frm <= date.fromisoformat(END):
        to = min(frm + timedelta(days=364), date.fromisoformat(END))
        candles += fyers.history(data={"symbol": symbol, "resolution": "D", "date_format": "1",
                                       "range_from": str(frm), "range_to": str(to), "cont_flag": "1"})["candles"]
        frm = to + timedelta(days=1)
    df = pd.DataFrame(candles, columns=["time", "open", "high", "low", "close", "volume"])
    df.index = pd.to_datetime(df["time"], unit="s").dt.normalize()
    df = df[~df.index.duplicated()]
    if df.index[-1].date() == date.today():
        df = df.iloc[:-1]          # today's candle is not complete - never use it
    return df

def backtest(df, fast=FAST, slow=SLOW, stop_loss=0.0, capital=100_000):
    """Signal on the closed candle, trade at the NEXT candle's open (no look-ahead)."""
    df = df.copy()
    df["bullish"] = df["close"].ewm(span=fast).mean() > df["close"].ewm(span=slow).mean()
    cash, units, entry, trades, equity = capital, 0.0, 0.0, [], []
    for i in range(len(df)):
        if i > slow:
            bullish = df["bullish"].iloc[i - 1]                    # yesterday's closed candle
            stop_hit = stop_loss and units and df["close"].iloc[i - 1] < entry * (1 - stop_loss)
            price = df["open"].iloc[i]                             # today's open
            if units and (not bullish or stop_hit):                # SELL
                sell = price * (1 - SLIPPAGE)
                cash = units * sell * (1 - CHARGES) - BROKERAGE
                trades.append(sell / entry - 1)
                units = 0
            elif not units and bullish:                            # BUY
                entry = price * (1 + SLIPPAGE)
                units = (cash - BROKERAGE) / (entry * (1 + CHARGES))
                cash = 0
        equity.append(cash + units * df["close"].iloc[i])
    equity = pd.Series(equity, index=df.index)
    return equity, trades, bool(units)


def report(name, equity, trades, still_open):
    total = equity.iloc[-1] / equity.iloc[0] - 1
    drawdown = (equity / equity.cummax() - 1).min()
    wins = sum(t > 0 for t in trades)
    print(f"{name:<15} return {total:>7.1%}   max drawdown {drawdown:>7.1%}   "
          f"closed trades {len(trades):>3}   wins {wins:>3}" + ("   (1 position still OPEN)" if still_open else ""))


if __name__ == "__main__":
    df = load_candles()
    train, test = df[df.index < TEST_FROM], df[df.index >= TEST_FROM]
    print(f"{SYMBOL}  EMA {FAST}/{SLOW}  {df.index[0].date()} -> {df.index[-1].date()}\n")
    report("Build period", *backtest(train))
    report("Test period", *backtest(test))
    equity, trades, still_open = backtest(df)
    report("Full period", equity, trades, still_open)
    print(f"{'Buy & hold':<15} return {df['close'].iloc[-1] / df['close'].iloc[0] - 1:>7.1%}")

    # QuantStats report
    out = Path(__file__).parent / "backtest_report.html"
    qs.reports.html(equity.pct_change().fillna(0), output=str(out), title=f"{SYMBOL} EMA {FAST}/{SLOW}")
    print(f"\nReport saved: {out}")
