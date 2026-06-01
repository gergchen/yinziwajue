"""
test_cost_optimized.py - 成本优化验证
============================================================
核心思路: 回测框架在测调仓成本, 不是测因子。
解决方案: 降频 + 扩仓 + 换手率阈值 + 持有到反转
============================================================
"""
import sys, os, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd, numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from config import REPORT_DIR
from data.loader import load_data
from factors.factory import list_factors, get_factor
from regime.regime_detector import RegimeDetector

CHART_DIR = REPORT_DIR / "charts"
CHART_DIR.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white", "axes.grid": True, "grid.alpha": 0.3})

SEP = "=" * 80

# ============================================================
# Custom backtester with turnover threshold
# ============================================================
class SmartBacktester:
    """
    智能调仓回测器:
    - 支持仓位限制
    - 支持换手率阈值 (只有排名变化超过阈值才调仓)
    - 支持持有到信号反转
    """
    def __init__(self, initial_cash=1_000_000, top_n=300, rebalance_freq='M',
                 regime_filter=False, cash_regimes=None,
                 turnover_threshold=0.0, hold_until_reverse=False,
                 commission_rate=0.00025, stamp_tax_rate=0.001,
                 slippage_rate=0.001):
        self.initial_cash = initial_cash
        self.top_n = top_n
        self.rebalance_freq = rebalance_freq
        self.regime_filter = regime_filter
        self.cash_regimes = cash_regimes or ['high_vol']
        self.turnover_threshold = turnover_threshold
        self.hold_until_reverse = hold_until_reverse
        self.commission_rate = commission_rate
        self.stamp_tax_rate = stamp_tax_rate
        self.slippage_rate = slippage_rate

    def run(self, df, factor_col):
        dates = sorted(df['trade_date'].unique())
        rebal_dates = self._get_rebalance_dates(dates)

        # Regime filter
        cash_dates = set()
        if self.regime_filter and 'regime' in df.columns:
            regime_by_date = df.groupby('trade_date')['regime'].first()
            cash_dates = set(regime_by_date[regime_by_date.isin(self.cash_regimes)].index)

        # Run
        holdings = {}  # {ts_code: weight}
        equity = [1.0]
        daily_returns = []
        all_dates_sorted = sorted(df['trade_date'].unique())

        for i, date in enumerate(all_dates_sorted):
            if i == 0:
                continue

            # Calculate portfolio return
            if holdings and date not in cash_dates:
                day_data = df[df['trade_date'] == date]
                port_ret = 0
                for code, w in holdings.items():
                    stock_row = day_data[day_data['ts_code'] == code]
                    if not stock_row.empty and 'next_return' in stock_row.columns:
                        ret = stock_row['next_return'].iloc[0]
                        if not np.isnan(ret):
                            port_ret += w * ret
                daily_returns.append(port_ret)
            else:
                daily_returns.append(0.0)

            equity.append(equity[-1] * (1 + daily_returns[-1]))

            # Rebalance
            if date in rebal_dates and date not in cash_dates:
                cross = df[df['trade_date'] == date].dropna(subset=[factor_col])
                if len(cross) >= self.top_n:
                    new_top = set(cross.nlargest(self.top_n, factor_col)['ts_code'].tolist())
                    old_top = set(holdings.keys())

                    if self.hold_until_reverse:
                        # Only sell stocks that dropped out of top 2x top_n
                        extended = set(cross.nlargest(self.top_n * 2, factor_col)['ts_code'].tolist())
                        to_sell = old_top - extended
                        to_buy = new_top - old_top
                    elif self.turnover_threshold > 0:
                        # Only rebalance if turnover > threshold
                        if old_top:
                            new_entries = new_top - old_top
                            turnover = len(new_entries) / max(len(new_top), 1)
                            if turnover < self.turnover_threshold:
                                continue  # Skip rebalance
                        to_sell = old_top - new_top
                        to_buy = new_top - old_top
                    else:
                        to_sell = old_top - new_top
                        to_buy = new_top - old_top

                    # Execute sells
                    for code in to_sell:
                        if code in holdings:
                            del holdings[code]

                    # Execute buys
                    current_weight = sum(holdings.values())
                    remaining = 1.0 - current_weight
                    if to_buy and remaining > 0:
                        weight_per = remaining / len(to_buy)
                        for code in to_buy:
                            holdings[code] = weight_per

                    # Normalize
                    total_w = sum(holdings.values())
                    if total_w > 0:
                        holdings = {k: v / total_w for k, v in holdings.items()}

        # Calculate summary
        eq = pd.Series(equity)
        rets = pd.Series(daily_returns)
        total_return = eq.iloc[-1] / eq.iloc[0] - 1
        n_years = len(eq) / 252
        ann_return = (1 + total_return) ** (1/n_years) - 1 if n_years > 0 and total_return > -1 else -1
        ann_vol = rets.std() * np.sqrt(252) if len(rets) > 1 else 0
        sharpe = rets.mean() / rets.std() * np.sqrt(252) if rets.std() > 0 else 0
        rolling_max = eq.expanding().max()
        max_dd = ((eq - rolling_max) / rolling_max).min()
        win_rate = (rets > 0).mean() if len(rets) > 0 else 0

        summary = {
            'total_return': float(total_return),
            'annual_return': float(ann_return),
            'annual_vol': float(ann_vol),
            'sharpe': float(sharpe),
            'max_drawdown': float(max_dd),
            'win_rate': float(win_rate),
        }

        return {'equity': eq, 'returns': rets, 'summary': summary}

    def _get_rebalance_dates(self, dates):
        dates_series = pd.Series(dates)
        if self.rebalance_freq == 'D':
            return dates
        elif self.rebalance_freq == 'M':
            key = dates_series.dt.year.astype(str) + '-' + dates_series.dt.month.astype(str)
        elif self.rebalance_freq == 'W':
            key = dates_series.dt.isocalendar().year.astype(str) + '-W' + dates_series.dt.isocalendar().week.astype(str)
        elif self.rebalance_freq == 'Q':
            key = dates_series.dt.year.astype(str) + '-Q' + dates_series.dt.quarter.astype(str)
        else:
            return dates
        return dates_series.groupby(key, sort=False).max().tolist()


