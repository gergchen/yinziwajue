"""
WorldQuant 101 Alphas - A股适用因子实现 (V2)
"""
import pandas as pd
import numpy as np

def _ts_rank(s, d):
    return s.rolling(d, min_periods=max(d // 2, 2)).rank(pct=True)

def compute_wq_alphas(df):
    df = df.copy()
    g = df.groupby('ts_code')

    df['vwap'] = df['amount'] / df['vol'].replace(0, np.nan)
    for d in [5, 10, 15, 20, 30, 60]:
        df[f'adv{d}'] = g['amount'].transform(lambda s, dd=d: s.rolling(dd, max(dd//2, 2)).mean())

    # Alpha#2
    _g = df.groupby('ts_code')
    df['wq_alpha2'] = -1 * _g.apply(lambda x: x['open'].rolling(10, min_periods=6).corr(x['vol']), include_groups=False).reset_index(level=0, drop=True)

    # Alpha#6
    _g = df.groupby('ts_code')
    df['wq_alpha6'] = -1 * _g.apply(lambda x: x['open'].rolling(6, min_periods=4).corr(x['close']), include_groups=False).reset_index(level=0, drop=True)

    # Alpha#8
    _g = df.groupby('ts_code')
    df['_od'] = _g.apply(lambda x: (x['open'] - x['close']).shift(1), include_groups=False).reset_index(level=0, drop=True)
    df['wq_alpha8'] = -1 * df.groupby('trade_date')['_od'].rank(pct=True)
    df.drop('_od', axis=1, inplace=True)

    # Alpha#12
    df['wq_alpha12'] = np.sign(g['vol'].diff(1)) * (-1 * g['close'].diff(1))

    # Alpha#22
    _g = df.groupby('ts_code')
    df['_hvc'] = _g.apply(lambda x: x['high'].rolling(5, min_periods=3).corr(x['vol']), include_groups=False).reset_index(level=0, drop=True)
    df['_hvcd'] = df.groupby('ts_code')['_hvc'].transform(lambda s: s.diff(5))
    df['_cs20'] = df.groupby('ts_code')['close'].transform(lambda s: s.rolling(20, min_periods=10).std())
    df['_csr'] = df.groupby('trade_date')['_cs20'].rank(pct=True)
    df['wq_alpha22'] = -1 * df['_hvcd'] * df['_csr']
    df.drop(['_hvc', '_hvcd', '_cs20', '_csr'], axis=1, inplace=True)

    # Alpha#24
    dc5 = df.groupby('ts_code')['close'].transform(lambda s: s.pct_change(5))
    df['wq_alpha24'] = np.where(dc5 < 0, -1, 1) * dc5 * dc5

    # Alpha#33
    df['_ocr'] = -1 + (df['open'] / df['close'].replace(0, np.nan))
    df['wq_alpha33'] = df.groupby('trade_date')['_ocr'].rank(pct=True)
    df.drop('_ocr', axis=1, inplace=True)

    # Alpha#38
    df['_cr10'] = df.groupby('ts_code')['close'].transform(lambda s: s.rolling(10, min_periods=5).rank(pct=True))
    df['_cor'] = df['close'] / df['open'].replace(0, np.nan)
    df['wq_alpha38'] = -1 * df.groupby('trade_date')['_cr10'].rank(pct=True) * df.groupby('trade_date')['_cor'].rank(pct=True)
    df.drop(['_cr10', '_cor'], axis=1, inplace=True)

    # Alpha#41
    df['wq_alpha41'] = (np.sqrt(df['high'] * df['low']) - df['vwap']) / df['vwap'].replace(0, np.nan)

    # Alpha#42
    df['_r42'] = (df['vwap'] - df['close']) / (df['vwap'] + df['close']).replace(0, np.nan)
    df['wq_alpha42'] = df.groupby('trade_date')['_r42'].rank(pct=True)
    df.drop('_r42', axis=1, inplace=True)

    # Alpha#43
    df['_adv20'] = df.groupby('ts_code')['amount'].transform(lambda s: s.rolling(20, min_periods=10).mean())
    df['_vr'] = df['vol'] / df['_adv20'].replace(0, np.nan)
    df['_vr5'] = df.groupby('ts_code')['_vr'].transform(lambda s: s.rolling(5, min_periods=3).rank(pct=True))
    df['_dc5'] = df.groupby('ts_code')['close'].transform(lambda s: s.diff(5))
    df['wq_alpha43'] = df['_vr5'] * (-1) * df['_dc5']
    df.drop(['_adv20', '_vr', '_vr5', '_dc5'], axis=1, inplace=True)

    # Alpha#44
    df['_vrr'] = df.groupby('trade_date')['vol'].rank(pct=True)
    _g = df.groupby('ts_code')
    df['wq_alpha44'] = -1 * _g.apply(lambda x: x['high'].rolling(5, min_periods=3).corr(x['_vrr']), include_groups=False).reset_index(level=0, drop=True)
    df.drop('_vrr', axis=1, inplace=True)

    # Alpha#46
    dc1 = df.groupby('ts_code')['close'].transform(lambda s: s.pct_change(1))
    df['wq_alpha46'] = np.sign(dc1) * dc1

    # Alpha#53
    df['_cp'] = (df['close'] - df['low']) / (df['high'] - df['low']).replace(0, np.nan)
    df['wq_alpha53'] = -1 * df.groupby('ts_code')['_cp'].transform(lambda s: s.diff(9))
    df.drop('_cp', axis=1, inplace=True)

    # Alpha#54
    df['wq_alpha54'] = -1 * ((df['low'] - df['close']) * (df['open'] ** 5)) / ((df['low'] - df['high']).replace(0, np.nan) * (df['close'] ** 5))

    # Alpha#55 [FIXED]
    df['_l12'] = df.groupby('ts_code')['low'].transform(lambda s: s.rolling(12, min_periods=6).min())
    df['_h12'] = df.groupby('ts_code')['high'].transform(lambda s: s.rolling(12, min_periods=6).max())
    pp = (df['close'] - df['_l12']) / (df['_h12'] - df['_l12']).replace(0, np.nan)
    df.drop(['_l12', '_h12'], axis=1, inplace=True)
    df['_ppr'] = pp.rank(pct=True)
    df['_vrr2'] = df.groupby('trade_date')['vol'].rank(pct=True)
    _g = df.groupby('ts_code')
    df['wq_alpha55'] = -1 * _g.apply(lambda x: x['_ppr'].rolling(6, min_periods=4).corr(x['_vrr2']), include_groups=False).reset_index(level=0, drop=True)
    df.drop(['_ppr', '_vrr2'], axis=1, inplace=True)

    # Alpha#57
    df['_dsh'] = df.groupby('ts_code')['close'].transform(lambda s: s.rolling(30, min_periods=15).apply(lambda x: len(x)-1-np.argmax(x), raw=True))
    df['_dw'] = 1.0 / (df['_dsh'] + 1.0)
    df['wq_alpha57'] = -1 * (df['close'] / df['vwap'].replace(0, np.nan) - 1) * df['_dw']
    df.drop(['_dsh', '_dw'], axis=1, inplace=True)

    # Alpha#94
    df['_vm11'] = df.groupby('ts_code')['vwap'].transform(lambda s: s.rolling(11, min_periods=6).min())
    df['_vd'] = df['vwap'] - df['_vm11']
    df['wq_alpha94'] = -1 * df.groupby('trade_date')['_vd'].rank(pct=True)
    df.drop(['_vm11', '_vd'], axis=1, inplace=True)

    # Alpha#99
    df['_hlm'] = (df['high'] + df['low']) / 2
    df['_hls'] = df.groupby('ts_code')['_hlm'].transform(lambda s: s.rolling(20, min_periods=10).sum())
    df['_adv60'] = df.groupby('ts_code')['amount'].transform(lambda s: s.rolling(60, min_periods=30).mean())
    df['_as20'] = df.groupby('ts_code')['_adv60'].transform(lambda s: s.rolling(20, min_periods=10).sum())
    _g = df.groupby('ts_code')
    df['_hac'] = _g.apply(lambda x: x['_hls'].rolling(8, min_periods=4).corr(x['_as20']), include_groups=False).reset_index(level=0, drop=True)
    df['wq_alpha99'] = -1 * df.groupby('trade_date')['_hac'].rank(pct=True)
    df.drop(['_hlm', '_hls', '_adv60', '_as20', '_hac'], axis=1, inplace=True)

    # Alpha#101
    df['wq_alpha101'] = (df['close'] - df['open']) / ((df['high'] - df['low']) + 0.001)

    # cleanup
    adv_cols = [c for c in df.columns if c.startswith('adv')]
    df.drop(adv_cols + ['vwap'], axis=1, inplace=True, errors='ignore')

    return df


WQ_ALPHA_CONFIG = {
    'wq_alpha2':   {'direction': 'long',  'weight': 0.6, 'category': 'wq_volume'},
    'wq_alpha6':   {'direction': 'long',  'weight': 0.6, 'category': 'wq_correlation'},
    'wq_alpha8':   {'direction': 'long',  'weight': 0.7, 'category': 'wq_reversal'},
    'wq_alpha12':  {'direction': 'long',  'weight': 0.8, 'category': 'wq_volume'},
    'wq_alpha22':  {'direction': 'long',  'weight': 0.5, 'category': 'wq_volume'},
    'wq_alpha24':  {'direction': 'short', 'weight': 0.6, 'category': 'wq_momentum'},
    'wq_alpha33':  {'direction': 'long',  'weight': 0.7, 'category': 'wq_reversal'},
    'wq_alpha38':  {'direction': 'long',  'weight': 0.6, 'category': 'wq_pattern'},
    'wq_alpha41':  {'direction': 'long',  'weight': 0.7, 'category': 'wq_price'},
    'wq_alpha42':  {'direction': 'long',  'weight': 0.7, 'category': 'wq_price'},
    'wq_alpha43':  {'direction': 'long',  'weight': 0.7, 'category': 'wq_volume'},
    'wq_alpha44':  {'direction': 'long',  'weight': 0.6, 'category': 'wq_volume'},
    'wq_alpha46':  {'direction': 'short', 'weight': 0.5, 'category': 'wq_momentum'},
    'wq_alpha53':  {'direction': 'long',  'weight': 0.7, 'category': 'wq_pattern'},
    'wq_alpha54':  {'direction': 'long',  'weight': 0.6, 'category': 'wq_pattern'},
    'wq_alpha55':  {'direction': 'long',  'weight': 0.7, 'category': 'wq_volume'},
    'wq_alpha57':  {'direction': 'long',  'weight': 0.7, 'category': 'wq_price'},
    'wq_alpha94':  {'direction': 'long',  'weight': 0.6, 'category': 'wq_price'},
    'wq_alpha99':  {'direction': 'long',  'weight': 0.5, 'category': 'wq_volume'},
    'wq_alpha101': {'direction': 'long',  'weight': 0.8, 'category': 'wq_intraday'},
}
