"""
AStock Factor Calculator (进阶优化版)
============================================================
18 factors in one place. No duplication.
进阶优化:
  1. MAD 去极值 (鲁棒 Z-score)
  2. 因子共线性处理
  3. 换手率平滑
"""
import pandas as pd
import numpy as np
from config import BUY_FACTORS, SELL_FACTORS, T_FACTORS, MACRO_COMMODITY_FACTORS, MACRO_TIMING
from factors.robust_zscore import robust_zscore, mad_winsorize


class FactorCalculator:
    """统一因子计算器 (进阶优化版)"""
    
    def __init__(self, df, use_robust_zscore=True):
        """
        Args:
            df: DataFrame with factor columns
            use_robust_zscore: 是否使用鲁棒 Z-score (默认 True)
        """
        self.df = df
        self.use_robust_zscore = use_robust_zscore
        self.stats = self._compute_stats()
    
    def _compute_stats(self):
        """计算全局统计量 (for z-score)"""
        stats = {}
        for factor in list(BUY_FACTORS.keys()) + list(SELL_FACTORS.keys()) + list(MACRO_COMMODITY_FACTORS.keys()):
            if factor in self.df.columns:
                if self.use_robust_zscore:
                    # 使用 MAD 统计量
                    series = self.df[factor].dropna()
                    if len(series) > 0:
                        median = series.median()
                        mad = (series - median).abs().median()
                        stats[factor] = {
                            'median': median,
                            'mad': mad,
                            'mad_std': mad * 1.4826,  # MAD 转换为标准差
                        }
                else:
                    # 使用传统统计量
                    stats[factor] = {
                        'mean': self.df[factor].mean(),
                        'std': self.df[factor].std(),
                    }
        return stats
    
    def _zscore(self, values, factor_name):
        """计算 Z-score (支持鲁棒版本)"""
        if factor_name not in self.stats:
            return np.zeros(len(values))
        
        if self.use_robust_zscore:
            # 鲁棒 Z-score
            median = self.stats[factor_name]['median']
            mad_std = self.stats[factor_name]['mad_std']
            if mad_std < 1e-10:
                return np.zeros(len(values))
            return (values - median) / mad_std
        else:
            # 传统 Z-score
            mean = self.stats[factor_name]['mean']
            std = self.stats[factor_name]['std']
            return (values - mean) / (std + 1e-10)
    
    # ============================================================
    # BUY SCORE (8 factors)
    # ============================================================
    def compute_buy_score(self, df=None, weights=None):
        """
        计算买入得分
        
        Args:
            df: DataFrame (default: self.df)
            weights: 动态权重 {name: (direction, weight)} (default: BUY_FACTORS)
        
        Returns:
            Series: composite buy score
        """
        if df is None:
            df = self.df
        
        # 使用动态权重或默认权重
        factor_weights = weights if weights is not None else BUY_FACTORS
        
        score = np.zeros(len(df))
        
        for factor, (direction, weight) in factor_weights.items():
            if factor in df.columns:
                z = self._zscore(df[factor].values, factor)
                if direction == 'short':
                    z = -z
                score += np.nan_to_num(z) * weight
        
        return pd.Series(score, index=df.index)
    

    # ============================================================
    # MACRO COMMODITY SCORE (macro factors)
    # ============================================================
    def compute_macro_score(self, df=None, weights=None):
        """
        Compute macro commodity factor score.
        """
        if df is None:
            df = self.df

        factor_weights = weights if weights is not None else MACRO_COMMODITY_FACTORS
        score = np.zeros(len(df))

        for factor, info in factor_weights.items():
            if factor in df.columns:
                z = self._zscore(df[factor].values, factor)
                direction = info.get('direction', 'long')
                weight = info.get('weight', 1.0)
                if direction == 'short':
                    z = -z
                score += np.nan_to_num(z) * weight

        return pd.Series(score, index=df.index)

    # ============================================================
    # MACRO TIMING - Position Sizing
    # ============================================================
    def compute_position_ratio(self, macro_z_score):
        """Compute position ratio from macro z-score."""
        if not MACRO_TIMING.get('enabled', False):
            return 1.0
        t = MACRO_TIMING['thresholds']
        p = MACRO_TIMING['positions']
        if macro_z_score < t['bearish']:
            return p['defensive']
        elif macro_z_score < t['neutral']:
            return p['reduced']
        else:
            return p['full']

    def get_macro_position_info(self, df=None):
        """Get macro timing position recommendation."""
        if df is None:
            df = self.df
        latest = df[df['trade_date'] == df['trade_date'].max()]
        if len(latest) == 0:
            return {'macro_score': 0, 'position_ratio': 1.0, 'signal': 'NEUTRAL'}
        macro_score = self.compute_macro_score(latest).iloc[0]
        position_ratio = 1.0
        signal = 'NEUTRAL'
        if MACRO_TIMING.get('enabled', False):
            if macro_score < -0.5:
                position_ratio = MACRO_TIMING['positions']['defensive']
                signal = 'BEARISH'
            elif macro_score < 0:
                position_ratio = MACRO_TIMING['positions']['reduced']
                signal = 'CAUTIOUS'
            else:
                position_ratio = MACRO_TIMING['positions']['full']
                signal = 'BULLISH'
        return {
            'macro_score': round(macro_score, 4),
            'position_ratio': position_ratio,
            'signal': signal,
        }

    # ============================================================
    # SELL SCORE (6 factors)
    # ============================================================
    def compute_sell_score(self, df=None):
        """
        计算卖出信号数
        
        Returns:
            DataFrame with sell_signals count and details
        """
        if df is None:
            df = self.df
        
        sell_count = np.zeros(len(df))
        sell_details = [[] for _ in range(len(df))]
        
        for factor, threshold in SELL_FACTORS.items():
            if factor in df.columns:
                mask = df[factor] > threshold
                sell_count += mask.astype(int)
                
                for idx in df.index[mask]:
                    i = df.index.get_loc(idx)
                    sell_details[i].append(f"{factor}>{threshold:.2f}")
        
        return pd.DataFrame({
            'sell_signals': sell_count,
            'sell_details': sell_details,
        }, index=df.index)
    
    # ============================================================
    # T-TRADING SCORE (4 factors)
    # ============================================================
    def compute_t_score(self, df=None):
        """
        计算做T信号
        
        Returns:
            DataFrame with t_score, t_direction, t_details
        """
        if df is None:
            df = self.df
        
        t_count = np.zeros(len(df))
        t_details = [[] for _ in range(len(df))]
        
        for factor, threshold in T_FACTORS.items():
            if factor in df.columns:
                mask = df[factor] > threshold
                t_count += mask.astype(int)
                
                for idx in df.index[mask]:
                    i = df.index.get_loc(idx)
                    t_details[i].append(f"{factor}>{threshold:.2f}")
        
        # Determine direction
        t_direction = ['hold'] * len(df)
        if 'close_position_extreme' in df.columns:
            cpe = df['close_position_extreme']
            for i, val in enumerate(cpe):
                if pd.notna(val):
                    if val > 0.2:
                        t_direction[i] = 'sell'  # 收在高位，可能低开
                    elif val < -0.2:
                        t_direction[i] = 'buy'   # 收在低位，可能高开
        
        return pd.DataFrame({
            't_score': t_count / max(len(T_FACTORS), 1),
            't_direction': t_direction,
            't_details': t_details,
        }, index=df.index)
    
    # ============================================================
    # COMBINED ANALYSIS
    # ============================================================
    def analyze(self, df=None, weights=None):
        """
        综合分析：买入分 + 卖出信号 + 做T信号
        
        Returns:
            DataFrame with all scores
        """
        if df is None:
            df = self.df
        
        result = df[['ts_code']].copy() if 'ts_code' in df.columns else pd.DataFrame(index=df.index)
        
        result['buy_score'] = self.compute_buy_score(df, weights=weights)
        result['macro_score'] = self.compute_macro_score(df)
        
        sell_df = self.compute_sell_score(df)
        result['sell_signals'] = sell_df['sell_signals']
        result['sell_details'] = sell_df['sell_details']
        
        t_df = self.compute_t_score(df)
        result['t_score'] = t_df['t_score']
        result['t_direction'] = t_df['t_direction']
        
        return result
    
    def rank_stocks(self, df=None, max_sell_signals=1, top_n=20, weights=None):
        """
        排名股票：高买入分 + 低卖出信号
        
        Returns:
            Ranked DataFrame
        """
        analysis = self.analyze(df, weights=weights)
        
        # Filter
        filtered = analysis[analysis['sell_signals'] <= max_sell_signals]
        
        # Sort by buy_score descending
        ranked = filtered.sort_values('buy_score', ascending=False).head(top_n)
        
        return ranked


# ============================================================
# Convenience function
# ============================================================
def calculate_factors(df, max_sell_signals=1, top_n=20, weights=None, use_robust_zscore=True):
    """
    一步完成因子计算和排名
    
    Args:
        df: 原始因子数据
        max_sell_signals: 最大允许卖出信号数
        top_n: 返回前N只
        weights: 动态权重 {name: (direction, weight)}
        use_robust_zscore: 是否使用鲁棒 Z-score
    
    Returns:
        Ranked DataFrame
    """
    calc = FactorCalculator(df, use_robust_zscore=use_robust_zscore)
    return calc.rank_stocks(df, max_sell_signals, top_n, weights=weights)
