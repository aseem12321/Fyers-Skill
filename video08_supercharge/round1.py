"""Step 2 - Supercharge round 1. Uses 2022-2024 ONLY and writes the locked pick to pick.json.

Selection rule, fixed by the council before any variant was run:
  Ranking return has exit costs deducted if a position is still open at the end.
  Eligible: >= 5 closed trades, return >= baseline, max drawdown no worse than baseline,
            and profit without the best trade >= baseline's.
  A stop must also have fired at least twice and beat the same EMA pair without a stop.
  Score   : median return/|max drawdown| of the cell and its adjacent EMA cells (same stop).
  Pick    : best score, if it beats the baseline's score by 10%. Else keep the baseline.
  Near-tie: within 10% of the best score, prefer no stop, then the EMAs closest to 20/50.
"""
import json
from itertools import product
from statistics import median

import pandas as pd

from engine import CAPITAL, CHARGES, FEE, SLIPPAGE, HERE, run
from dashboard import render_markdown
from evolution_log import log_decision, log_round, log_variant
from scorecard import scorecard

FASTS, SLOWS, STOPS = [15, 20, 25], [40, 50, 60], [0.0, 0.03, 0.05]
BASE = (20, 50, 0.0)


def label(k):
    return f"EMA {k[0]}/{k[1]}" + (f" SL {k[2]:.0%}" if k[2] else " no SL")


def main():
    df = pd.read_csv(HERE / "nifty_2022_2024.csv", index_col=0, parse_dates=True)
    assert df.index.max() < pd.Timestamp("2025-01-01"), "2025 must not be used here"
    res, rows = {}, {}
    for k in product(FASTS, SLOWS, STOPS):
        r = res[k] = run(df, *k)
        final = CAPITAL * (1 + r["return"])
        pnls = [t["pnl"] for t in r["trades"]]
        if r["open"]:
            final = final * (1 - SLIPPAGE) * (1 - CHARGES) - FEE
            pnls.append(final - (CAPITAL + sum(pnls)))
        net = final / CAPITAL - 1
        rows[k] = {"variant": label(k), "return": r["return"], "return_if_closed": net,
                   "max_dd": r["max_dd"], "closed_trades": len(r["trades"]),
                   "open_at_end": bool(r["open"]),
                   "stop_exits": sum(t["reason"] == "stop" for t in r["trades"]),
                   "pnl_ex_best": sum(pnls) - max(pnls), "ret_dd": net / abs(r["max_dd"])}
    for (f, s, st), row in rows.items():
        i, j = FASTS.index(f), SLOWS.index(s)
        row["score"] = median(rows[(FASTS[a], SLOWS[b], st)]["ret_dd"]
                              for a in range(3) for b in range(3)
                              if abs(a - i) <= 1 and abs(b - j) <= 1)
    b = rows[BASE]
    for k, row in rows.items():
        why = []
        if row["closed_trades"] < 5: why.append("under 5 trades")
        if row["return_if_closed"] < b["return_if_closed"]: why.append("return below baseline")
        if row["max_dd"] < b["max_dd"]: why.append("drawdown worse")
        if row["pnl_ex_best"] < b["pnl_ex_best"]: why.append("weaker without best trade")
        if k[2]:
            if row["stop_exits"] < 2: why.append("stop fired under 2 times")
            if row["return_if_closed"] <= rows[(k[0], k[1], 0.0)]["return_if_closed"]:
                why.append("no better than same EMAs without stop")
        row["rejected_because"] = "; ".join(why)
    ok = [k for k in rows if k != BASE and not rows[k]["rejected_because"]]
    pick = BASE
    if ok:
        top = max(rows[k]["score"] for k in ok)
        if top >= 1.1 * b["score"]:
            near = [k for k in ok if rows[k]["score"] >= 0.9 * top
                    and rows[k]["score"] >= 1.1 * b["score"]]
            pick = min(near, key=lambda k: (k[2] > 0, abs(k[0] - 20) / 5 + abs(k[1] - 50) / 10,
                                            -rows[k]["score"]))

    table = pd.DataFrame(rows.values()).sort_values("score", ascending=False)
    table.to_csv(HERE / "round1_results.csv", index=False)
    print(table.round(4).to_string(index=False))
    print("\nbaseline score", round(b["score"], 3), "| eligible:", [label(k) for k in ok])
    print("LOCKED PICK:", label(pick))
    (HERE / "pick.json").write_text(json.dumps(
        {"fast": pick[0], "slow": pick[1], "stop": pick[2], "label": label(pick),
         "is_baseline": pick == BASE}, indent=2))

    log = HERE / "evolution.jsonl"
    log.unlink(missing_ok=True)          # this script is the whole of round 1
    log_decision(1, "Grid: fast 15/20/25 x slow 40/50/60 x stop none/3%/5%; rule in round1.py",
                 ["Integrity vetoed a no-re-entry rule after stops", "Stops cost ~0.38% per re-buy"],
                 True, path=str(log))
    cards = {}
    for k, r in res.items():
        c = scorecard(r["strat_ret"], r["trades"], CAPITAL, freq="D")
        c["return_pct"] = round(r["return"], 6)      # full equity return, incl. any open trade
        cards[label(k)] = c
        log_variant(1, label(k), c, "accepted" if k == pick else "rejected",
                    objective="return / max drawdown", rules_changed=["EMA lengths", "stop loss"],
                    reason="locked pick" if k == pick else
                    rows[k]["rejected_because"] or "baseline" * (k == BASE) or "lost on score/tie-break",
                    path=str(log))
    log_round(1, "return / max drawdown", label(pick), "One round only, stopped.", path=str(log))
    (HERE / "dashboard_2022_2024.md").write_text(
        f"Locked pick: {label(pick)}. The star below only marks the highest Sharpe, not the pick.\n\n"
        + render_markdown(cards, "risk_adjusted"), encoding="utf-8")


if __name__ == "__main__":
    main()
