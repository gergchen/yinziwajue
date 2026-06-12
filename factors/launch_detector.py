# -*- coding: utf-8 -*-
"""
Launch Detector - Washout Complete + Ready to Launch
"""
import pandas as pd
import numpy as np


def compute_launch_factors(df):
    df = df.copy()
    g = df.groupby('ts_code')

    # === 1. Volume-Price Structure ===
    vol_ma5 = g['vol'].transform(lambda s: s.rolling(5, min_periods=3).mean())
    vol_ma20 = g['vol'].transform(lambda s: s.rolling(20, min_periods=10).mean())

    df['vp_squeeze'] = vol_ma5 / vol_ma20.replace(0, np.nan)
    df['vp_breakout'] = df['vol'] / vol_ma20.replace(0, np.nan)
    below_avg = (df['vol'] < vol_ma20).astype(int)
    df['vp_low_days'] = below_avg.groupby(df['ts_code']).transform(
        lambda s: s.rolling(10, min_periods=5).sum()
    )

    # === 2. Technical Pattern ===
    prev_close = g['close'].shift(1)
    tr = pd.concat([
        df['high'] - df['low'],
        (df['high'] - prev_close).abs(),
        (df['low'] - prev_close).abs(),
    ], axis=1).max(axis=1)
    atr5 = tr.groupby(df['ts_code']).transform(lambda s: s.rolling(5, min_periods=3).mean())
    atr20 = tr.groupby(df['ts_code']).transform(lambda s: s.rolling(20, min_periods=10).mean())
    df['tp_atr_squeeze'] = atr5 / atr20.replace(0, np.nan)

    ma20 = g['close'].transform(lambda s: s.rolling(20, min_periods=10).mean())
    std20 = g['close'].transform(lambda s: s.rolling(20, min_periods=10).std())
    df['tp_boll_width'] = (4 * std20) / ma20.replace(0, np.nan)

    ma5 = g['close'].transform(lambda s: s.rolling(5, min_periods=3).mean())
    ma10 = g['close'].transform(lambda s: s.rolling(10, min_periods=5).mean())
    ma60 = g['close'].transform(lambda s: s.rolling(60, min_periods=30).mean())
    df['tp_ma_align'] = (
        (ma5 > ma10).astype(float) +
        (ma10 > ma20).astype(float) +
        (ma20 > ma60).astype(float) +
        (df['close'] > ma5).astype(float)
    ) / 4

    ema12 = g['close'].transform(lambda s: s.ewm(span=12, min_periods=6).mean())
    ema26 = g['close'].transform(lambda s: s.ewm(span=26, min_periods=13).mean())
    dif = ema12 - ema26
    dea = dif.groupby(df['ts_code']).transform(lambda s: s.ewm(span=9, min_periods=5).mean())
    macd_hist = (dif - dea) * 2
    df['tp_macd_turn'] = ((macd_hist > 0) & (macd_hist.groupby(df['ts_code']).shift(1) <= 0)).astype(int)

    low60 = g['low'].transform(lambda s: s.rolling(60, min_periods=30).min())
    df['tp_near_support'] = df['close'] / low60.replace(0, np.nan)

    # === 3. Money Flow ===
    obv_sign = np.where(df['returns'] > 0, 1, np.where(df['returns'] < 0, -1, 0))
    obv_vol = df['vol'].values * obv_sign
    df['_obv'] = pd.Series(obv_vol, index=df.index).groupby(df['ts_code']).cumsum()
    obv_ma20 = df['_obv'].groupby(df['ts_code']).transform(lambda s: s.rolling(20, min_periods=10).mean())
    df['mf_obv_slope'] = (df['_obv'] - obv_ma20) / obv_ma20.abs().replace(0, np.nan)

    day_range = (df['high'] - df['low']).replace(0, np.nan)
    close_pos = (df['close'] - df['low']) / day_range
    df['mf_close_ma'] = close_pos.groupby(df['ts_code']).transform(lambda s: s.rolling(5, min_periods=3).mean())

    # === 4. Sector ===
    df['_board'] = df['ts_code'].str[:3].apply(
        lambda x: 'gem' if x in ['300','301'] else
                  'star' if x in ['688','689'] else
                  'sme' if x in ['002','003'] else
                  'main_sz' if x in ['000','001'] else
                  'main_sh' if str(x).startswith('60') else 'other'
    )
    board_daily = df.groupby(['trade_date', '_board'])['returns'].mean().reset_index()
    board_daily.columns = ['trade_date', '_board', 'board_ret_1d']
    board_daily['board_ret_5d'] = board_daily.groupby('_board')['board_ret_1d'].transform(
        lambda s: s.rolling(5, min_periods=3).mean()
    )
    df = df.merge(board_daily, on=['trade_date', '_board'], how='left')
    df['sector_alpha'] = df['returns'] - df['board_ret_1d']

    # === 5. Structural Alpha ===
    body = (df['close'] - df['open']).abs().replace(0, np.nan)
    lower_shadow = pd.concat([df['open'], df['close']], axis=1).min(axis=1) - df['low']
    df['sa_lower_shadow'] = lower_shadow / body

    low20 = g['close'].transform(lambda s: s.rolling(20, min_periods=10).min())
    df['sa_recovery'] = (df['close'] - low20) / low20.replace(0, np.nan)

    df.drop(['_board', '_obv'], axis=1, inplace=True, errors='ignore')
    return df


LAUNCH_FACTOR_CONFIG = {
    'vp_squeeze':       {'direction': 'short', 'weight': 1.0, 'category': 'vol_price', 'label': 'vol_squeeze'},
    'vp_breakout':      {'direction': 'long',  'weight': 0.8, 'category': 'vol_price', 'label': 'vol_breakout'},
    'vp_low_days':      {'direction': 'long',  'weight': 0.6, 'category': 'vol_price', 'label': 'low_vol_days'},
    'tp_atr_squeeze':   {'direction': 'short', 'weight': 0.9, 'category': 'technical', 'label': 'atr_squeeze'},
    'tp_boll_width':    {'direction': 'short', 'weight': 0.8, 'category': 'technical', 'label': 'boll_narrow'},
    'tp_ma_align':      {'direction': 'long',  'weight': 0.7, 'category': 'technical', 'label': 'ma_bullish'},
    'tp_macd_turn':     {'direction': 'long',  'weight': 0.6, 'category': 'technical', 'label': 'macd_turn'},
    'tp_near_support':  {'direction': 'short', 'weight': 0.5, 'category': 'technical', 'label': 'near_support'},
    'mf_obv_slope':     {'direction': 'long',  'weight': 0.8, 'category': 'money_flow', 'label': 'obv_accum'},
    'mf_close_ma':      {'direction': 'long',  'weight': 0.6, 'category': 'money_flow', 'label': 'close_strong'},
    'board_ret_5d':     {'direction': 'long',  'weight': 0.5, 'category': 'sector', 'label': 'sector_mom'},
    'sector_alpha':     {'direction': 'long',  'weight': 0.4, 'category': 'sector', 'label': 'stock_alpha'},
    'sa_lower_shadow':  {'direction': 'long',  'weight': 0.6, 'category': 'alpha', 'label': 'lower_shadow'},
    'sa_recovery':      {'direction': 'long',  'weight': 0.5, 'category': 'alpha', 'label': 'recovery'},
}
