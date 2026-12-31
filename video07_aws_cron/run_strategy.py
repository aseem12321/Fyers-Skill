# Video 7 - Strategy for cron: runs once, checks the signal, trades if needed, exits.
# Same 20/50 EMA idea as video 6, but with no typing needed (cron runs it by itself).
# LIVE = False -> dry run (only logs what it would do). Set LIVE = True only after dry runs look right.
from datetime import date, datetime, time as dtime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
from dotenv import dotenv_values
from fyers_apiv3 import fyersModel

import socket
import urllib3.util.connection
urllib3.util.connection.allowed_gai_family = lambda: socket.AF_INET

LIVE = False
SYMBOL = "NSE:SBIN-EQ"
QTY = 1
FAST, SLOW = 20, 50
MARKET_OPEN, MARKET_CLOSE = dtime(9, 15), dtime(15, 30)
SQUARE_OFF = dtime(15, 0)           # exit any open position from this time (before the broker auto square-off)

IST = ZoneInfo("Asia/Kolkata")
now = datetime.now(IST)
print(f"\n--- {now:%Y-%m-%d %H:%M} ---")
if now.weekday() >= 5 or not MARKET_OPEN <= now.time() <= MARKET_CLOSE:
    print("Market closed. Nothing to do.")
    raise SystemExit

ROOT = Path(__file__).resolve().parents[1]
env = dotenv_values(ROOT / ".env")
fyers = fyersModel.FyersModel(client_id=env["FYERS_APP_ID"], token=(ROOT / "access_token.txt").read_text().strip(), log_path="")

if fyers.get_profile().get("s") != "ok":
    print("Login expired. Log in on your laptop and send the new token (send_token.sh).")
    raise SystemExit

# 1. Candles: last 20 days of 15-minute candles, drop the one still forming
data = fyers.history(data={"symbol": SYMBOL, "resolution": "15", "date_format": "1",
                           "range_from": str(date.today() - timedelta(days=20)),
                           "range_to": str(date.today()), "cont_flag": "1"})
df = pd.DataFrame(data["candles"], columns=["time", "open", "high", "low", "close", "volume"])
df["time"] = pd.to_datetime(df["time"], unit="s", utc=True).dt.tz_convert(IST)
if df["time"].iloc[-1].date() != now.date():
    print("No candles today (market holiday?). Nothing to do.")
    raise SystemExit
if df["time"].iloc[-1] + pd.Timedelta(minutes=15) > pd.Timestamp.now(tz=IST):
    df = df.iloc[:-1]

# 2. Signal and current position
bullish = df["close"].ewm(span=FAST).mean().iloc[-1] > df["close"].ewm(span=SLOW).mean().iloc[-1]
held = sum(p["netQty"] for p in fyers.positions().get("netPositions", [])
           if p["symbol"] == SYMBOL and p["productType"] == "INTRADAY")
print(f"Close {df['close'].iloc[-1]}  signal {'BULLISH' if bullish else 'BEARISH'}  holding {held}")

# 3. Decide
if now.time() >= SQUARE_OFF:
    side, qty = (-1, held) if held > 0 else (0, 0)          # end of day: only exit
elif bullish and held <= 0:
    side, qty = 1, QTY
elif not bullish and held > 0:
    side, qty = -1, held
else:
    side, qty = 0, 0
if not side:
    print("No action.")
    raise SystemExit

order = {"symbol": SYMBOL, "qty": qty, "type": 2, "side": side, "productType": "INTRADAY",
         "limitPrice": 0, "stopPrice": 0, "validity": "DAY", "disclosedQty": 0, "offlineOrder": False}
print("Order:", "BUY" if side == 1 else "SELL", qty, SYMBOL)

# 4. Dry run or live
if not LIVE:
    print("DRY RUN - nothing sent.")
    raise SystemExit
print("Placed:", fyers.place_order(data=order))
