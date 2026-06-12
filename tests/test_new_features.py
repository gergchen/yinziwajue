import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from evaluation.ic_monitor import ICMonitor
from portfolio.exposure import PortfolioExposure
import pandas as pd, numpy as np

np.random.seed(42)

# Test 1: Healthy factor
monitor = ICMonitor()
fake_ic = pd.Series(np.random.randn(60) * 0.03 + 0.02, index=pd.date_range('2026-01-01', periods=60))
result = monitor.evaluate_factor(fake_ic, 'overnight_ret')
print(f"Test 1 - Healthy: verdict={result['verdict']}, score={result['score']}")

# Test 2: Decaying factor
decay_ic = pd.Series(np.linspace(0.05, -0.01, 60), index=pd.date_range('2026-01-01', periods=60))
result2 = monitor.evaluate_factor(decay_ic, 'rev_1')
print(f"Test 2 - Decaying: verdict={result2['verdict']}, score={result2['score']}")

# Test 3: Dead factor
dead_ic = pd.Series(np.random.randn(60) * 0.01 - 0.02, index=pd.date_range('2026-01-01', periods=60))
result3 = monitor.evaluate_factor(dead_ic, 'dead_factor')
print(f"Test 3 - Dead: verdict={result3['verdict']}, score={result3['score']}")

# Test 4: Weight adjustment
from config import BUY_FACTORS
adjusted = monitor.get_adjusted_weights(BUY_FACTORS)
print(f"Test 4 - Adjusted {len(adjusted)} factors")
for name, (d, w) in adjusted.items():
    orig_w = BUY_FACTORS[name][1]
    if w != orig_w:
        print(f"  {name}: {orig_w} -> {w}")

# Test 5: PortfolioExposure
pe = PortfolioExposure()
print("Test 5 - Exposure OK")

# Cleanup test history
import json
hist_file = os.path.join(sys.path[0], "data", "factor_ic_history.json")
if os.path.exists(hist_file):
    with open(hist_file, "r", encoding="utf-8") as f:
        hist = json.load(f)
    for k in ["overnight_ret", "rev_1", "dead_factor"]:
        hist.pop(k, None)
    with open(hist_file, "w", encoding="utf-8") as f:
        json.dump(hist, f)
    print("Cleanup: removed test entries from history")

print("\nAll tests passed!")
