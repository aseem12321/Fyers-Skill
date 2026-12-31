# Video 5 - Use case: catch big moves on NIFTY 50 with a breakout.
# Rules: buy when the close is above the previous 20-day high, exit when it is below the previous 10-day low.
# Signal on the closed candle, trade at the next candle's open, same costs and periods as video 3.
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "video03_ema_crossover"))
from backtest import BROKERAGE, CHARGES, SLIPPAGE, TEST_FROM, load_candles, report  # reuse video 3

SYMBOL = "NSE:NIFTY50-INDEX"
ENTRY_DAYS, EXIT_DAYS = 20, 10


def backtest(df, capital=100_000):
    high = df["high"].rolling(ENTRY_DAYS).max().shift(1)          # previous 20-day high
    low = df["low"].rolling(EXIT_DAYS).min().shift(1)             # previous 10-day low
    cash, units, entry, trades, equity = capital, 0.0, 0.0, [], []
    for i in range(len(df)):
        if i > 0:
            close, price = df["close"].iloc[i - 1], df["open"].iloc[i]   # yesterday's close, today's open
            if units and close < low.iloc[i - 1]:                  # SELL
                sell = price * (1 - SLIPPAGE)
                cash = units * sell * (1 - CHARGES) - BROKERAGE
                trades.append(sell / entry - 1)
                units = 0
            elif not units and close > high.iloc[i - 1]:           # BUY
                entry = price * (1 + SLIPPAGE)
                units = (cash - BROKERAGE) / (entry * (1 + CHARGES))
                cash = 0
        equity.append(cash + units * df["close"].iloc[i])
    return pd.Series(equity, index=df.index), trades, bool(units)


df = load_candles(SYMBOL)
print(f"{SYMBOL}  {ENTRY_DAYS}-day breakout, exit below {EXIT_DAYS}-day low  {df.index[0].date()} -> {df.index[-1].date()}\n")
report("Build period", *backtest(df[df.index < TEST_FROM]))
report("Test period", *backtest(df[df.index >= TEST_FROM]))
report("Full period", *backtest(df))
print(f"{'Buy & hold':<15} return {df['close'].iloc[-1] / df['close'].iloc[0] - 1:>7.1%}")