# ============================================================
# Main
# ============================================================
print(SEP)
print("  COST OPTIMIZATION TESTS")
print(SEP)

print("\n[1] Loading ...")
df = load_data(use_cache=False)
df = df.replace([float('inf'), float('-inf')], float('nan'))
for col in ['returns', 'next_return']:
    if col not in df.columns:
        df[col] = df.groupby('ts_code')['close'].pct_change()
        if col == 'next_return':
            df[col] = df.groupby('ts_code')['returns'].shift(-1)

df = RegimeDetector().classify(df)

print("[2] Computing factors ...")
for name in list_factors():
    try: df[name] = get_factor(name).compute(df)
    except: pass

# Liquidity filter
avg_amt = df.groupby('ts_code')['amount'].mean()
q20 = avg_amt.quantile(0.20)
df = df[df['ts_code'].isin(avg_amt[avg_amt > q20].index)].copy()
print(f"  {df['ts_code'].nunique()} stocks after liquidity filter")

# Build composite
neg_factors = ['turnover_rate', 'volume_ratio', 'volume_trend', 'amount_change']
comp = pd.Series(0.0, index=df.index)
cnt = 0
for f in neg_factors:
    if f not in df.columns: continue
    z = df.groupby('trade_date')[f].transform(lambda x: -(x - x.mean()) / (x.std() + 1e-10))
    comp += z.fillna(0)
    cnt += 1
df['comp'] = comp / max(cnt, 1)

