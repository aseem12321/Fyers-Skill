# Video 8 - Use case: optimize the EMA crossover. What Supercharge Mode does: try variants of the video 3 strategy,
# backtest them the same way, rank them, and check them on the test period.
import sys
from itertools import product
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "video03_ema_crossover"))
from backtest import TEST_FROM, backtest, load_candles  # reuse video 3

df = load_candles()
build, test = df[df.index < TEST_FROM], df[df.index >= TEST_FROM]


def summary(equity):
    return equity.iloc[-1] / equity.iloc[0] - 1, (equity / equity.cummax() - 1).min()


results = []
for fast, slow, stop in product([10, 20, 30], [50, 100, 200], [0, 0.03, 0.05]):
    build_ret, build_dd = summary(backtest(build, fast, slow, stop)[0])
    test_ret, test_dd = summary(backtest(test, fast, slow, stop)[0])
    name = f"EMA {fast}/{slow}" + (f" SL {stop:.0%}" if stop else "")
    results.append([name, build_ret, build_dd, test_ret, test_dd])

table = pd.DataFrame(results, columns=["variant", "build return", "build drawdown", "test return", "test drawdown"])
table = table.sort_values("build return", ascending=False).set_index("variant")
print("Ranked on the build period. A variant is only better if the TEST period holds up too.\n")
print(table.map(lambda x: f"{x:.1%}").to_string())
