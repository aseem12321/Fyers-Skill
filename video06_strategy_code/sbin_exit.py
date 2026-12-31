"""Exit ONLY the NSE:SBIN-EQ intraday position, then show today's SBIN trades and P&L.
Sends one exit request, never retries, and never opens a position.
Default is a dry run. --live sends the REAL exit.
"""
import socket
import sys
import time
from pathlib import Path

import requests
import urllib3.util.connection
from dotenv import dotenv_values

urllib3.util.connection.allowed_gai_family = lambda: socket.AF_INET   # IPv4 only (static IP)
ROOT = Path(__file__).resolve().parents[1]
API, SYMBOL = "https://api-t1.fyers.in/api/v3", "NSE:SBIN-EQ"
STATUS = {1: "Cancelled", 2: "Filled", 4: "In transit", 5: "Rejected", 6: "Pending", 7: "Expired"}
HEADERS = {"Authorization": dotenv_values(ROOT / ".env")["FYERS_APP_ID"] + ":"
           + (ROOT / "access_token.txt").read_text().strip(), "version": "3"}


def get(path):
    r = requests.get(f"{API}/{path}", headers=HEADERS, timeout=20)
    try:
        body = r.json()
    except ValueError:
        body = {}
    if body.get("s") != "ok":
        sys.exit(f"STOPPED: reading {path} failed: HTTP {r.status_code} {body}")
    return body


def sbin(path, key):
    return [x for x in get(path).get(key) or [] if x["symbol"] == SYMBOL]


def intraday():
    return [p for p in sbin("positions", "netPositions") if p["productType"] == "INTRADAY"]


def report():
    print("\nToday's SBIN trades:")
    for t in sorted(sbin("tradebook", "tradeBook"), key=lambda t: t["orderDateTime"]):
        print(f"  {t['orderDateTime']}  {'BUY' if t['side'] == 1 else 'SELL'} {t['tradedQty']}"
              f" at {t['tradePrice']}  {t['productType']}  order {t['orderNumber']}")
    for p in intraday():
        print(f"Position: net {p['netQty']}, buy avg {p['buyAvg']}, sell avg {p['sellAvg']}, "
              f"realized {p['realized_profit']}, unrealized {p['unrealized_profit']}, P&L {p['pl']}")


open_pos = [p for p in intraday() if p["netQty"] != 0]
print("Open SBIN intraday:", [(p["id"], p["netQty"], p["netAvg"], "ltp", p["ltp"]) for p in open_pos])
pending = [o["id"] for o in sbin("orders", "orderBook") if o["status"] in (4, 6)]

if not open_pos:
    print("Nothing to exit.")
elif len(open_pos) > 1 or pending:
    sys.exit(f"STOPPED, nothing sent. Positions {len(open_pos)}, open SBIN orders {pending}")
else:
    body = {"id": [open_pos[0]["id"]]}
    print("Exit request:", body)
    if "--live" not in sys.argv:
        print("DRY RUN, nothing sent.")
    else:
        before = {o["id"] for o in sbin("orders", "orderBook")}
        try:                                                          # sent exactly once
            r = requests.delete(f"{API}/positions", json=body, headers=HEADERS, timeout=20,
                                allow_redirects=False)
            print(f"Response: HTTP {r.status_code}", r.text)
        except requests.RequestException as e:
            print("Response: UNKNOWN, the exit may have gone through. Not resending.", repr(e))
        for _ in range(4):                                            # read-only checks
            time.sleep(2)
            if not any(p["netQty"] for p in intraday()):
                break
        for o in sbin("orders", "orderBook"):
            if o["id"] not in before:
                print(f"Order book: {o['id']} {STATUS.get(o['status'], o['status'])}, side {o['side']},"
                      f" filled {o['filledQty']}/{o['qty']} at {o['tradedPrice']} {o.get('message', '')}")
report()
