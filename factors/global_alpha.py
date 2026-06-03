"""
Global Alpha — S&P 500 + A股多因子系统
============================================================
将 S&P 500 作为择时信号加入 A股因子系统。

核心逻辑:
  S&P 500 趋势向上 → A股满仓
  S&P 500 趋势向下 → A股减仓/空仓

S&P 500 因子:
  sp500_mom_20:  20日动量 (全球风险偏好)
  sp500_mom_60:  60日动量 (中期趋势)
  sp500_trend:   趋势信号 (MA20 > MA60 = 1, 否则 = -1)
  sp500_vol_20:  20日波动率 (全球恐慌指标)
============================================================
"""
import pandas as pd
import numpy as np
from pathlib import Path


def get_sp500_data(data_dir="d:/claude/yinziwajue/data/raw"):
    """加载 S&P 500 数据"""
    sp500_path = Path(data_dir) / "sp500.parquet"
    if sp500_path.exists():
        return pd.read_parquet(sp500_path)
    return None


def compute_sp500_factors(df, sp500_df=None):
    """
    计算 S&P 500 相关因子, 添加到 A股 DataFrame。
    
    如果没有 S&P 500 数据, 使用A股等权市场收益作为代理。
    """
    df = df.copy()
    
    if sp500_df is not None:
        # 使用真实 S&P 500 数据
        sp500 = sp500_df.sort_values('date').copy()
        sp500 = sp500.rename(columns={'date': 'trade_date'})
        sp500['trade_date'] = pd.to_datetime(sp500['trade_date'])
        
        sp500['sp500_ret'] = sp500['close'].pct_change()
        sp500['sp500_mom_20'] = sp500['close'].pct_change(20)
        sp500['sp500_mom_60'] = sp500['close'].pct_change(60)
        sp500['sp500_ma20'] = sp500['close'].rolling(20).mean()
        sp500['sp500_ma60'] = sp500['close'].rolling(60).mean()
        sp500['sp500_trend'] = np.where(sp500['sp500_ma20'] > sp500['sp500_ma60'], 1, -1)
        sp500['sp500_vol_20'] = sp500['sp500_ret'].rolling(20).std()
        
        # 合并到A股数据 (按日期)
        sp500_factors = sp500[['trade_date', 'sp500_mom_20', 'sp500_mom_60', 'sp500_trend', 'sp500_vol_20']].copy()
        df = df.merge(sp500_factors, on='trade_date', how='left')
        
        # 前向填充 (S&P 500 交易日可能与A股不同)
        for col in ['sp500_mom_20', 'sp500_mom_60', 'sp500_trend', 'sp500_vol_20']:
            df[col] = df.groupby('ts_code')[col].ffill()
    else:
        # 使用A股等权市场收益作为代理
        print("  [WARN] No S&P 500 data, using A-share market as proxy")
        mkt_daily = df.groupby('trade_date')['returns'].mean().reset_index()
        mkt_daily.columns = ['trade_date', 'mkt_ret']
        mkt_daily['sp500_mom_20'] = mkt_daily['mkt_ret'].rolling(20).sum()
        mkt_daily['sp500_mom_60'] = mkt_daily['mkt_ret'].rolling(60).sum()
        mkt_daily['sp500_vol_20'] = mkt_daily['mkt_ret'].rolling(20).std()
        
        mkt_daily['mkt_cumret'] = (1 + mkt_daily['mkt_ret']).cumprod()
        mkt_daily['sp500_ma20'] = mkt_daily['mkt_cumret'].rolling(20).mean()
        mkt_daily['sp500_ma60'] = mkt_daily['mkt_cumret'].rolling(60).mean()
        mkt_daily['sp500_trend'] = np.where(mkt_daily['sp500_ma20'] > mkt_daily['sp500_ma60'], 1, -1)
        
        sp500_factors = mkt_daily[['trade_date', 'sp500_mom_20', 'sp500_mom_60', 'sp500_trend', 'sp500_vol_20']].copy()
        df = df.merge(sp500_factors, on='trade_date', how='left')
    
    return df


# S&P 500 因子配置
SP500_FACTOR_CONFIG = {
    'sp500_mom_20':  {'direction': 'long',  'weight': 0.8, 'category': 'global'},
    'sp500_mom_60':  {'direction': 'long',  'weight': 0.6, 'category': 'global'},
    'sp500_trend':   {'direction': 'long',  'weight': 1.0, 'category': 'global'},
    'sp500_vol_20':  {'direction': 'short', 'weight': 0.7, 'category': 'global'},
}
