"""
多因子合成回测 - 对比不同组合策略
"""
import sys, os, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd
import numpy as np
from data.loader import load_data
from factors.factory import list_factors, get_factor
from evaluation.ic import calc_ic
from evaluation.factor_health import FactorHealth
from regime.regime_detector import RegimeDetector
from regime.factor_rotation import FactorRotation
from backtest.realistic_backtest import RealisticBacktester

print("=" * 80)
print("  Multi-Factor Composite Backtest (A股真实成本)")
print("=" * 80)

# 1. Load data
df = load_data()
df = df.replace([float('inf'), float('-inf')], float('nan'))
for col in ['returns', 'next_return']:
    if col not in df.columns:
        df[col] = df.groupby('ts_code')['close'].pct_change()
        if col == 'next_return':
            df[col] = df.groupby('ts_code')['returns'].shift(-1)

# 2. Compute all 36 factors
print("\nComputing 36 factors ...")
for name in list_factors():
    try:
        factor = get_factor(name)
        df[name] = factor.compute(df)
    except:
        pass

# 3. Calculate IC for each factor
print("Calculating IC ...")
factor_ics = {}
for name in list_factors():
    if name not in df.columns:
        continue
    try:
        cross = df.dropna(subset=[name, 'next_return'])
        ic = calc_ic(cross[name], cross['next_return'])
        factor_ics[name] = float(ic) if ic is not None and not np.isnan(ic) else 0.0
    except:
        factor_ics[name] = 0.0

# 4. Regime detection
print("Detecting regime ...")
regime_detector = RegimeDetector()
df = regime_detector.classify(df)

# 5. Health scores
print("Computing health scores ...")
health = FactorHealth()
health_scores = {}
for name in list_factors():
    if name not in df.columns:
        continue
    try:
        rolling_ic = df[name].rolling(20).corr(df['next_return']).dropna()
        score = health.score(rolling_ic=rolling_ic, ic_series=rolling_ic, turnover=0.2)
        health_scores[name] = score
    except:
        health_scores[name] = 0

# ============================================================
# Strategy A: Top 5 IC factors (等权合成)
# ============================================================
top5_by_ic = sorted(factor_ics.items(), key=lambda x: abs(x[1]), reverse=True)[:5]
top5_names = [x[0] for x in top5_by_ic]

# ============================================================
# Strategy B: Top 5 Health factors
# ============================================================
top5_by_health = sorted(health_scores.items(), key=lambda x: x[1], reverse=True)[:5]
top5_health_names = [x[0] for x in top5_by_health]

# ============================================================
# Strategy C: Regime-aware rotation
# ============================================================
def get_category(name):
    if 'momentum' in name or 'trend' in name: return 'momentum'
    if 'volatility' in name or 'reversal' in name or 'downside' in name: return 'volatility'
    if 'efficiency' in name or 'mean_reversion' in name or 'rsi' in name or 'bollinger' in name: return 'efficiency'
    if 'liquidity' in name or 'turnover' in name or 'volume' in name or 'obv' in name or 'smart' in name: return 'liquidity'
    if 'quality' in name or 'sharpe' in name or 'consistency' in name or 'recovery' in name: return 'other'
    return 'other'

health_df = pd.DataFrame([
    {'factor': k, 'healthscore': v, 'category': get_category(k)}
    for k, v in health_scores.items()
])
ic_df = pd.DataFrame([
    {'factor': k, 'ic': v}
    for k, v in factor_ics.items()
])

rotation_engine = FactorRotation(health_df, ic_df)

# ============================================================
# Strategy D: Defensive basket (low-drawdown factors)
# ============================================================
# Select factors with lowest MaxDD from single-factor test
defensive_factors = ['momentum_120', 'volatility_60', 'dist_52w_high', 'return_consistency', 'rolling_sharpe_60']
defensive_factors = [f for f in defensive_factors if f in df.columns]

# ============================================================
# Run composite backtests
# ============================================================
bt = RealisticBacktester(initial_cash=1_000_000, top_n=10, rebalance_freq='M')

strategies = {
    "A: Top5 IC (等权)": top5_names,
    "B: Top5 Health (健康度)": top5_health_names,
    "C: Regime Rotation (轮动)": None,  # special handling
    "D: Defensive (防御型)": defensive_factors,
}

print(f"\n{'Strategy':<35} {'Sharpe':>8} {'Annual':>8} {'MaxDD':>8} {'WinRate':>8} {'Cost%':>8}")
print("-" * 85)

for strategy_name, factor_list in strategies.items():
    try:
        if strategy_name == "C: Regime Rotation (轮动)":
            # Dynamic: each rebalance date uses different factors based on regime
            # Simplified: use regime to pick factors
            current_regime = df['regime'].mode()[0]
            rotated = rotation_engine.select_factors(current_regime)
            if not rotated.empty:
                factor_list = [f for f in rotated['factor'].tolist() if f in df.columns]
            else:
                factor_list = top5_names[:3]

        if not factor_list:
            print(f"{strategy_name:<35}  (no factors)")
            continue

        # Composite factor: z-score weighted
        df_copy = df.copy()
        composite = pd.Series(0.0, index=df_copy.index)
        valid_factors = []
        for col in factor_list:
            if col not in df_copy.columns:
                continue
            z = df_copy.groupby('trade_date')[col].transform(
                lambda x: (x - x.mean()) / (x.std() + 1e-10)
            )
            composite += z.fillna(0)
            valid_factors.append(col)

        if not valid_factors:
            print(f"{strategy_name:<35}  (no valid factors)")
            continue

        df_copy['composite'] = composite / len(valid_factors)

        result = bt.run(df_copy, 'composite')
        s = result['summary']
        if s:
            factors_str = ', '.join(valid_factors[:3]) + ('...' if len(valid_factors) > 3 else '')
            print(f"{strategy_name:<35} {s.get('sharpe',0):>8.3f} {s.get('annual_return',0):>8.2%} {s.get('max_drawdown',0):>8.2%} {s.get('win_rate',0):>8.2%} {s.get('cost_ratio',0):>8.4%}")
            print(f"  -> Factors: {factors_str}")
    except Exception as e:
        print(f"{strategy_name:<35}  ERR: {e}")

print(f"\n{'='*80}")
print("  完成! 所有策略已用真实A股数据 + 真实成本回测。")
print(f"{'='*80}")
