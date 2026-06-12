# -*- coding: utf-8 -*-
"""
每日反馈闭环自动化
============================================================
P3 改进: 收盘后自动运行 IC 评估 + 更新权重 + 生成报告
============================================================
运行时间: 每日 15:30 (收盘后)
功能:
  1. 加载当日数据
  2. 计算所有因子的 IC
  3. 评估因子健康状态
  4. 更新 IC 历史记录
  5. 生成每日因子健康报告
  6. 输出次日建议权重
============================================================
"""
import sys, os, warnings, time, json
warnings.filterwarnings('ignore')
os.chdir('d:/claude/yinziwajue')
sys.path.insert(0, '.')
import pandas as pd, numpy as np
from datetime import datetime
from pathlib import Path

from data.loader import load_data
from factors.alpha_v2 import compute_all_factors
from factors.wq_alphas import compute_wq_alphas
from evaluation.ic_monitor import ICMonitor
from config import BUY_FACTORS, REPORTS_DIR

P = lambda *a, **kw: print(*a, **kw, flush=True)


def run_feedback_loop():
    """运行每日反馈闭环。"""
    P("=" * 70)
    P(f"  每日反馈闭环  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    P("=" * 70)

    # 1. 加载数据
    P("\n[1] 加载数据 ...")
    t0 = time.time()
    df = load_data(use_cache=False)
    df = df.replace([np.inf, -np.inf], np.nan)
    if 'returns' not in df.columns:
        df['returns'] = df.groupby('ts_code')['close'].pct_change()
    ld = df['trade_date'].max()
    P(f"  {df['ts_code'].nunique()} stocks, date: {ld} ({time.time()-t0:.1f}s)")

    # 2. 计算因子
    P("\n[2] 计算因子 ...")
    t0 = time.time()
    df = compute_all_factors(df)
    df = compute_wq_alphas(df)
    P(f"  Done ({time.time()-t0:.1f}s)")

    # 3. 添加 next_return (用于 IC 计算)
    df['next_return'] = df.groupby('ts_code')['returns'].shift(-1)

    # 4. 运行 IC 评估
    P("\n[3] IC 评估 ...")
    ic_monitor = ICMonitor()
    
    # 评估所有因子
    factor_names = list(BUY_FACTORS.keys())
    # 添加 WQ Alpha 因子
    wq_factors = [
        'wq_alpha2', 'wq_alpha22', 'wq_alpha42', 'wq_alpha44',
        'wq_alpha46', 'wq_alpha99'
    ]
    factor_names.extend(wq_factors)
    
    # 添加其他因子
    other_factors = [
        'amihud_20', 'vol_ratio', 'quality_score', 'turnover_ma_20'
    ]
    factor_names.extend(other_factors)
    
    # 去重
    factor_names = list(set(factor_names))
    
    report = ic_monitor.evaluate_all(df, factor_names)

    # 5. 获取调整后的权重
    P("\n[4] 权重调整建议 ...")
    adjusted_weights = ic_monitor.get_adjusted_weights(BUY_FACTORS, report)
    
    P(f"\n  {'因子':<20} {'原权重':>8} {'新权重':>8} {'变化':>8}")
    P(f"  {'-'*50}")
    for name, (direction, weight) in adjusted_weights.items():
        orig_weight = BUY_FACTORS.get(name, (None, 0))[1]
        change = weight - orig_weight
        change_str = f"{change:+.2f}" if abs(change) > 0.01 else "="
        P(f"  {name:<20} {orig_weight:>8.2f} {weight:>8.2f} {change_str:>8}")

    # 6. 生成每日报告
    P("\n[5] 生成报告 ...")
    os.makedirs(REPORTS_DIR, exist_ok=True)
    
    # IC 历史报告
    ic_history_file = REPORTS_DIR / "ic_history_report.json"
    ic_history = ic_monitor.get_history_df()
    if not ic_history.empty:
        ic_history.to_json(ic_history_file, orient='records', force_ascii=False, indent=2)
        P(f"  IC 历史报告: {ic_history_file}")

    # 因子健康报告
    health_report = {
        'date': str(ld),
        'total_factors': len(report),
        'keep': len(report[report['verdict'] == 'keep']),
        'reduce': len(report[report['verdict'] == 'reduce']),
        'eliminate': len(report[report['verdict'] == 'eliminate']),
        'top5_healthy': report[report['verdict'] == 'keep'].nlargest(5, 'score')[['factor', 'ic_mean_20d', 'score']].to_dict('records'),
        'adjusted_weights': {name: {'direction': d, 'weight': w} for name, (d, w) in adjusted_weights.items()},
    }
    
    health_file = REPORTS_DIR / "factor_health_report.json"
    with open(health_file, 'w', encoding='utf-8') as f:
        json.dump(health_report, f, ensure_ascii=False, indent=2)
    P(f"  因子健康报告: {health_file}")

    # 7. 输出摘要
    P(f"\n{'='*70}")
    P(f"  反馈闭环完成")
    P(f"{'='*70}")
    P(f"  日期: {ld}")
    P(f"  评估因子: {len(report)}")
    P(f"  健康因子: {health_report['keep']}")
    P(f"  降权因子: {health_report['reduce']}")
    P(f"  淘汰因子: {health_report['eliminate']}")
    P(f"  报告目录: {REPORTS_DIR}")
    P(f"{'='*70}")

    return health_report


if __name__ == "__main__":
    run_feedback_loop()
