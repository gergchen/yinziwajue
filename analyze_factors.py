import sys, json
sys.path.insert(0, r'd:\claude\yinziwajue')
sys.stdout.reconfigure(encoding='utf-8')

import pandas as pd
from pathlib import Path

print("=" * 60)
print("  因子选股分析")
print("=" * 60)

# 1. 读取信号数据
print("\n[1] 信号数据")
signal_file = Path("reports/latest_signal.json")
if signal_file.exists():
    signal = json.loads(signal_file.read_text(encoding='utf-8'))
    print(f"  信号日期: {signal.get('date')}")
    print(f"  市场状态: {signal.get('regime_cn')}")
    print(f"  Top5:")
    for s in signal.get("top_stocks", [])[:5]:
        print(f"    {s['code']} {s.get('name', '')}: 评分={s['score']:.2f}, 排名={s['rank']}")
else:
    print("  无信号文件")

# 2. 读取交易日志（看买入原因）
print("\n[2] 买入原因")
acct_file = Path("paper_account.json")
if acct_file.exists():
    acct = json.loads(acct_file.read_text(encoding='utf-8'))
    trades = acct.get("trades", [])
    
    # 找到300831和301528的买入记录
    for code in ['300831', '301528']:
        buy_trades = [t for t in trades if t.get('code') == code and t.get('action') == 'BUY']
        if buy_trades:
            latest_buy = buy_trades[-1]
            print(f"\n  {code} 买入记录:")
            print(f"    时间: {latest_buy.get('time')}")
            print(f"    价格: {latest_buy.get('price')}")
            print(f"    评分: {latest_buy.get('score', 'N/A')}")
            print(f"    原因: {latest_buy.get('reason', 'N/A')}")

# 3. 分析因子得分
print("\n[3] 因子得分分析")
cache_file = Path("data/cache/daily_full_factors.parquet")
if cache_file.exists():
    df = pd.read_parquet(cache_file)
    df["code"] = df["ts_code"].str.split(".").str[0]
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    
    # 获取最新日期的因子数据
    latest_date = df["trade_date"].max()
    latest_data = df[df["trade_date"] == latest_date]
    
    for code in ['300831', '301528']:
        stock_data = latest_data[latest_data["code"] == code]
        if not stock_data.empty:
            row = stock_data.iloc[0]
            print(f"\n  {code} 因子得分 ({latest_date.date()}):")
            
            # 读取买入因子配置
            from config import BUY_FACTORS
            
            # 显示各因子值
            factor_scores = []
            for factor_name, (direction, weight) in BUY_FACTORS.items():
                if factor_name in row.index:
                    value = row[factor_name]
                    if not pd.isna(value):
                        # 根据方向计算贡献
                        if direction == 'long':
                            contribution = value * weight
                        else:  # short
                            contribution = -value * weight
                        factor_scores.append((factor_name, value, direction, weight, contribution))
            
            # 按贡献排序
            factor_scores.sort(key=lambda x: abs(x[4]), reverse=True)
            
            print(f"    {'因子':<20} {'值':<10} {'方向':<8} {'权重':<8} {'贡献':<10}")
            print(f"    {'-'*56}")
            for name, value, direction, weight, contribution in factor_scores[:10]:
                print(f"    {name:<20} {value:<10.4f} {direction:<8} {weight:<8} {contribution:<10.4f}")
        else:
            print(f"\n  {code}: 无因子数据")

# 4. 与全市场对比
print("\n[4] 与全市场对比")
if cache_file.exists():
    for code in ['300831', '301528']:
        stock_data = latest_data[latest_data["code"] == code]
        if not stock_data.empty:
            row = stock_data.iloc[0]
            print(f"\n  {code} 因子排名:")
            
            for factor_name in ['overnight_ret', 'close_position', 'intraday_mom', 'rev_1', 'volume_shock']:
                if factor_name in row.index:
                    value = row[factor_name]
                    if not pd.isna(value):
                        # 计算排名
                        factor_col = latest_data[factor_name].dropna()
                        rank = (factor_col < value).sum()
                        total = len(factor_col)
                        percentile = rank / total * 100
                        print(f"    {factor_name:<20}: {value:.4f} (排名 {rank}/{total}, {percentile:.1f}%)")

print(f"\n{'='*60}")
