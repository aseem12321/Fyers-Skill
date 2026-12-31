#!/usr/bin/env python3
"""Opening Range Breakout (ORB) backtest on NSE:NIFTY50-INDEX 5-min candles.

Period: 2026-09-25 to 2026-12-23 (IST candle start times).
Uses the fyers-trading skill's FyersClient to fetch historical candles
(no orders are ever placed).

Rules:
- Opening range: high and low of candles with start time 09:15 <= t < 09:30 IST
  (i.e. 09:15, 09:20, 09:25 candles).
- Entry: from 09:30 up to and including the 14:30 candle (no signal after 14:30),
  first candle closing above range high -> LONG, below range low -> SHORT.
  Fill at the next candle's open. One trade per day.
- Stop loss: opposite side of the range, checked from the entry candle onward.
  If a candle opens beyond the stop, exit at that open; else if the candle's
  range hits the stop, exit at the stop.
- Time exit: if the stop is not hit, exit at the open of the 15:15 candle.
- Cost: 2 points per trade (subtracted from gross points).
"""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

import pandas as pd

# Reuse the fyers-trading skill REST client
SKILL_SCRIPTS = Path(__file__).resolve().parent.parent / ".agents" / "skills" / "fyers-trading" / "scripts"
sys.path.insert(0, str(SKILL_SCRIPTS))
from fyers_client import FyersClient  # noqa: E402

SYMBOL = "NSE:NIFTY50-INDEX"
RESOLUTION = "5"
START_DATE = "2026-09-25"
END_DATE = "2026-12-23"
COST_POINTS = 2.0

RANGE_START = dt.time(9, 15)
RANGE_END = dt.time(9, 30)      # exclusive: range candles are 09:15, 09:20, 09:25
ENTRY_START = dt.time(9, 30)    # inclusive
LAST_SIGNAL = dt.time(14, 30)   # inclusive: no signal after the 14:30 candle
EXIT_TIME = dt.time(15, 15)     # exit at the open of the 15:15 candle


def fetch_intraday_candles(
    fc: FyersClient,
    symbol: str,
    resolution: str,
    start: str,
    end: str,
    chunk_days: int = 90,
) -> pd.DataFrame:
    """Fetch minute candles in <=100-day chunks (FYERS cap for intraday history)."""
    start_ts = pd.Timestamp(start)
    end_ts = pd.Timestamp(end)

    rows: list[list] = []
    chunk_start = start_ts
    while chunk_start <= end_ts:
        chunk_end = min(chunk_start + pd.Timedelta(days=chunk_days - 1), end_ts)
        resp = fc.history(
            symbol=symbol,
            resolution=resolution,
            range_from=chunk_start.strftime("%Y-%m-%d"),
            range_to=chunk_end.strftime("%Y-%m-%d"),
        )
        if resp.get("s") != "ok":
            raise RuntimeError(
                f"FYERS history failed for {chunk_start.date()}..{chunk_end.date()}: {resp}"
            )
        rows.extend(resp.get("candles") or [])
        chunk_start = chunk_end + pd.Timedelta(days=1)

    if not rows:
        raise RuntimeError(f"No candles returned for {symbol} between {start} and {end}")

    df = pd.DataFrame(rows, columns=["epoch", "open", "high", "low", "close", "volume"])
    df = df.drop_duplicates(subset=["epoch"]).sort_values("epoch").reset_index(drop=True)
    df["dt"] = pd.to_datetime(df["epoch"], unit="s", utc=True).dt.tz_convert("Asia/Kolkata")
    df["date"] = df["dt"].dt.strftime("%Y-%m-%d")
    df["time"] = df["dt"].dt.time
    df = df[(df["date"] >= start) & (df["date"] <= end)].reset_index(drop=True)
    return df


