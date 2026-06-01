import numpy as np
import pandas as pd


class PortfolioEngine:

    def __init__(self, risk_aversion=1.0):
        self.risk_aversion = risk_aversion

    def expected_returns(self, factor_ic_dict):
        er = pd.Series(factor_ic_dict)
        er = er.abs() / er.abs().sum()
        return er

    def covariance_matrix(self, factor_returns_df):
        return factor_returns_df.cov()

    def risk_parity(self, cov):
        inv_vol = 1 / np.sqrt(np.diag(cov))
        weights = inv_vol / np.sum(inv_vol)
        return pd.Series(weights, index=cov.index)

    def regime_adjust(self, weights, regime):
        adjustment = {
            "bull": 1.2,
            "bear": 0.8,
            "sideways": 1.0,
            "high_vol": 0.7
        }
        factor = adjustment.get(regime, 1.0)
        return weights * factor

    def build_portfolio(self, factor_ic_dict, factor_returns_df, regime):
        er = self.expected_returns(factor_ic_dict)
        cov = self.covariance_matrix(factor_returns_df)
        rp_weights = self.risk_parity(cov)
        
        # Align indices
        common_idx = er.index.intersection(rp_weights.index)
        er = er.loc[common_idx]
        rp_weights = rp_weights.loc[common_idx]
        
        final_weights = rp_weights * er
        final_weights = self.regime_adjust(final_weights, regime)
        final_weights = final_weights / final_weights.sum()
        return final_weights
