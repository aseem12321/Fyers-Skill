#!/usr/bin/env python3
"""RSI(14) long-only backtest on NSE:SBIN-EQ daily candles (2022-01-01 to 2025-12-31).

Uses the fyers-trading skill's FyersClient to fetch daily candles in <=366-day chunks
(no orders are ever placed).

Strategy rules:
- Long only, no stop loss, no warm-up period.
- RSI length 14 on close using pandas ewm(alpha=1/14) with default settings.
- If flat and RSI closes below 30 -> buy at next trading day's open.
- If holding and RSI closes above 70 -> sell at next trading day's open.
- Capital: Rs 1,00,000, fully invested, fractional units allowed.
- Costs per side: 0.12% charges + 0.05% slippage + Rs 20 flat per order.
- Buy & hold: first close to last close, no costs.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

# Reuse the fyers-trading skill REST client
SKILL_SCRIPTS = Path(__file__).resolve().parent.parent / ".agents" / "skills" / "fyers-trading" / "scripts"
sys.path.insert(0, str(SKILL_SCRIPTS))
from fyers_client import FyersClient  # noqa: E402

SYMBOL = "NSE:SBIN-EQ"
RESOLUTION = "D"
INITIAL_CAPITAL = 100_000.0
RSI_LENGTH = 14
RSI_BUY = 30.0
RSI_SELL = 70.0
CHARGE_RATE = 0.0012   # 0.12% per side
SLIPPAGE_RATE = 0.0005  # 0.05% per side
FLAT_FEE = 20.0        # Rs 20 per order

PERIODS = [
    ("2022-2024", "2022-01-01", "2024-12-31"),
    ("2025", "2025-01-01", "2025-12-31"),
    ("Full (2022-2025)", "2022-01-01", "2025-12-31"),
]


def fetch_daily_candles(fc: FyersClient, symbol: str, start: str, end: str) -> pd.DataFrame:
    """Fetch daily candles in <=365-day chunks (FYERS cap is 366 days per D request)."""
    start_ts = pd.Timestamp(start)
    end_ts = pd.Timestamp(end)

    rows: list[list] = []
    chunk_start = start_ts
    while chunk_start <= end_ts:
        chunk_end = min(chunk_start + pd.Timedelta(days=364), end_ts)
        resp = fc.history(
            symbol=symbol,
            resolution=RESOLUTION,
            range_from=chunk_start.strftime("%Y-%m-%d"),
            range_to=chunk_end.strftime("%Y-%m-%d"),
        )
        if resp.get("s") != "ok":
            raise RuntimeError(f"FYERS history failed for {chunk_start.date()}..{chunk_end.date()}: {resp}")
        candles = resp.get("candles") or []
        rows.extend(candles)
        chunk_start = chunk_end + pd.Timedelta(days=1)

    if not rows:
        raise RuntimeError(f"No candles returned for {symbol} between {start} and {end}")

    df = pd.DataFrame(rows, columns=["epoch", "open", "high", "low", "close", "volume"])
    df = df.drop_duplicates(subset=["epoch"]).sort_values("epoch").reset_index(drop=True)
    df["dt"] = pd.to_datetime(df["epoch"], unit="s", utc=True).dt.tz_convert("Asia/Kolkata")
    df["date"] = df["dt"].dt.strftime("%Y-%m-%d")
    df = df.set_index("dt")
    # Ensure exact date bounds in IST
    df = df[(df["date"] >= start) & (df["date"] <= end)].copy()
    return df


def compute_rsi(close: pd.Series, length: int = RSI_LENGTH) -> pd.Series:
    """Wilder-style RSI using pandas ewm(alpha=1/length) with default settings."""
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1.0 / length).mean()
    avg_loss = loss.ewm(alpha=1.0 / length).mean()
    rs = avg_gain / avg_loss
    rsi = 100.0 - (100.0 / (1.0 + rs))
    rsi = rsi.where(avg_loss != 0.0, np.where(avg_gain > 0.0, 100.0, 50.0))
    rsi = rsi.where(delta.notna(), np.nan)
    return rsi


def run_backtest(
    df_period: pd.DataFrame,
    label: str,
    initial_capital: float = INITIAL_CAPITAL,
    rsi_length: int = RSI_LENGTH,
    rsi_buy: float = RSI_BUY,
    rsi_sell: float = RSI_SELL,
    charge_rate: float = CHARGE_RATE,
    slippage_rate: float = SLIPPAGE_RATE,
    flat_fee: float = FLAT_FEE,
    entry_mode: str = "below_30",
) -> dict:
    """Run RSI backtest on an isolated slice with its own RSI calculation.

    entry_mode:
      - "below_30": buy at bar i open when RSI[i-1] < 30
      - "cross_above_30": buy at bar i open when RSI[i-2] < 30 and RSI[i-1] >= 30
    """
    if entry_mode not in ("below_30", "cross_above_30"):
        raise ValueError(f"Unknown entry_mode: {entry_mode}")

    df = df_period.copy()
    df["rsi"] = compute_rsi(df["close"], length=rsi_length)

    opens = df["open"].to_numpy(dtype=float)
    closes = df["close"].to_numpy(dtype=float)
    rsis = df["rsi"].to_numpy(dtype=float)
    dates = df["date"].to_numpy()

    cash = initial_capital
    qty = 0.0
    holding = False
    entry_date = ""
    entry_raw_open = 0.0
    entry_fill = 0.0
    entry_rsi = 0.0
    entry_equity = 0.0
    entry_cost = 0.0

    trades: list[dict] = []
    equity = np.empty(len(df), dtype=float)

    for i in range(len(df)):
        # Decide on previous bar's close (RSI[i-1]); execute at bar i's open (no look-ahead)
        if i > 0 and not np.isnan(rsis[i - 1]):
            prev_rsi = rsis[i - 1]
            if not holding:
                if entry_mode == "below_30":
                    buy_signal = prev_rsi < rsi_buy
                else:
                    buy_signal = (
                        i >= 2
                        and not np.isnan(rsis[i - 2])
                        and rsis[i - 2] < rsi_buy
                        and prev_rsi >= rsi_buy
                    )
                if buy_signal:
                    raw_open = opens[i]
                    fill_price = raw_open * (1.0 + slippage_rate)
                    # Fully invested: qty * fill_price * (1 + charge_rate) + flat_fee == cash
                    qty = (cash - flat_fee) / (fill_price * (1.0 + charge_rate))
                    buy_cost = qty * fill_price * charge_rate + flat_fee
                    entry_equity = cash
                    entry_cost = buy_cost
                    entry_date = str(dates[i])
                    entry_raw_open = raw_open
                    entry_fill = fill_price
                    entry_rsi = float(prev_rsi)
                    cash = 0.0
                    holding = True
            elif prev_rsi > rsi_sell:
                raw_open = opens[i]
                fill_price = raw_open * (1.0 - slippage_rate)
                gross = qty * fill_price
                sell_cost = gross * charge_rate + flat_fee
                cash = gross - sell_cost
                pnl = cash - entry_equity
                trades.append({
                    "entry_date": entry_date,
                    "entry_rsi": entry_rsi,
                    "entry_open": entry_raw_open,
                    "entry_fill": entry_fill,
                    "exit_date": str(dates[i]),
                    "exit_rsi": float(prev_rsi),
                    "exit_open": raw_open,
                    "exit_fill": fill_price,
                    "qty": qty,
                    "total_costs": entry_cost + sell_cost,
                    "pnl": pnl,
                    "ret_pct": (cash / entry_equity - 1.0) * 100.0,
                    "win": pnl > 0.0,
                })
                qty = 0.0
                holding = False

        equity[i] = cash + qty * closes[i]

    df["equity"] = equity
    df["strat_ret"] = df["equity"].pct_change().fillna(0.0)
    running_max = df["equity"].cummax()
    drawdown = (df["equity"] - running_max) / running_max * 100.0
    max_dd = float(drawdown.min())
    total_ret = (equity[-1] / initial_capital - 1.0) * 100.0
    bnh_ret = (closes[-1] / closes[0] - 1.0) * 100.0

    closed_trades = len(trades)
    wins = sum(1 for t in trades if t["win"])

    open_pos = None
    if holding:
        mtm_val = qty * closes[-1]
        open_pos = {
            "entry_date": entry_date,
            "entry_rsi": entry_rsi,
            "entry_fill": entry_fill,
            "last_date": str(dates[-1]),
            "last_close": closes[-1],
            "qty": qty,
            "mtm_value": mtm_val,
            "unrealized_pnl": mtm_val - entry_equity,
            "unrealized_ret_pct": (mtm_val / entry_equity - 1.0) * 100.0,
        }

    return {
        "label": label,
        "first_date": str(dates[0]),
        "last_date": str(dates[-1]),
        "bars": len(df),
        "first_close": float(closes[0]),
        "last_close": float(closes[-1]),
        "final_equity": float(equity[-1]),
        "return_pct": total_ret,
        "bnh_pct": bnh_ret,
        "max_dd_pct": max_dd,
        "closed_trades": closed_trades,
        "wins": wins,
        "trades": trades,
        "open_position": open_pos,
        "df": df,
    }


def print_result(res: dict) -> None:
    print(f"\n=== {res['label']} ({res['first_date']} to {res['last_date']}, {res['bars']} bars) ===")
    print(f"  First close : Rs {res['first_close']:.2f} | Last close : Rs {res['last_close']:.2f}")
    print(f"  Final equity: Rs {res['final_equity']:,.2f} (from Rs {INITIAL_CAPITAL:,.2f})")
    print(f"  Return      : {res['return_pct']:+.2f}%")
    print(f"  Buy & Hold  : {res['bnh_pct']:+.2f}% (first close to last close, no costs)")
    print(f"  Max Drawdown: {res['max_dd_pct']:.2f}%")
    print(f"  Closed      : {res['closed_trades']} trades | Wins: {res['wins']}")
    if res["trades"]:
        print("  Trades:")
        for idx, t in enumerate(res["trades"], 1):
            outcome = "WIN" if t["win"] else "LOSS"
            print(
                f"    #{idx}: {t['entry_date']} (RSI {t['entry_rsi']:.2f}, fill {t['entry_fill']:.2f}) "
                f"-> {t['exit_date']} (RSI {t['exit_rsi']:.2f}, fill {t['exit_fill']:.2f}) | "
                f"PnL Rs {t['pnl']:+,.2f} ({t['ret_pct']:+.2f}%) | Costs Rs {t['total_costs']:.2f} [{outcome}]"
            )
    if res["open_position"]:
        op = res["open_position"]
        print(
            f"  Open at end : entered {op['entry_date']} (RSI {op['entry_rsi']:.2f}, fill {op['entry_fill']:.2f}), "
            f"marked at {op['last_date']} close {op['last_close']:.2f} | "
            f"Unrealized Rs {op['unrealized_pnl']:+,.2f} ({op['unrealized_ret_pct']:+.2f}%)"
        )
    else:
        print("  Open at end : None")


def main() -> int:
    fc = FyersClient()
    full_df = fetch_daily_candles(fc, SYMBOL, "2022-01-01", "2025-12-31")
    print(f"Fetched {len(full_df)} daily candles for {SYMBOL}: {full_df['date'].iloc[0]} to {full_df['date'].iloc[-1]}")

    v1_results = []
    v2_results = []
    for label, start, end in PERIODS:
        sub = full_df[(full_df["date"] >= start) & (full_df["date"] <= end)]
        r1 = run_backtest(sub, label=f"v1 (<30) | {label}", entry_mode="below_30")
        r2 = run_backtest(sub, label=f"v2 (cross >=30) | {label}", entry_mode="cross_above_30")
        v1_results.append((label, r1))
        v2_results.append((label, r2))

    print("\n================ V1: BUY WHEN RSI < 30 ================")
    for _, r in v1_results:
        print_result(r)

    print("\n================ V2: BUY WHEN RSI CROSSES >= 30 ================")
    for _, r in v2_results:
        print_result(r)

    print("\n================ COMPARISON ================")
    header = (
        f"{'Period':<18} {'Version':<16} {'Return':>9} {'Buy&Hold':>9} "
        f"{'MaxDD':>9} {'Closed':>7} {'Wins':>5} {'OpenEnd':>8}"
    )
    print(header)
    print("-" * len(header))
    for (label, r1), (_, r2) in zip(v1_results, v2_results):
        for ver, r in (("v1 (<30)", r1), ("v2 (cross >=30)", r2)):
            open_flag = "Yes" if r["open_position"] else "No"
            print(
                f"{label:<18} {ver:<16} {r['return_pct']:>+8.2f}% {r['bnh_pct']:>+8.2f}% "
                f"{r['max_dd_pct']:>8.2f}% {r['closed_trades']:>7} {r['wins']:>5} {open_flag:>8}"
            )
        print("-" * len(header))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
