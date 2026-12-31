# Video 9 - Use case: intraday Opening Range Breakout (ORB) on NIFTY 50, 5-minute candles.
#   Range:      high and low of the first 15 minutes (9:15 to 9:30)
#   Entry:      BUY when a 5-minute candle closes above the range high, SELL when it closes below the range low
#               (filled at the next candle's open, one trade per day, no entries after 14:30)
#   Stop loss:  the other side of the range
#   Exit:       at 15:15 if the stop loss is not hit
from datetime import time as dtime
from pathlib import Path

import pandas as pd
from dotenv import dotenv_values
from fyers_apiv3 import fyersModel

SYMBOL = "NSE:NIFTY50-INDEX"
FROM, TO = "2026-09-25", "2026-12-23"   # fixed dates so every run gives the same numbers (max 100 days per request)
RANGE_END = dtime(9, 30)
LAST_ENTRY, EXIT_TIME = dtime(14, 30), dtime(15, 15)
COST_POINTS = 2                 # approx cost + slippage per trade, in index points

ROOT = Path(__file__).resolve().parents[1]
env = dotenv_values(ROOT / ".env")
fyers = fyersModel.FyersModel(client_id=env["FYERS_APP_ID"], token=(ROOT / "access_token.txt").read_text().strip(), log_path="")

data = fyers.history(data={"symbol": SYMBOL, "resolution": "5", "date_format": "1",
                           "range_from": FROM,
                           "range_to": TO, "cont_flag": "1"})
df = pd.DataFrame(data["candles"], columns=["time", "open", "high", "low", "close", "volume"])
df["time"] = pd.to_datetime(df["time"], unit="s", utc=True).dt.tz_convert("Asia/Kolkata")

trades = []
for day, d in df.groupby(df["time"].dt.date):
    opening = d[d["time"].dt.time < RANGE_END]
    rest = d[d["time"].dt.time >= RANGE_END].reset_index(drop=True)
    if len(opening) < 3 or rest.empty:
        continue
    top, bottom = opening["high"].max(), opening["low"].min()
    trade = None
    for i in range(len(rest) - 1):
        c, nxt = rest.iloc[i], rest.iloc[i + 1]
        if trade is None:
            if c["time"].time() > LAST_ENTRY:
                break
            if c["close"] > top:
                trade = {"side": "BUY", "entry": nxt["open"], "sl": bottom}
            elif c["close"] < bottom:
                trade = {"side": "SELL", "entry": nxt["open"], "sl": top}
            continue
        # manage the open trade on candle c (entered at this candle's open)
        long = trade["side"] == "BUY"
        if (long and c["low"] <= trade["sl"]) or (not long and c["high"] >= trade["sl"]):
            exit_price = min(c["open"], trade["sl"]) if long else max(c["open"], trade["sl"])  # stop loss (gap = worse fill)
        elif c["time"].time() >= EXIT_TIME:
            exit_price = c["open"]
        else:
            continue
        points = (exit_price - trade["entry"]) if long else (trade["entry"] - exit_price)
        trades.append({"date": day, "side": trade["side"], "entry": trade["entry"], "exit": exit_price,
                       "points": points - COST_POINTS})
        trade = None
        break
    if trade:                                                  # still open at the last candle
        last = rest.iloc[-1]["close"]
        points = (last - trade["entry"]) if trade["side"] == "BUY" else (trade["entry"] - last)
        trades.append({"date": day, "side": trade["side"], "entry": trade["entry"], "exit": last,
                       "points": points - COST_POINTS})

result = pd.DataFrame(trades)
if result.empty:
    print("No trades in this period.")
    raise SystemExit
wins = (result["points"] > 0).sum()
print(f"{SYMBOL}  Opening Range Breakout (first 15 min)  {df['time'].iloc[0].date()} -> {df['time'].iloc[-1].date()}\n")
print(result.tail(10).to_string(index=False, float_format="%.1f"))
print(f"\nTrades {len(result)}   wins {wins} ({wins / len(result):.0%})   "
      f"total points {result['points'].sum():.1f}   average per trade {result['points'].mean():.1f}")