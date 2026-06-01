import pandas as pd
import numpy as np


class FactorRotation:

    def __init__(self, factor_health_df, factor_ic_df, rotation_config=None):
        self.factor_health_df = factor_health_df
        self.factor_ic_df = factor_ic_df
        
        self.rotation_config = rotation_config or {
            'bull': ['momentum', 'trend'],
            'bear': ['volatility', 'reversal'],
            'sideways': ['efficiency', 'mean_reversion'],
            'high_vol': ['liquidity', 'risk']
        }

    def select_factors(self, current_state, threshold=60):
        categories = self.rotation_config.get(current_state, [])
        
        candidates = self.factor_health_df[
            (self.factor_health_df['category'].isin(categories)) &
            (self.factor_health_df['healthscore'] > threshold)
        ].copy()
        
        if candidates.empty:
            candidates = self.factor_health_df[
                self.factor_health_df['healthscore'] > threshold
            ].copy()
        
        if candidates.empty:
            return pd.DataFrame(columns=['factor', 'weight'])

        ic_mean = self.factor_ic_df.set_index('factor').loc[candidates['factor']]['ic']
        
        weights = ic_mean.abs()
        if weights.sum() == 0:
            candidates['weight'] = 1.0 / len(candidates)
        else:
            candidates['weight'] = weights / weights.sum()
        
        return candidates[['factor', 'weight']]
