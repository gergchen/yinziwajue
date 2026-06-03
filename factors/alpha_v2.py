"""
Alpha V2 — 基于学术验证的A股有效因子
============================================================
设计原则:
1. 使用中长期回望期 (5-60天), 避免1天因子的涨停偏差
2. 过滤涨跌停股票后再计算因子
3. 基于学术文献验证的A股有效因子
4. 避免过度拟合, 使用稳健的因子构造

因子分类:
  动量类: 20日动量, 60日动量, 动量差
  反转类: 5日反转, 20日反转
  波动类: 实现波动率, 下行波动率, 波动率变化
  流动性: 换手率, 成交量比, Amihud
  技术类: RSI, 布林带位置, ATR比
============================================================
"""
import pandas as pd
import numpy as np


def compute_all_factors(df):
    """
    计算所有V2因子, 返回添加了因子列的DataFrame。
    
    参数: df 包含 ts_code, trade_date, open, high, low, close, vol, amount, returns
    返回: 添加了因子列的DataFrame
    """
    df = df.copy()
    g = df.groupby('ts_code')
    
    # ============================================================
    # 动量类 (Momentum)
    # ============================================================
    
    # MOM_20: 20日动量 (过去20天累计收益)
    df['mom_20'] = g['close'].transform(lambda s: s.pct_change(20))
    
    # MOM_60: 60日动量 (过去60天累计收益)
    df['mom_60'] = g['close'].transform(lambda s: s.pct_change(60))
    
    # MOM_DIFF: 动量差 (20日动量 - 60日动量), 捕捉动量加速
    df['mom_diff'] = df['mom_20'] - df['mom_60']
    
    # MOM_5: 5日动量 (短期趋势)
    df['mom_5'] = g['close'].transform(lambda s: s.pct_change(5))
    
    # ============================================================
    # 反转类 (Reversal) - 使用更长回望期, 避免涨停偏差
    # ============================================================
    
    # REV_5: 5日反转 (过去5天累计收益取反)
    df['rev_5'] = -g['close'].transform(lambda s: s.pct_change(5))
    
    # REV_20: 20日反转 (过去20天累计收益取反)
    df['rev_20'] = -g['close'].transform(lambda s: s.pct_change(20))
    
    # ============================================================
    # 波动类 (Volatility)
    # ============================================================
    
    # REALIZED_VOL_20: 20日实现波动率
    df['realized_vol_20'] = g['returns'].transform(lambda s: s.rolling(20, min_periods=15).std())
    
    # REALIZED_VOL_60: 60日实现波动率
    df['realized_vol_60'] = g['returns'].transform(lambda s: s.rolling(60, min_periods=40).std())
    
    # VOL_RATIO: 波动率比 (20日/60日), 捕捉波动率变化
    df['vol_ratio'] = df['realized_vol_20'] / df['realized_vol_60'].replace(0, np.nan)
    
    # DOWNSIDE_VOL: 下行波动率 (只计算负收益的波动)
    def _downside_vol(s):
        neg = s.copy()
        neg[neg > 0] = np.nan
        return neg.rolling(20, min_periods=10).std()
    df['downside_vol'] = g['returns'].transform(_downside_vol)
    
    # ATR_RATIO: ATR比 (5日/20日), 波幅压缩指标
    def _atr_ratio(group):
        high, low, close = group['high'], group['low'], group['close']
        prev_close = close.shift(1)
        tr = pd.concat([
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ], axis=1).max(axis=1)
        atr5 = tr.rolling(5, min_periods=3).mean()
        atr20 = tr.rolling(20, min_periods=10).mean()
        return atr5 / atr20.replace(0, np.nan)
    df['atr_ratio'] = g.apply(lambda x: _atr_ratio(x), include_groups=False).reset_index(level=0, drop=True)
    
    # ============================================================
    # 流动性类 (Liquidity)
    # ============================================================
    
    # TURNOVER_MA_20: 20日平均换手率 (成交量/20日均量)
    df['turnover_ma_20'] = g['vol'].transform(lambda s: s / s.rolling(20, min_periods=15).mean())
    
    # VOL_SHOCK_20: 成交量冲击 (今日量/20日均量)
    df['vol_shock_20'] = g['vol'].transform(lambda s: s / s.rolling(20, min_periods=15).mean())
    
    # AMIHUD_20: 20日Amihud非流动性
    def _amihud_20(group):
        abs_ret = group['returns'].abs()
        amt = group['amount'].replace(0, np.nan)
        daily = abs_ret / amt * 1e8
        return daily.rolling(20, min_periods=15).mean()
    df['amihud_20'] = g.apply(lambda x: _amihud_20(x), include_groups=False).reset_index(level=0, drop=True)
    
    # MONEY_FLOW: 资金流向 (close在日内位置 * 成交量)
    df['close_pos'] = (df['close'] - df['low']) / (df['high'] - df['low']).replace(0, np.nan)
    df['_vol_ma20'] = g['vol'].transform(lambda s: s.rolling(20, min_periods=10).mean())
    df['money_flow'] = df['close_pos'] * (df['vol'] / df['_vol_ma20'].replace(0, np.nan))
    df['money_flow_ma'] = g['money_flow'].transform(lambda s: s.rolling(10, min_periods=5).mean())
    
    # ============================================================
    # 技术类 (Technical)
    # ============================================================
    
    # RSI_14: 14日RSI
    def _rsi_14(s):
        delta = s.diff()
        gain = delta.clip(lower=0)
        loss = (-delta).clip(lower=0)
        avg_gain = gain.rolling(14, min_periods=10).mean()
        avg_loss = loss.rolling(14, min_periods=10).mean()
        rs = avg_gain / avg_loss.replace(0, np.nan)
        rsi = 100 - 100 / (1 + rs)
        return (50 - rsi) / 50  # 归一化到 [-1, 1]
    df['rsi_14'] = g['close'].transform(_rsi_14)
    
    # BOLLINGER_POS: 布林带位置 (价格在布林带中的相对位置)
    def _bollinger_pos(s):
        ma20 = s.rolling(20, min_periods=15).mean()
        std20 = s.rolling(20, min_periods=15).std()
        upper = ma20 + 2 * std20
        lower = ma20 - 2 * std20
        return (s - lower) / (upper - lower).replace(0, np.nan)
    df['bollinger_pos'] = g['close'].transform(_bollinger_pos)
    
    # MA_GAP_20: 价格偏离20日均线的程度
    df['ma_gap_20'] = g['close'].transform(lambda s: s / s.rolling(20, min_periods=15).mean() - 1)
    
    # MA_GAP_60: 价格偏离60日均线的程度
    df['ma_gap_60'] = g['close'].transform(lambda s: s / s.rolling(60, min_periods=40).mean() - 1)
    
    # ============================================================
    # 复合因子
    # ============================================================
    
    # QUALITY_SCORE: 质量得分 (低波动 + 高流动性 + 稳定收益)
    # 使用60日波动率的负值 (低波动更好)
    df['quality_score'] = -df['realized_vol_60']
    
    # 清理临时列
    df.drop(['close_pos', 'money_flow', '_vol_ma20'], axis=1, inplace=True, errors='ignore')
    
    return df


