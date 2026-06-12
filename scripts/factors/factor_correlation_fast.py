#!/usr/bin/env python3
"""Fast Factor Correlation Analyzer (uses cached data)
=====================================================
Usage:
    python factor_correlation_fast.py              # quick report
    python factor_correlation_fast.py --threshold 0.7
"""
import sys, json
from pathlib import Path
import pandas as pd
import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path(__file__).parent))

def main():
    print("=" * 60)
    print("  因子相关性分析 (快速版)")
    print("=" * 60)
    
    # Load cached factor data
    cache_file = Path("data/cache/daily_full_factors.parquet")
    if not cache_file.exists():
        print("[ERROR] 因子缓存文件不存在，请先运行因子扫描")
        return
    
    print("\n[1] 加载因子缓存...")
    df = pd.read_parquet(cache_file)
    print(f"  数据形状: {df.shape}")
    print(f"  日期范围: {df['trade_date'].min()} ~ {df['trade_date'].max()}")
    
    # Get factor columns (exclude non-factor columns)
    non_factor_cols = ['ts_code', 'trade_date', 'open', 'high', 'low', 'close', 
                       'pre_close', 'change', 'pct_chg', 'vol', 'amount', 
                       'adj_factor', 'name', 'code']
    factor_cols = [c for c in df.columns if c not in non_factor_cols and df[c].dtype in ['float64', 'int64']]
    print(f"  因子数量: {len(factor_cols)}")
    
    # Use latest date for correlation
    print("\n[2] 计算相关性矩阵...")
    latest_date = df['trade_date'].max()
    latest = df[df['trade_date'] == latest_date][factor_cols].dropna(axis=1, how='all')
    
    # Drop constant columns
    latest = latest.loc[:, latest.nunique() > 1]
    
    # Compute correlation
    corr = latest.corr(method='spearman')
    print(f"  相关性矩阵: {corr.shape}")
    
    # Find high-correlation pairs
    threshold = 0.7
    print(f"\n[3] 高相关因子对 (|r| > {threshold}):")
    print("-" * 60)
    
    high_corr = []
    cols = corr.columns.tolist()
    for i in range(len(cols)):
        for j in range(i+1, len(cols)):
            c = corr.iloc[i, j]
            if abs(c) > threshold:
                high_corr.append((cols[i], cols[j], c))
    
    high_corr.sort(key=lambda x: abs(x[2]), reverse=True)
    
    if high_corr:
        print(f"{'因子1':<20} {'因子2':<20} {'相关系数':>10}")
        print("-" * 50)
        for f1, f2, c in high_corr[:20]:
            print(f"{f1:<20} {f2:<20} {c:>10.4f}")
        
        print(f"\n共发现 {len(high_corr)} 对高相关因子")
        
        # Suggest which to drop
        print("\n[4] 建议保留的因子:")
        print("-" * 60)
        
        # Simple heuristic: keep the one with higher average correlation
        keep = set(cols)
        for f1, f2, c in high_corr:
            if f1 in keep and f2 in keep:
                # Drop the one with higher average correlation to others
                avg1 = abs(corr[f1]).mean()
                avg2 = abs(corr[f2]).mean()
                drop = f1 if avg1 > avg2 else f2
                keep.discard(drop)
        
        print(f"  建议保留 {len(keep)} 个因子")
        print(f"  建议因子: {', '.join(sorted(keep)[:15])}...")
    else:
        print("  未发现高相关因子对")
    
    # Save correlation matrix
    output_file = Path("reports/factor_correlation.csv")
    output_file.parent.mkdir(exist_ok=True)
    corr.to_csv(output_file)
    print(f"\n[5] 相关性矩阵已保存: {output_file}")
    
    print("\n" + "=" * 60)
    print("  分析完成!")
    print("=" * 60)

if __name__ == "__main__":
    main()
