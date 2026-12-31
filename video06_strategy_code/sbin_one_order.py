"""One SBIN intraday order from EMA 20/50 on closed 15-minute candles. Never retries.
Flat: BUY 1 if EMA 20 > EMA 50, else SELL 1 short. Holding: close the position.
Default is a dry run. --live sends a REAL order.
"""
import socket
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests
import urllib3.util.connection
from dotenv import dotenv_values

urllib3.util.connection.allowed_gai_family = lambda: socket.AF_INET   # IPv4 only (static IP)

ROOT = Path(__file__).resolve().parents[1]
API, DATA = "https://api-t1.fyers.in/api/v3", "https://api-t1.fyers.in/data"
SYMBOL = "NSE:SBIN-EQ"
IST = timezone(timedelta(hours=5, minutes=30))
STATUS = {1: "Cancelled", 2: "Filled", 4: "In transit", 5: "Rejected", 6: "Pending", 7: "Expired"}
HEADERS = {"Authorization": dotenv_values(ROOT / ".env")["FYERS_APP_ID"] + ":"
           + (ROOT / "access_token.txt").read_text().strip(), "version": "3"}


def get(url, **params):
    """Read-only call. A failure stops the script."""
    r = requests.get(url, params=params, headers=HEADERS, timeout=20)
    try:
        body = r.json()
    except ValueError:
        body = {}
    if body.get("s") != "ok":
        sys.exit(f"STOPPED: reading {url} failed: HTTP {r.status_code} {body}")
    return body


def position():
    return int(sum(p["netQty"] for p in get(f"{API}/positions").get("netPositions") or []
                   if p["symbol"] == SYMBOL and p["productType"] == "INTRADAY"))


def orders():
    return [o for o in get(f"{API}/orders").get("orderBook") or [] if o["symbol"] == SYMBOL]


now = datetime.now(IST)
bars = get(f"{DATA}/history", symbol=SYMBOL, resolution="15", date_format=1, cont_flag=1,
           range_from=(now - timedelta(days=20)).date(), range_to=now.date())["candles"]
bars = [b for b in bars if b[0] + 900 <= now.timestamp()]             # closed candles only
if len(bars) < 50:
    sys.exit(f"STOPPED, no order sent. Only {len(bars)} closed candles.")
close = pd.Series([b[4] for b in bars])
ema20, ema50 = (close.ewm(span=n, adjust=False).mean().iloc[-1] for n in (20, 50))
last = datetime.fromtimestamp(bars[-1][0], IST)
is_open = any(m["exchange"] == 10 and m["segment"] == 10 and m.get("market_type") == "NORMAL"
              and m["status"] == "OPEN" for m in get(f"{DATA}/marketStatus")["marketStatus"])
funds = {f["title"]: f["equityAmount"] for f in get(f"{API}/funds")["fund_limit"]}
held, earlier = position(), orders()

print(f"{now:%Y-%m-%d %H:%M:%S} IST, NSE equity {'OPEN' if is_open else 'CLOSED'}")
print(f"Last closed candle {last:%Y-%m-%d %H:%M}, close {close.iloc[-1]} ({len(bars)} candles)")
print(f"EMA20 {ema20:.2f}  EMA50 {ema50:.2f}  ->", "BULLISH" if ema20 > ema50 else "BEARISH")
print(f"Intraday SBIN held {held}, available funds {funds.get('Available Balance')}")
print("Earlier SBIN orders:", [(o["id"], STATUS.get(o["status"])) for o in earlier])

side = (-1 if held > 0 else 1) if held else (1 if ema20 > ema50 else -1)
order = {"symbol": SYMBOL, "qty": abs(held) or 1, "type": 2, "side": side,
         "productType": "INTRADAY", "limitPrice": 0, "stopPrice": 0, "validity": "DAY",
         "disclosedQty": 0, "offlineOrder": False, "orderTag": f"sbin{int(time.time())}"}
print("Order:", "BUY" if side == 1 else "SELL", "(close)" if held else "(open)", order)

if any(o["status"] in (4, 6) and o["productType"] == "INTRADAY" for o in earlier):
    sys.exit("STOPPED, no order sent. An intraday SBIN order is already open.")
if not is_open:
    sys.exit("STOPPED, no order sent. The market is not open.")
if "--live" not in sys.argv:
    print("DRY RUN, nothing sent.")
    sys.exit(0)

try:                                                                  # sent exactly once
    r = requests.post(f"{API}/orders/sync", json=order, headers=HEADERS, timeout=20,
                      allow_redirects=False)
    print(f"Response: HTTP {r.status_code}", r.text)
except requests.RequestException as e:
    print("Response: UNKNOWN, the order may be live. Not resending.", repr(e))

for _ in range(3):                                                    # read-only checks
    time.sleep(2)
    mine = [o for o in orders() if str(o.get("orderTag", "")).endswith(order["orderTag"])]
    if mine and mine[0]["status"] not in (4, 6):
        break
for o in mine:
    print(f"Order book: {o['id']} {STATUS.get(o['status'], o['status'])}, filled "
          f"{o.get('filledQty')}/{o['qty']} at {o.get('tradedPrice')} {o.get('message', '')}")
if not mine:
    print("Order book: this order was not found.")
print("Intraday SBIN position now:", position())
