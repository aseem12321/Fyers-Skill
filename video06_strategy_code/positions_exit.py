# Video 6 - Positions and P&L, exit a position (or all), then today's trades.
# LIVE FILE: exits the SBIN intraday position as soon as you run it.
import socket

import urllib3.util.connection
urllib3.util.connection.allowed_gai_family = lambda: socket.AF_INET   # use IPv4 (registered static IP)
import time
from pathlib import Path

from dotenv import dotenv_values
from fyers_apiv3 import fyersModel

EXIT = "NSE:SBIN-EQ-INTRADAY"

ROOT = Path(__file__).resolve().parents[1]
env = dotenv_values(ROOT / ".env")
fyers = fyersModel.FyersModel(client_id=env["FYERS_APP_ID"], token=(ROOT / "access_token.txt").read_text().strip(), log_path="")

# 1. Positions and P&L
positions = fyers.positions()
print("OPEN POSITIONS")
for p in positions.get("netPositions", []):
    if p["netQty"]:
        print(f"  {p['id']:<28} qty {p['netQty']:>5}  avg {p['netAvg']:>9.2f}  ltp {p['ltp']:>9.2f}  P&L {p['pl']:>9.2f}")
overall = positions.get("overall", {})
print(f"Realised P&L {overall.get('pl_realized')}   Unrealised {overall.get('pl_unrealized')}")

# 2. Exit
if EXIT:
    print("\nExiting", EXIT)
    print(fyers.exit_positions(data={} if EXIT == "ALL" else {"id": EXIT}))
    time.sleep(2)

# 3. Today's trades
print("\nTRADES TODAY")
for t in fyers.tradebook().get("tradeBook", []):
    print(f"  {'BUY ' if t['side'] == 1 else 'SELL'} {t['tradedQty']} x {t['symbol']} @ {t['tradePrice']}")