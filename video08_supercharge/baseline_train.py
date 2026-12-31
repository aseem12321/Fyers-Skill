"""Step 1 - baseline on 2022-2024 only."""
from engine import TRAIN, fetch, run
df = fetch(*TRAIN)
df.to_csv("nifty_2022_2024.csv")
r = run(df)
print(len(df), df.index[0].date(), df.index[-1].date())
print(f"return {r['return']:.2%}  maxDD {r['max_dd']:.2%}  closed {len(r['trades'])}  exposure {r['exposure']:.0%}")
for t in r["trades"]: print(t)
print("open:", r["open"])
