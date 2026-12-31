#!/usr/bin/env python3
"""Gap-up fill study and short trade on 5 NSE stocks, results combined.

Data only: uses the fyers-trading skill's FyersClient for candles. No orders are placed.

Gap up  : daily open is 1% to 15% above the previous daily close.
Fill    : same day, a 5-min candle's low touches the previous close.
          Minutes to fill = 09:15 to the END of that candle.
Adverse : highest high from 09:15 up to and including the fill candle (whole day if
          not filled), as % above the daily open.
Trade   : short at the daily open, buy back at the previous close if touched before the
          15:15 candle, else at the 15:15 candle's open. Cost 0.10% per round trip.

5-min data starts at INTRADAY_START, so the full test covers only gaps from that date.
For the whole period, daily candles still show how many gaps filled (daily low touched
the previous close), but not when, so that part is printed separately.

Candles are cached in video10_gap_fill/cache. Delete that folder to download again.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / ".agents" / "skills" / "fyers-trading" / "scripts"))
from fyers_client import FyersClient  # noqa: E402

SYMBOLS = ["NSE:RELIANCE-EQ", "NSE:HDFCBANK-EQ", "NSE:INFY-EQ", "NSE:SBIN-EQ", "NSE:TATASTEEL-EQ"]
START, END = "2025-01-01", "2026-12-29"
# The Standard plan serves only the last 1 year of 5-min candles (checked 30 Dec 2026).
# With FYERS Prime, set this to START to test the whole period.
INTRADAY_START = "2025-12-30"
DAILY_START = "2024-12-15"      # earlier, so the first day has a previous close
MIN_GAP, MAX_GAP = 1.0, 15.0    # percent, both inclusive
COST_PCT = 0.10                 # percent per round trip
EXIT_TIME = "15:15"
REQUEST_GAP_SEC = 1.3           # about 46 a minute; the Standard plan allows 50
CACHE = HERE / "cache"

# name, lowest gap (included), highest gap (excluded)
BUCKETS = [
    ("1% or more", 1.0, None),
    ("1.5% or more", 1.5, None),
    ("2% or more", 2.0, None),
    ("1% to 1.5%", 1.0, 1.5),
    ("1.5% to 2%", 1.5, 2.0),
]

_last_request = 0.0


def fetch(fc: FyersClient, symbol: str, resolution: str, start: str, end: str, chunk_days: int) -> pd.DataFrame:
    """Candles from the cache, or from FYERS in chunks at a safe pace."""
    global _last_request
    path = CACHE / f"{symbol.replace(':', '_')}_{resolution}_{start}_{end}.csv"
    if path.exists():
        df = pd.read_csv(path)
    else:
        rows: list[list] = []
        frm, last = pd.Timestamp(start), pd.Timestamp(end)
        while frm <= last:
            to = min(frm + pd.Timedelta(days=chunk_days - 1), last)
            time.sleep(max(0.0, _last_request + REQUEST_GAP_SEC - time.monotonic()))
            _last_request = time.monotonic()
            r = fc.history(symbol, resolution, f"{frm:%Y-%m-%d}", f"{to:%Y-%m-%d}")
            if r.get("s") != "ok" or not r.get("candles"):
                raise RuntimeError(f"No data for {symbol} {resolution} {frm.date()} to {to.date()}: {r}")
            rows += [c[:6] for c in r["candles"]]
            frm = to + pd.Timedelta(days=1)
        df = pd.DataFrame(rows, columns=["epoch", "open", "high", "low", "close", "volume"])
        df = df.drop_duplicates("epoch").sort_values("epoch")
        CACHE.mkdir(exist_ok=True)
        df.to_csv(path, index=False)
    ts = pd.to_datetime(df["epoch"], unit="s", utc=True).dt.tz_convert("Asia/Kolkata")
    df["date"] = ts.dt.strftime("%Y-%m-%d")
    df["time"] = ts.dt.strftime("%H:%M")
    return df


def daily_gaps(symbol: str, daily: pd.DataFrame) -> pd.DataFrame:
    """Gap-up days in the whole period, from daily candles only."""
    d = daily.assign(symbol=symbol, prev_close=daily["close"].shift(1))
    # Rounded so that a gap of exactly 1% is not lost to floating point
    d["gap"] = ((d["open"] / d["prev_close"] - 1) * 100).round(6)
    d["filled"] = d["low"] <= d["prev_close"]
    return d[d["date"].between(START, END) & d["gap"].between(MIN_GAP, MAX_GAP)]


def find_gaps(symbol: str, gap_days: pd.DataFrame, intraday: pd.DataFrame) -> tuple[list[dict], list[str]]:
    """Full test: one row per gap day, plus notes on gap days that could not be tested."""
    rows, skipped = [], []
    days = {d: g.reset_index(drop=True) for d, g in intraday.groupby("date")}
    for d in gap_days[gap_days["date"] >= INTRADAY_START].itertuples():
        c = days.get(d.date)
        if c is None or c["time"].iloc[0] != "09:15" or EXIT_TIME not in set(c["time"]):
            times = "no 5-min candles" if c is None else f"candles {c['time'].iloc[0]} to {c['time'].iloc[-1]}"
            skipped.append(f"{symbol} {d.date} gap {d.gap:.2f}%: {times}")
            continue

        touched = c.index[c["low"] <= d.prev_close]
        filled = len(touched) > 0
        minutes = None
        until_fill = c
        if filled:
            hh, mm = map(int, c.at[touched[0], "time"].split(":"))
            minutes = hh * 60 + mm + 5 - (9 * 60 + 15)
            until_fill = c.loc[: touched[0]]

        if filled and c.at[touched[0], "time"] < EXIT_TIME:
            exit_price = d.prev_close
        else:
            exit_price = c.loc[c["time"] == EXIT_TIME, "open"].iloc[0]

        rows.append({
            "symbol": symbol, "date": d.date, "gap": d.gap, "prev_close": d.prev_close, "open": d.open,
            "filled": filled, "minutes": minutes,
            "adverse": (until_fill["high"].max() / d.open - 1) * 100,
            "exit": exit_price,
            "net": (d.open - exit_price) / d.open * 100 - COST_PCT,
            "candles": len(c), "first_5m_open": c.at[0, "open"], "last_candle": c["time"].iloc[-1],
        })
    return rows, skipped


def in_bucket(gaps: pd.DataFrame, low: float, high: float | None) -> pd.DataFrame:
    g = gaps[gaps["gap"] >= low]
    return g if high is None else g[g["gap"] < high]


def print_table(gaps: pd.DataFrame) -> None:
    head = (f"{'Gap size':<13}{'Gaps':>5}{'Fill %':>8}{'Avg min':>9}{'Med min':>9}"
            f"{'Avg adv %':>11}{'Worst adv %':>13}{'Short win %':>13}{'Avg net %':>11}")
    print(head)
    print("-" * len(head))
    for name, low, high in BUCKETS:
        g = in_bucket(gaps, low, high)
        if g.empty:
            print(f"{name:<13}{0:>5}")
            continue
        print(f"{name:<13}{len(g):>5}{g['filled'].mean() * 100:>8.1f}{g['minutes'].mean():>9.1f}"
              f"{g['minutes'].median():>9.1f}{g['adverse'].mean():>11.2f}{g['adverse'].max():>13.2f}"
              f"{(g['net'] > 0).mean() * 100:>13.1f}{g['net'].mean():>+11.3f}")


def main() -> int:
    fc = FyersClient()
    rows, skipped, all_gaps = [], [], []
    for symbol in SYMBOLS:
        daily = fetch(fc, symbol, "D", DAILY_START, END, chunk_days=360)
        intraday = fetch(fc, symbol, "5", INTRADAY_START, END, chunk_days=95)
        gap_days = daily_gaps(symbol, daily)
        all_gaps.append(gap_days)
        r, s = find_gaps(symbol, gap_days, intraday)
        rows += r
        skipped += s
        print(f"{symbol:<18} {daily['date'].between(START, END).sum()} days, "
              f"{len(intraday)} 5-min candles, {len(gap_days)} gaps, {len(r)} fully tested")

    print(f"\nFULL TEST, {len(SYMBOLS)} stocks combined, {INTRADAY_START} to {END} (5-min data available)\n")
    if rows:
        gaps = pd.DataFrame(rows)
        gaps["minutes"] = pd.to_numeric(gaps["minutes"])
        gaps.to_csv(HERE / "gaps.csv", index=False)
        print_table(gaps)
        print("\nMinutes are for filled gaps only. Short results are after "
              f"{COST_PCT:.2f}% cost. Every gap is in gaps.csv.")
    else:
        print("No gaps found.")

    whole = pd.concat(all_gaps)
    print(f"\nDAILY CANDLES ONLY, {START} to {END}: gaps and fill %, no timing or trade\n")
    for name, low, high in BUCKETS:
        g = in_bucket(whole, low, high)
        fill = f"{g['filled'].mean() * 100:.1f}%" if len(g) else "-"
        print(f"{name:<13}{len(g):>5} gaps {fill:>7} filled")
    if skipped:
        print(f"\nGap days not tested ({len(skipped)}), no full session:")
        for note in skipped:
            print(f"  {note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
