"""
AStock Factor Calculator
============================================================
18 factors in one place. No duplication.
"""
import pandas as pd
import numpy as np
from config import BUY_FACTORS, SELL_FACTORS, T_FACTORS


class FactorCalculator:
    """统一因子计算器"""
    
    def __init__(self, df):
        """
        Args:
            df: DataFrame with factor columns
        """
        self.df = df
        self.stats = self._compute_stats()
    
    def _compute_stats(self):
        """计算全局统计量 (for z-score)"""
        stats = {}
        for factor in list(BUY_FACTORS.keys()) + list(SELL_FACTORS.keys()):
            if factor in self.df.columns:
                stats[factor] = {
                    'mean': self.df[factor].mean(),
                    'std': self.df[factor].std(),
                }
        return stats
    
    def _zscore(self, values, factor_name):
        """计算z-score"""
        if factor_name not in self.stats:
            return np.zeros(len(values))
        
        mean = self.stats[factor_name]['mean']
        std = self.stats[factor_name]['std']
        return (values - mean) / (std + 1e-10)
    
    # ============================================================
    # BUY SCORE (8 factors)
    # ============================================================
    def compute_buy_score(self, df=None):
        """
        计算买入得分
        
        Returns:
            Series: composite buy score
        """
        if df is None:
            df = self.df
        
        score = np.zeros(len(df))
        
        for factor, (direction, weight) in BUY_FACTORS.items():
            if factor in df.columns:
                z = self._zscore(df[factor].values, factor)
                if direction == 'short':
                    z = -z
                score += np.nan_to_num(z) * weight
        
        return pd.Series(score, index=df.index)
    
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
    def analyze(self, df=None):
        """
        综合分析：买入分 + 卖出信号 + 做T信号
        
        Returns:
            DataFrame with all scores
        """
        if df is None:
            df = self.df
        
        result = df[['ts_code']].copy() if 'ts_code' in df.columns else pd.DataFrame(index=df.index)
        
        result['buy_score'] = self.compute_buy_score(df)
        
        sell_df = self.compute_sell_score(df)
        result['sell_signals'] = sell_df['sell_signals']
        result['sell_details'] = sell_df['sell_details']
        
        t_df = self.compute_t_score(df)
        result['t_score'] = t_df['t_score']
        result['t_direction'] = t_df['t_direction']
        
        return result
    
    def rank_stocks(self, df=None, max_sell_signals=1, top_n=20):
        """
        排名股票：高买入分 + 低卖出信号
        
        Returns:
            Ranked DataFrame
        """
        analysis = self.analyze(df)
        
        # Filter
        filtered = analysis[analysis['sell_signals'] <= max_sell_signals]
        
        # Sort by buy_score descending
        ranked = filtered.sort_values('buy_score', ascending=False).head(top_n)
        
        return ranked


# ============================================================
# Convenience function
# ============================================================
def calculate_factors(df, max_sell_signals=1, top_n=20):
    """
    一步完成因子计算和排名
    
    Args:
        df: 原始因子数据
        max_sell_signals: 最大允许卖出信号数
        top_n: 返回前N只
    
    Returns:
        Ranked DataFrame
    """
    calc = FactorCalculator(df)
    return calc.rank_stocks(df, max_sell_signals, top_n)
