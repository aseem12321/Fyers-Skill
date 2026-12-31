# Video 4 - Use case: buy the dip on SBIN with RSI.
# Rules: buy when RSI(14) closes below 30, sell when it closes above 70.
# Signal on the closed candle, trade at the next candle's open, same costs and periods as video 3.
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "video03_ema_crossover"))
from backtest import BROKERAGE, CHARGES, SLIPPAGE, TEST_FROM, load_candles, report  # reuse video 3

SYMBOL = "NSE:SBIN-EQ"
RSI_LEN, BUY_BELOW, SELL_ABOVE = 14, 30, 70


def rsi(close, length=RSI_LEN):
    change = close.diff()
    gain = change.clip(lower=0).ewm(alpha=1 / length).mean()
    loss = (-change.clip(upper=0)).ewm(alpha=1 / length).mean()
    return 100 - 100 / (1 + gain / loss)


def backtest(df, capital=100_000):
    r = rsi(df["close"])
    cash, units, entry, trades, equity = capital, 0.0, 0.0, [], []
    for i in range(len(df)):
        if i > 0:
            price = df["open"].iloc[i]                             # today's open
            if units and r.iloc[i - 1] > SELL_ABOVE:               # SELL (yesterday's RSI)
                sell = price * (1 - SLIPPAGE)
                cash = units * sell * (1 - CHARGES) - BROKERAGE
                trades.append(sell / entry - 1)
                units = 0
            elif not units and r.iloc[i - 1] < BUY_BELOW:          # BUY
                entry = price * (1 + SLIPPAGE)
                units = (cash - BROKERAGE) / (entry * (1 + CHARGES))
                cash = 0
        equity.append(cash + units * df["close"].iloc[i])
    return pd.Series(equity, index=df.index), trades, bool(units)


df = load_candles(SYMBOL)
print(f"{SYMBOL}  RSI({RSI_LEN}) buy < {BUY_BELOW}, sell > {SELL_ABOVE}  {df.index[0].date()} -> {df.index[-1].date()}\n")
report("Build period", *backtest(df[df.index < TEST_FROM]))
report("Test period", *backtest(df[df.index >= TEST_FROM]))
report("Full period", *backtest(df))
print(f"{'Buy & hold':<15} return {df['close'].iloc[-1] / df['close'].iloc[0] - 1:>7.1%}")
