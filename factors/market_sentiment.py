# -*- coding: utf-8 -*-
"""大盘情绪因子 - 从截面数据计算市场情绪"""
import pandas as pd
import numpy as np

def compute_market_factors(df):
    df = df.copy()
    g = df.groupby('ts_code')
    prefix = df['ts_code'].str[:3]
    limit_up = np.where(prefix.isin(['300', '301', '688', '689']), 0.195, 0.095)
    is_limit_up = df['returns'].values >= limit_up
    is_limit_down = df['returns'].values <= -limit_up
    ma20 = g['close'].transform(lambda s: s.rolling(20, min_periods=10).mean())
    above_ma20 = (df['close'] > ma20).astype(float)
    ret_5d = g['close'].transform(lambda s: s.pct_change(5))
    vol_ma20 = g['vol'].transform(lambda s: s.rolling(20, min_periods=10).mean())
    vol_ratio = df['vol'] / vol_ma20.replace(0, np.nan)

    daily = pd.DataFrame({
        'trade_date': df['trade_date'],
        'returns': df['returns'],
        'is_up': (df['returns'] > 0).astype(float),
        'is_down': (df['returns'] < 0).astype(float),
        'is_limit_up': is_limit_up.astype(float),
        'is_limit_down': is_limit_down.astype(float),
        'above_ma20': above_ma20,
        'ret_5d': ret_5d,
        'vol_ratio': vol_ratio,
    })
    market = daily.groupby('trade_date').agg(
        up_count=('is_up', 'sum'),
        down_count=('is_down', 'sum'),
        total_count=('returns', 'count'),
        limit_up_count=('is_limit_up', 'sum'),
        limit_down_count=('is_limit_down', 'sum'),
        pct_above_ma20=('above_ma20', 'mean'),
        mkt_ret_5d=('ret_5d', 'mean'),
        mkt_vol_ratio=('vol_ratio', 'mean'),
    ).reset_index()

    market['mkt_breadth'] = market['up_count'] / market['down_count'].replace(0, np.nan)
    market['mkt_limit_ratio'] = (market['limit_up_count'] - market['limit_down_count']) / market['total_count']
    market['mkt_volume_chg'] = market['mkt_vol_ratio']

    for col in ['mkt_breadth', 'mkt_limit_ratio', 'pct_above_ma20', 'mkt_volume_chg']:
        market[col] = market[col].rolling(5, min_periods=1).mean()

    market_cols = ['trade_date', 'mkt_breadth', 'pct_above_ma20', 'mkt_limit_ratio', 'mkt_ret_5d', 'mkt_volume_chg']
    df = df.merge(market[market_cols], on='trade_date', how='left')
    return df

MARKET_FACTOR_CONFIG = {
    'mkt_breadth':      {'direction': 'long',  'weight': 0.8, 'category': 'market'},
    'pct_above_ma20':   {'direction': 'long',  'weight': 0.7, 'category': 'market'},
    'mkt_limit_ratio':  {'direction': 'long',  'weight': 0.6, 'category': 'market'},
    'mkt_ret_5d':       {'direction': 'short', 'weight': 0.5, 'category': 'market'},
    'mkt_volume_chg':   {'direction': 'short', 'weight': 0.4, 'category': 'market'},
}