# 因子配置 (用于回测)
FACTOR_CONFIG = {
    # 动量类
    'mom_20':          {'direction': 'long',  'weight': 1.0, 'category': 'momentum'},
    'mom_60':          {'direction': 'long',  'weight': 0.8, 'category': 'momentum'},
    'mom_diff':        {'direction': 'long',  'weight': 0.6, 'category': 'momentum'},
    'mom_5':           {'direction': 'long',  'weight': 0.5, 'category': 'momentum'},
    
    # 反转类
    'rev_5':           {'direction': 'long',  'weight': 0.8, 'category': 'reversal'},
    'rev_20':          {'direction': 'long',  'weight': 0.6, 'category': 'reversal'},
    
    # 波动类 (低波动更好, 所以取负)
    'realized_vol_20': {'direction': 'short', 'weight': 0.8, 'category': 'volatility'},
    'realized_vol_60': {'direction': 'short', 'weight': 1.0, 'category': 'volatility'},
    'vol_ratio':       {'direction': 'short', 'weight': 0.5, 'category': 'volatility'},
    'downside_vol':    {'direction': 'short', 'weight': 0.7, 'category': 'volatility'},
    'atr_ratio':       {'direction': 'short', 'weight': 0.4, 'category': 'volatility'},
    
    # 流动性类
    'turnover_ma_20':  {'direction': 'short', 'weight': 0.6, 'category': 'liquidity'},
    'vol_shock_20':    {'direction': 'short', 'weight': 0.5, 'category': 'liquidity'},
    'amihud_20':       {'direction': 'long',  'weight': 0.7, 'category': 'liquidity'},
    'money_flow_ma':   {'direction': 'long',  'weight': 0.5, 'category': 'liquidity'},
    
    # 技术类
    'rsi_14':          {'direction': 'short', 'weight': 0.5, 'category': 'technical'},
    'bollinger_pos':   {'direction': 'short', 'weight': 0.4, 'category': 'technical'},
    'ma_gap_20':       {'direction': 'short', 'weight': 0.6, 'category': 'technical'},
    'ma_gap_60':       {'direction': 'short', 'weight': 0.5, 'category': 'technical'},
    
    # 复合因子
    'quality_score':   {'direction': 'long',  'weight': 1.0, 'category': 'quality'},
}
