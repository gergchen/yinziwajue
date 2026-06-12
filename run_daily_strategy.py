# -*- coding: utf-8 -*-
"""今日 Top10 策略 - 基于排名最优因子 (P0 优化版)
============================================================
P0 改进:
  1. Regime Detection 接入选股流程
  2. IC 衰减自动调权重
  3. 波动率动态仓位
============================================================
"""
import sys, os, warnings, time, json
warnings.filterwarnings('ignore')
os.chdir('d:/claude/yinziwajue')
sys.path.insert(0, '.')
import pandas as pd, numpy as np
from datetime import datetime
from data.loader import load_data
from utils.name_resolver import get_stock_name as gsn
from factors.alpha_v2 import compute_all_factors, FACTOR_CONFIG
from factors.wq_alphas import compute_wq_alphas, WQ_ALPHA_CONFIG
from factors.overlay import overlay

# P0 新增导入
from regime.regime_detector import RegimeDetector
from evaluation.ic_monitor import ICMonitor
from config import (
    BUY_FACTORS, REGIME_FACTOR_ADJUST, REGIME_RULES,
    vol_adjusted_size, POSITION_SIZE, TARGET_VOLATILITY
)
from constraints.portfolio_constraints import constraints
from portfolio.risk_parity import risk_parity

P = lambda *a, **kw: print(*a, **kw, flush=True)
P("=" * 70)
P(f"  Top10 Strategy (P0 优化版)  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
P("=" * 70)

holdings = {}
if os.path.exists('data/portfolio_holdings.csv'):
    h = pd.read_csv('data/portfolio_holdings.csv', dtype={'code': str})
    for _, r in h.iterrows():
        holdings[str(r['code']).zfill(6)] = {'name': r['name'], 'qty': int(r['qty']), 'cost': float(r['cost_price']), 'cat': r['category']}

P(f"\n  当前持仓: {len(holdings)} 只")
for code, h in holdings.items():
    P(f"    {code} {h['name']:<8} {h['qty']}股 成本{h['cost']:.2f}")

P(f"\n[1] 加载数据 ...")
t0 = time.time()
df = load_data(use_cache=False)
df = df.replace([np.inf, -np.inf], np.nan)
if 'returns' not in df.columns:
    df['returns'] = df.groupby('ts_code')['close'].pct_change()
ld = df['trade_date'].max()
P(f"  {df['ts_code'].nunique()} stocks, date: {ld} ({time.time()-t0:.1f}s)")


# ============================================================
# P0-1: Regime Detection
# ============================================================
P("\n[P0-1] Regime Detection ...")
regime_detector = RegimeDetector()
df = regime_detector.classify(df)
latest_regime = df[df['trade_date'] == ld]['regime'].iloc[0]
regime_rule = REGIME_RULES.get(latest_regime, {})
P(f"  市场状态: {latest_regime.upper()}")
P(f"  建议仓位: {regime_rule.get('position', 0.7)*100:.0f}%")
P(f"  操作建议: {regime_rule.get('action', '正常选股')}")

# 熊市/高波动 → 跳过选股
if latest_regime in ('bear', 'high_vol'):
    P(f"\n  ⚠️  市场处于 {latest_regime.upper()} 状态，建议空仓观望")
    P(f"  今日不生成选股策略")
    sys.exit(0)


# ============================================================
# 仓位调节器 (保留原有 overlay)
# ============================================================
P("\n[Overlay] 仓位调节器 ...")
signal = overlay.compute(df)
P(overlay.format_report(signal))

avg_amt = df.groupby('ts_code')['amount'].mean()
df = df[df['ts_code'].isin(avg_amt[avg_amt > avg_amt.quantile(0.20)].index)].copy()

P(f"\n[2] 计算因子 ...")
t0 = time.time()
df = compute_all_factors(df)
df = compute_wq_alphas(df)
P(f"  Done ({time.time()-t0:.1f}s)")

latest = df[df['trade_date'] == ld].copy()
px = latest['ts_code'].str[:3]
lim = np.where(px.isin(['300','301','688','689']), 0.195, 0.095)
mask = np.abs(latest['returns'].fillna(0).values) < lim
latest = latest[mask].copy()


# ============================================================
# P0-2: IC 动态调权
# ============================================================
P("\n[P0-2] IC 动态调权 ...")
# 添加 next_return 列 (用于 IC 计算)
df['next_return'] = df.groupby('ts_code')['returns'].shift(-1)

# 定义基础因子权重
top_factors = {
    'amihud_20':      {'w': 1.0, 'd': 'long',  'sharpe': 1.826, 'label': 'Amihud非流动性'},
    'wq_alpha42':     {'w': 0.9, 'd': 'long',  'sharpe': 1.375, 'label': 'VWAP偏离'},
    'wq_alpha44':     {'w': 0.8, 'd': 'long',  'sharpe': 1.155, 'label': '量价相关'},
    'wq_alpha46':     {'w': 0.7, 'd': 'short', 'sharpe': 1.064, 'label': '日反转'},
    'wq_alpha2':      {'w': 0.7, 'd': 'short', 'sharpe': 1.015, 'label': '开量相关'},
    'vol_ratio':      {'w': 0.6, 'd': 'short', 'sharpe': 0.904, 'label': '波动比'},
    'wq_alpha99':     {'w': 0.6, 'd': 'long',  'sharpe': 0.855, 'label': '高低价量'},
    'quality_score':  {'w': 0.5, 'd': 'long',  'sharpe': 0.846, 'label': '低波动质量'},
    'turnover_ma_20': {'w': 0.5, 'd': 'short', 'sharpe': 0.722, 'label': '换手率'},
    'wq_alpha22':     {'w': 0.4, 'd': 'short', 'sharpe': 0.720, 'label': '高价量变化'},
}

# 转换为 BUY_FACTORS 格式用于 IC 评估
buy_factors_for_ic = {name: (cfg['d'], cfg['w']) for name, cfg in top_factors.items()}

# 调用 ICMonitor
ic_monitor = ICMonitor()
ic_report = ic_monitor.evaluate_all(df, list(top_factors.keys()))
adjusted_weights = ic_monitor.get_adjusted_weights(buy_factors_for_ic, ic_report)

# 应用 IC 调整后的权重
for name, cfg in top_factors.items():
    if name in adjusted_weights:
        _, new_weight = adjusted_weights[name]
        old_weight = cfg['w']
        if abs(new_weight - old_weight) > 0.01:
            P(f"  {name}: {old_weight:.2f} → {new_weight:.2f}")
        cfg['w'] = new_weight


# ============================================================
# P0-1 续: Regime 因子权重调整
# ============================================================
P("\n[P0-1] Regime 因子调整 ...")
if latest_regime in REGIME_FACTOR_ADJUST:
    rules = REGIME_FACTOR_ADJUST[latest_regime]
    boost_list = rules.get('boost', [])
    reduce_list = rules.get('reduce', [])
    boost_ratio = rules.get('boost_ratio', 1.0)
    reduce_ratio = rules.get('reduce_ratio', 1.0)
    
    for name, cfg in top_factors.items():
        old_w = cfg['w']
        if name in boost_list:
            cfg['w'] *= boost_ratio
            P(f"  ↑ {name}: {old_w:.2f} → {cfg['w']:.2f} (boost)")
        elif name in reduce_list:
            cfg['w'] *= reduce_ratio
            P(f"  ↓ {name}: {old_w:.2f} → {cfg['w']:.2f} (reduce)")


P(f"\n[3] 评分因子:")
P(f"  {'因子':<20} {'方向':<6} {'权重':>6} {'Sharpe':>8} {'说明'}")
P(f"  {'-'*65}")
for fn, cfg in top_factors.items():
    d = '买高' if cfg['d'] == 'long' else '买低'
    P(f"  {fn:<20} {d:<6} {cfg['w']:>6.1f} {cfg['sharpe']:>8.3f} {cfg['label']}")

parts = []
for fn, cfg in top_factors.items():
    if fn not in latest.columns:
        continue
    v = latest[fn].astype(float)
    mu, sg = v.mean(), v.std()
    if sg < 1e-10:
        continue
    z = ((v - mu) / sg).clip(-3, 3)
    if cfg['d'] == 'short':
        z = -z
    parts.append(z.rename(fn) * cfg['w'] * cfg['sharpe'])

stacked = pd.concat(parts, axis=1)
latest['score'] = stacked.sum(axis=1)
valid = latest.dropna(subset=['score'])
valid = valid[np.isfinite(valid['score'])]

P(f"\n[4] Top 10 候选 (应用约束前):")
top10_raw = valid.nlargest(20, 'score')  # 取更多候选

# 构建候选列表
raw_candidates = []
for i, (_, r) in enumerate(top10_raw.iterrows()):
    code = str(r['ts_code']).split('.')[0].zfill(6)
    name = holdings.get(code, {}).get('name', '') or gsn(code)
    raw_candidates.append({
        'code': code,
        'name': name,
        'score': float(r['score']),
        'price': float(r.get('close', 0)),
        'vol': float(r.get('realized_vol_60', 0.03)),
    })

# 应用 P1 约束
P(f"\n[P1] 应用组合约束 ...")
top10_list = constraints.apply_all(raw_candidates, holdings, df)
P(f"  约束后候选: {len(top10_list)} 只")

# P2: 风险平价优化
P(f"\n[P2] 风险平价优化 ...")
candidate_codes = [c['code'] for c in top10_list[:10]]
# 转换为 ts_code 格式
ts_codes = []
for code in candidate_codes:
    if code.startswith(('0', '3')):
        ts_codes.append(f"{code}.SZ")
    else:
        ts_codes.append(f"{code}.SH")

# 计算风险平价权重
rp_weights = risk_parity.optimize(df, ts_codes)

# 将 ts_code 转回 code
rp_weights_by_code = {}
for ts_code, weight in rp_weights.items():
    code = ts_code.split('.')[0].zfill(6)
    rp_weights_by_code[code] = weight

# 显示风险平价权重
names_map = {c['code']: c['name'] for c in top10_list}
for code in candidate_codes:
    w = rp_weights_by_code.get(code, 0)
    name = names_map.get(code, '')
    P(f"  {code} {name:<10} 风险平价权重: {w*100:.1f}%")

# 从 valid 中筛选
top10_codes = [c['code'] for c in top10_list[:10]]
top10 = valid[valid['ts_code'].apply(lambda x: str(x).split('.')[0].zfill(6) in top10_codes)]
P(f"\n  {'#':<4} {'Code':<8} {'Name':<10} {'Score':>8} {'Price':>8} {'Ret%':>7} {'AmtW':>7} {'Vol%':>7} {'Pos%':>6} {'Status'}")
P(f"  {'-'*80}")

candidates = []
for i, (_, r) in enumerate(top10.iterrows()):
    code = str(r['ts_code']).split('.')[0].zfill(6)
    p = r.get('close', 0)
    ret = r.get('returns', 0) * 100
    sc = r['score']
    am = r.get('amount', 0) / 10000
    name = holdings.get(code, {}).get('name', '') or gsn(code)
    
    # P0-3: 波动率动态仓位
    stock_vol = r.get('realized_vol_60', 0.03)
    if stock_vol <= 0:
        stock_vol = 0.02  # 默认 2%
    pos_pct = rp_weights_by_code.get(code, vol_adjusted_size(POSITION_SIZE, stock_vol))
    
    if code in holdings:
        pnl = (p / holdings[code]['cost'] - 1) * 100
        status = f'HOLD({pnl:+.1f}%)'
    else:
        status = 'NEW'
    candidates.append({'code': code, 'score': float(sc), 'price': float(p), 'vol': float(stock_vol), 'pos_pct': float(pos_pct)})
    P(f"  {i+1:<4} {code:<8} {name:<10} {sc:>8.2f} {p:>8.2f} {ret:>+6.1f}% {am:>7.0f} {stock_vol*100:>6.1f}% {pos_pct*100:>5.1f}%  {status}")

P(f"\n[5] 持仓诊断:")
top10_codes = set(c['code'] for c in candidates)
all_ranked = valid.sort_values('score', ascending=False).reset_index(drop=True)
code_rank = {}
for i, (_, r) in enumerate(all_ranked.iterrows()):
    c = str(r['ts_code']).split('.')[0].zfill(6)
    code_rank[c] = i + 1

P(f"  {'Code':<8} {'Name':<10} {'Cost':>8} {'Score':>8} {'Rank':>6} {'建议'}")
P(f"  {'-'*60}")

recs = []
for code, h in holdings.items():
    rank = code_rank.get(code, 9999)
    row = valid[valid['ts_code'].str.startswith(code)]
    sc = float(row['score'].iloc[0]) if len(row) > 0 else 0
    if code in top10_codes:
        advice = 'HOLD'
    elif rank <= 50:
        advice = 'HOLD'
    elif rank <= 200:
        advice = 'WATCH'
    else:
        advice = 'SELL'
    recs.append({'code': code, 'name': h['name'], 'advice': advice, 'rank': rank, 'score': sc})
    P(f"  {code:<8} {h['name']:<10} {h['cost']:>8.2f} {sc:>8.2f} {rank:>6}  {advice}")

P(f"\n{'='*70}")
P(f"  操作建议")
P(f"{'='*70}")

sell_list = [r for r in recs if r['advice'] == 'SELL']
buy_list = [c for c in candidates if c['code'] not in holdings]
hold_list = [r for r in recs if r['advice'] == 'HOLD']
watch_list = [r for r in recs if r['advice'] == 'WATCH']

if sell_list:
    P(f"\n  [卖出] 排名过低:")
    for s in sell_list:
        P(f"    {s['code']} {s['name']}  排名#{s['rank']}")
if buy_list:
    P(f"\n  [买入] Top10新股票:")
    for b in buy_list:
        rank = code_rank.get(b['code'], 9999)
        P(f"    {b['code']}  Score={b['score']:.2f}  排名#{rank}  Price={b['price']:.2f}  仓位={b['pos_pct']*100:.1f}%")
if hold_list:
    P(f"\n  [持有]:")
    for h2 in hold_list:
        P(f"    {h2['code']} {h2['name']}  排名#{h2['rank']}")
if watch_list:
    P(f"\n  [观察] 可持有不加仓:")
    for w in watch_list:
        P(f"    {w['code']} {w['name']}  排名#{w['rank']}")

result = {
    'date': str(ld), 'factors': list(top_factors.keys()),
    'regime': latest_regime,
    'regime_position': regime_rule.get('position', 0.7),
    'top10': candidates,
    'sell': [s['code'] for s in sell_list],
    'buy': [b['code'] for b in buy_list],
    'hold': [h2['code'] for h2 in hold_list],
    'watch': [w['code'] for w in watch_list],
}
os.makedirs('reports', exist_ok=True)
with open('reports/today_top10_strategy.json', 'w', encoding='utf-8') as f:
    json.dump(result, f, ensure_ascii=False, indent=2)
P(f"\n  保存: reports/today_top10_strategy.json")

# ============================================================
# 生成可读文本报告
# ============================================================
board_map_disp = {'300': '创业板', '301': '创业板', '688': '科创板', '689': '科创板',
                  '000': '深主板', '001': '深主板', '002': '中小板', '003': '中小板'}
sector_boost = signal.get('sector_boost', {}) if 'signal' in dir() else {}
pos_ratio = signal.get('position_ratio', 0.7) if 'signal' in dir() else 0.7
regime = signal.get('regime', 'unknown') if 'signal' in dir() else 'unknown'
details = signal.get('details', {}) if 'signal' in dir() else {}

now_str = datetime.now().strftime('%Y-%m-%d %H:%M')
lines = []
lines.append('=' * 50)
lines.append(f'  操作建议 (P0 优化版)  |  {now_str}')
lines.append('=' * 50)
lines.append('')
lines.append(f'  市场状态: {latest_regime.upper()}')
lines.append(f'  建议仓位: {regime_rule.get("position", 0.7)*100:.0f}%')
lines.append(f'  操作建议: {regime_rule.get("action", "正常选股")}')
if details:
    lines.append(f'  涨跌比:   {details.get("breadth", "-")}')
    lines.append(f'  站上MA20: {details.get("above_ma20", "-")}%')
    lines.append(f'  涨停/跌停: {details.get("limit_up", 0)} / {details.get("limit_down", 0)}')
    lines.append(f'  情绪分:   {details.get("sentiment_score", "-")}/100')
lines.append('')

if sector_boost:
    lines.append('  板块加权:')
    for name, boost in sorted(sector_boost.items(), key=lambda x: -x[1]):
        tag = '↑强势' if boost > 1.1 else '↓弱势' if boost < 0.9 else '→中性'
        lines.append(f'    {name}  {tag}  x{boost:.1f}')
    lines.append('')

if sell_list:
    lines.append('[卖出] 排名过低:')
    for s2 in sell_list:
        lines.append(f'  {s2["code"]} {s2["name"]}  排名#{s2["rank"]}')
    lines.append('')

if buy_list:
    n_buy = min(len(buy_list), max(1, int(10 * pos_ratio)))
    lines.append(f'[买入] Top候选 (仓位{pos_ratio*100:.0f}%):')
    for b in buy_list[:n_buy]:
        rank = code_rank.get(b['code'], 9999)
        board = board_map_disp.get(b['code'][:3], '沪主板')
        lines.append(f'  {b["code"]}  {board}  Score={b["score"]:.2f}  Price={b["price"]:.2f}  仓位={b["pos_pct"]*100:.1f}%  排名#{rank}')
    lines.append('')

if hold_list:
    lines.append('[持有]:')
    for h2 in hold_list:
        lines.append(f'  {h2["code"]} {h2["name"]}  排名#{h2["rank"]}')
    lines.append('')

if watch_list:
    lines.append('[观察]:')
    for w in watch_list:
        lines.append(f'  {w["code"]} {w["name"]}  排名#{w["rank"]}')
    lines.append('')

lines.append('=' * 50)

report_text = '\n'.join(lines)
with open('reports/今日操作.txt', 'w', encoding='utf-8') as f:
    f.write(report_text)
P(f"  保存: reports/今日操作.txt")
P(report_text)













