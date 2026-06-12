"""regime/factor_rotation.py"""
import pandas as pd, numpy as np

class FactorRotation:
    def __init__(self, health_df=None, ic_df=None):
        self.health = health_df if health_df is not None else pd.DataFrame()
        self.ic = ic_df if ic_df is not None else pd.DataFrame()
        self.rotation_config = {
            "bull": ["momentum", "quality", "efficiency", "mean_reversion"],
            "sideways": ["mean_reversion", "efficiency", "liquidity"],
            "bear": ["risk", "liquidity"],
            "high_vol": ["risk", "liquidity"],
        }

    def select_factors(self, regime="bull", top_n=15):
        merged = self.health.copy()
        if not self.ic.empty and "factor" in self.ic.columns and "factor" in merged.columns:
            merged = merged.merge(self.ic, on="factor", how="left")
        ic_col = "ic" if "ic" in merged.columns else None
        if ic_col and "healthscore" in merged.columns:
            merged["composite"] = merged["healthscore"] * 0.6 + (merged[ic_col].fillna(0).abs() * 100) * 0.4
        elif "healthscore" in merged.columns:
            merged["composite"] = merged["healthscore"]
        else:
            return pd.DataFrame(columns=["factor"])
        merged = merged.sort_values("composite", ascending=False).head(top_n)
        return merged[["factor"]].copy()

    def get_rotation_signal(self, df, regime):
        return {}