def run_orb_backtest(df: pd.DataFrame, cost_points: float = COST_POINTS) -> tuple[list[dict], list[str]]:
    """Run the ORB backtest day by day. Returns (trades, skipped_days_notes)."""
    trades: list[dict] = []
    skipped: list[str] = []

    for day, day_df in df.groupby("date", sort=True):
        day_df = day_df.sort_values("epoch").reset_index(drop=True)
        times = day_df["time"].to_list()

        # Opening range: 09:15 <= start_time < 09:30
        or_mask = (day_df["time"] >= RANGE_START) & (day_df["time"] < RANGE_END)
        or_df = day_df[or_mask]
        if len(or_df) < 3:
            skipped.append(f"{day}: only {len(or_df)} opening range candle(s) (expected 3: 09:15, 09:20, 09:25)")
            continue

        # Ensure the 15:15 exit candle exists for this session
        exit_matches = day_df.index[day_df["time"] == EXIT_TIME].to_list()
        if not exit_matches:
            skipped.append(f"{day}: missing 15:15 exit candle (first={times[0]}, last={times[-1]})")
            continue
        exit_bar_idx = exit_matches[0]

        or_high = float(or_df["high"].max())
        or_low = float(or_df["low"].min())

        # Scan signal candles from 09:30 through 14:30 (inclusive)
        signal_idx = None
        side = 0  # +1 long, -1 short
        for i in range(len(day_df)):
            t = times[i]
            if t < ENTRY_START:
                continue
            if t > LAST_SIGNAL:
                break
            close_price = float(day_df.at[i, "close"])
            if close_price > or_high:
                signal_idx = i
                side = 1
                break
            if close_price < or_low:
                signal_idx = i
                side = -1
                break

        if signal_idx is None:
            continue

        entry_idx = signal_idx + 1
        if entry_idx >= exit_bar_idx:
            skipped.append(f"{day}: no candle between signal at {times[signal_idx]} and 15:15 exit")
            continue

        entry_time = times[entry_idx]
        entry_price = float(day_df.at[entry_idx, "open"])
        stop_price = or_low if side == 1 else or_high

        exit_reason = "TIME_1515"
        exit_time = times[exit_bar_idx]
        exit_price = float(day_df.at[exit_bar_idx, "open"])

        # Check stop loss from the entry candle up to (excluding) the 15:15 candle
        for j in range(entry_idx, exit_bar_idx):
            c_open = float(day_df.at[j, "open"])
            c_high = float(day_df.at[j, "high"])
            c_low = float(day_df.at[j, "low"])
            if side == 1:
                if c_open <= stop_price:
                    exit_price = c_open
                    exit_time = times[j]
                    exit_reason = "SL_GAP" if c_open < stop_price else "SL"
                    break
                if c_low <= stop_price:
                    exit_price = stop_price
                    exit_time = times[j]
                    exit_reason = "SL"
                    break
            else:
                if c_open >= stop_price:
                    exit_price = c_open
                    exit_time = times[j]
                    exit_reason = "SL_GAP" if c_open > stop_price else "SL"
                    break
                if c_high >= stop_price:
                    exit_price = stop_price
                    exit_time = times[j]
                    exit_reason = "SL"
                    break

        gross_pts = (exit_price - entry_price) * side
        net_pts = gross_pts - cost_points
        trades.append({
            "date": day,
            "side": "LONG" if side == 1 else "SHORT",
            "or_low": or_low,
            "or_high": or_high,
            "signal_time": times[signal_idx].strftime("%H:%M"),
            "entry_time": entry_time.strftime("%H:%M"),
            "entry_price": entry_price,
            "stop_price": stop_price,
            "exit_time": exit_time.strftime("%H:%M"),
            "exit_price": exit_price,
            "exit_reason": exit_reason,
            "gross_pts": gross_pts,
            "net_pts": net_pts,
            "win": net_pts > 0.0,
        })

    return trades, skipped


def print_summary(trades: list[dict], skipped: list[str], total_days: int) -> None:
    num_trades = len(trades)
    wins = sum(1 for t in trades if t["win"])
    total_net = sum(t["net_pts"] for t in trades)
    total_gross = sum(t["gross_pts"] for t in trades)
    avg_net = total_net / num_trades if num_trades else 0.0
    win_rate = (wins / num_trades * 100.0) if num_trades else 0.0

    print(f"Trading days in data : {total_days}")
    if skipped:
        print(f"Skipped sessions     : {len(skipped)}")
        for note in skipped:
            print(f"  - {note}")
    print(f"Trades               : {num_trades}")
    print(f"Wins                 : {wins} ({win_rate:.2f}%)")
    print(f"Total points (gross) : {total_gross:+.2f}")
    print(f"Total points (net)   : {total_net:+.2f} (after {COST_POINTS:.1f} pts/trade cost)")
    print(f"Avg points per trade : {avg_net:+.2f} (net)")

    last_10 = trades[-10:]
    print(f"\nLast {len(last_10)} trades:")
    header = (
        f"{'Date':<11} {'Side':<6} {'Sig':<6} {'Entry':<6} {'EntPx':>9} "
        f"{'Stop':>9} {'Exit':<6} {'ExtPx':>9} {'Reason':<10} {'Gross':>8} {'Net':>8} {'W/L':>4}"
    )
    print(header)
    print("-" * len(header))
    for t in last_10:
        wl = "W" if t["win"] else "L"
        print(
            f"{t['date']:<11} {t['side']:<6} {t['signal_time']:<6} {t['entry_time']:<6} "
            f"{t['entry_price']:>9.2f} {t['stop_price']:>9.2f} {t['exit_time']:<6} "
            f"{t['exit_price']:>9.2f} {t['exit_reason']:<10} {t['gross_pts']:>+8.2f} "
            f"{t['net_pts']:>+8.2f} {wl:>4}"
        )


def main() -> int:
    fc = FyersClient()
    df = fetch_intraday_candles(fc, SYMBOL, RESOLUTION, START_DATE, END_DATE)
    print(
        f"Fetched {len(df)} 5-min candles for {SYMBOL}: "
        f"{df['date'].iloc[0]} {df['time'].iloc[0].strftime('%H:%M')} to "
        f"{df['date'].iloc[-1]} {df['time'].iloc[-1].strftime('%H:%M')} IST"
    )
    trades, skipped = run_orb_backtest(df, cost_points=COST_POINTS)
    total_days = int(df["date"].nunique())
    print_summary(trades, skipped, total_days)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