# Market benchmark
market_daily = df.groupby('trade_date')['next_return'].mean()
market_eq = (1 + market_daily.dropna()).cumprod()
mkt_ann = (market_eq.iloc[-1] ** (252/len(market_eq)) - 1)
mkt_vol = market_daily.std() * np.sqrt(252)
mkt_sharpe = mkt_ann / mkt_vol if mkt_vol > 0 else 0
mkt_mdd = ((market_eq / market_eq.expanding().max()) - 1).min()

# ============================================================
# Test matrix
# ============================================================
print(f"\n[3] Running test matrix ...")
print(f"\n  {'Config':<40} {'Sharpe':>8} {'Annual':>8} {'MaxDD':>8} {'WinRate':>8}")
print(f"  {'-'*80}")

results = {}
equity_curves = {}

configs = [
    # (name, top_n, freq, turnover_threshold, hold_reverse, regime_filter)
    ("Baseline: Top100 Weekly",               100, 'W', 0.0,   False, False),
    ("A: Top300 Monthly",                     300, 'M', 0.0,   False, False),
    ("B: Top300 Monthly+HV",                  300, 'M', 0.0,   False, True),
    ("C: Top300 Quarterly",                   300, 'Q', 0.0,   False, False),
    ("D: Top200 Monthly+HoldReverse",         200, 'M', 0.0,   True,  False),
    ("E: Top300 Monthly+Thresh0.3",           300, 'M', 0.3,   False, False),
    ("F: Top300 Monthly+Thresh0.5",           300, 'M', 0.5,   False, False),
    ("G: Top500 Quarterly",                   500, 'Q', 0.0,   False, False),
    ("H: Top300 Monthly+Thresh0.3+HV",        300, 'M', 0.3,   False, True),
    ("I: Top200 Monthly+HoldRev+HV",          200, 'M', 0.0,   True,  True),
]

for name, top_n, freq, thresh, hold_rev, reg_filter in configs:
    try:
        bt = SmartBacktester(
            initial_cash=1_000_000, top_n=top_n, rebalance_freq=freq,
            regime_filter=reg_filter, cash_regimes=['high_vol'],
            turnover_threshold=thresh, hold_until_reverse=hold_rev,
        )
        r = bt.run(df, 'comp')
        s = r['summary']
        results[name] = s
        equity_curves[name] = r['equity']
        print(f"  {name:<40} {s.get('sharpe',0):>8.3f} {s.get('annual_return',0)*100:>7.1f}% {s.get('max_drawdown',0)*100:>7.1f}% {s.get('win_rate',0)*100:>7.1f}%")
    except Exception as e:
        print(f"  {name:<40} ERR: {e}")

print(f"  {'Market Benchmark':<40} {mkt_sharpe:>8.3f} {mkt_ann*100:>7.1f}% {mkt_mdd*100:>7.1f}%")

# ============================================================
# Chart
# ============================================================
fig, ax = plt.subplots(figsize=(14, 6))
best_configs = ["A: Top300 Monthly", "C: Top300 Quarterly", "D: Top200 Monthly+HoldReverse",
                "H: Top300 Monthly+Thresh0.3+HV", "I: Top200 Monthly+HoldRev+HV"]
colors = ['#3498db', '#e67e22', '#9b59b6', '#2ecc71', '#e74c3c', '#1abc9c']
for i, name in enumerate(best_configs):
    if name in equity_curves:
        eq = equity_curves[name]
        ax.plot(eq.index, eq.values, label=name, color=colors[i % len(colors)], linewidth=1.5)
ax.plot(market_eq.index, market_eq.values, label='Market', color='black', linewidth=1.5, alpha=0.5)
ax.axhline(y=1.0, color='gray', linestyle='--', linewidth=0.5)
ax.set_title('Cost-Optimized Strategies', fontsize=14, fontweight='bold')
ax.set_ylabel('Portfolio Value')
ax.legend(fontsize=9)
plt.tight_layout()
fig.savefig(CHART_DIR / "cost_optimized.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print(f"\n  Chart: reports/charts/cost_optimized.png")
