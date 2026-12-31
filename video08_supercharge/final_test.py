"""Step 3 - run the baseline and the locked pick on 2025. Refuses to run a second time."""
import json

import pandas as pd

from engine import HERE, TEST, fetch, run

OUT = HERE / "final_2025.csv"
if OUT.exists():
    raise SystemExit(f"2025 was already tested once. Result:\n{OUT.read_text()}")
pick = json.loads((HERE / "pick.json").read_text())
df = fetch(*TEST)
print(len(df), "candles", df.index[0].date(), "to", df.index[-1].date())
rows, tests = [], {"Baseline EMA 20/50 no SL": (20, 50, 0.0),
                   "Pick " + pick["label"]: (pick["fast"], pick["slow"], pick["stop"])}
if pick["is_baseline"]:                    # no variant qualified, so there is only one test
    tests.popitem()
for name, args in tests.items():
    r = run(df, *args)
    rows.append({"variant": name, "return": r["return"], "max_dd": r["max_dd"],
                 "closed_trades": len(r["trades"]), "open_at_end": bool(r["open"]),
                 "stop_exits": sum(t["reason"] == "stop" for t in r["trades"])})
    print(name, *r["trades"], "open: " + str(r["open"]), sep="\n  ")
pd.DataFrame(rows).to_csv(OUT, index=False)
print(pd.DataFrame(rows).round(4).to_string(index=False))
