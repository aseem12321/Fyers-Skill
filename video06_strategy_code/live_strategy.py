# Video 6 - Use case: trade the EMA crossover on SBIN. Strategy code (Fyers "Trading signal" workflow):
# fetch candles -> signal on the last CLOSED candle -> order -> check order book.
# Strategy: 20/50 EMA crossover on 15-minute candles (same idea as video 3).
# LIVE FILE: places a REAL order as soon as you run it.
import socket

import urllib3.util.connection
urllib3.util.connection.allowed_gai_family = lambda: socket.AF_INET   # use IPv4 (registered static IP)
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
from dotenv import dotenv_values
from fyers_apiv3 import fyersModel

LIVE = True
SYMBOL = "NSE:SBIN-EQ"
QTY = 1
FORCE_BUY = True    # True = buy even if the signal is bearish (to demo an order)
FAST, SLOW = 20, 50

ROOT = Path(__file__).resolve().parents[1]
env = dotenv_values(ROOT / ".env")
fyers = fyersModel.FyersModel(client_id=env["FYERS_APP_ID"], token=(ROOT / "access_token.txt").read_text().strip(), log_path="")

# 1. Fetch the last 20 days of 15-minute candles
data = fyers.history(data={"symbol": SYMBOL, "resolution": "15", "date_format": "1",
                           "range_from": str(date.today() - timedelta(days=20)),
                           "range_to": str(date.today()), "cont_flag": "1"})
df = pd.DataFrame(data["candles"], columns=["time", "open", "high", "low", "close", "volume"])
df["time"] = pd.to_datetime(df["time"], unit="s", utc=True).dt.tz_convert("Asia/Kolkata")
if df["time"].iloc[-1] + pd.Timedelta(minutes=15) > pd.Timestamp.now(tz="Asia/Kolkata"):
    df = df.iloc[:-1]                      # last candle is still forming - drop it

# 2. Signal on the last closed candle
fast = df["close"].ewm(span=FAST).mean().iloc[-1]
slow = df["close"].ewm(span=SLOW).mean().iloc[-1]
bullish = fast > slow

# 3. What do we hold right now?
held = sum(p["netQty"] for p in fyers.positions().get("netPositions", [])
           if p["symbol"] == SYMBOL and p["productType"] == "INTRADAY")

print(f"Last closed candle {df['time'].iloc[-1]}  close {df['close'].iloc[-1]}")
print(f"EMA{FAST} {fast:.2f}  EMA{SLOW} {slow:.2f}  -> {'BULLISH' if bullish else 'BEARISH'}   holding {held}")

if (bullish or FORCE_BUY) and held <= 0:
    side, qty = 1, QTY                     # buy
elif not bullish and held > 0:
    side, qty = -1, held                   # sell / exit
else:
    print("No action.")
    raise SystemExit

order = {"symbol": SYMBOL, "qty": qty, "type": 2, "side": side, "productType": "INTRADAY",
         "limitPrice": 0, "stopPrice": 0, "validity": "DAY", "disclosedQty": 0, "offlineOrder": False}
print("\nOrder:", "BUY" if side == 1 else "SELL", order)

# 4. Dry run, or place it live
if not LIVE:
    print("DRY RUN - nothing sent. Set LIVE = True to trade.")
    raise SystemExit
resp = fyers.place_order(data=order)
print("Placed:", resp)

# 5. Confirm in the order book
time.sleep(2)
for o in fyers.orderbook()["orderBook"]:
    if o["id"] == resp.get("id"):
        print("Status:", {2: "Filled", 5: "Rejected", 6: "Pending"}.get(o["status"], o["status"]),
              "at", o.get("tradedPrice"), o.get("message", ""))