# -*- coding: utf-8 -*-
"""板块因子 - 从日线数据计算板块动量"""
import pandas as pd
import numpy as np

def _classify_board(code):
    prefix = str(code)[:3]
    if prefix.startswith('60'): return 'main_sh'
    elif prefix.startswith('000') or prefix.startswith('001'): return 'main_sz'
    elif prefix.startswith('002') or prefix.startswith('003'): return 'sme'
    elif prefix.startswith('300') or prefix.startswith('301'): return 'gem'
    elif prefix.startswith('688') or prefix.startswith('689'): return 'star'
    else: return 'other'

def compute_sector_factors(df):
    df = df.copy()
    df['_board'] = df['ts_code'].apply(_classify_board)
    board_daily = df.groupby(['trade_date', '_board']).agg(
        board_ret=('returns', 'mean'),
        board_vol=('vol', 'sum'),
    ).reset_index()

    for d in [5, 20]:
        board_daily[f'sector_mom_{d}'] = board_daily.groupby('_board')['board_ret'].transform(
            lambda s, dd=d: s.rolling(dd, min_periods=max(dd // 2, 2)).mean()
        )

    board_daily['_vol_ma20'] = board_daily.groupby('_board')['board_vol'].transform(
        lambda s: s.rolling(20, min_periods=10).mean()
    )
    board_daily['_vol_ma5'] = board_daily.groupby('_board')['board_vol'].transform(
        lambda s: s.rolling(5, min_periods=3).mean()
    )
    board_daily['sector_vol_chg'] = board_daily['_vol_ma5'] / board_daily['_vol_ma20'].replace(0, np.nan)

    # 板块排名
    board_daily['sector_rank'] = board_daily.groupby('trade_date')['sector_mom_20'].rank(pct=True)

    merge_cols = ['trade_date', '_board', 'sector_mom_5', 'sector_mom_20', 'sector_vol_chg', 'sector_rank']
    df = df.merge(board_daily[merge_cols], on=['trade_date', '_board'], how='left')
    df.drop('_board', axis=1, inplace=True)
    return df

SECTOR_FACTOR_CONFIG = {
    'sector_mom_5':   {'direction': 'short', 'weight': 0.7, 'category': 'sector'},
    'sector_mom_20':  {'direction': 'short', 'weight': 0.6, 'category': 'sector'},
    'sector_vol_chg': {'direction': 'short', 'weight': 0.5, 'category': 'sector'},
    'sector_rank':    {'direction': 'short', 'weight': 0.5, 'category': 'sector'},
}
