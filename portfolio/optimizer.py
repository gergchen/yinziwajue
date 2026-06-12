"""portfolio/optimizer.py"""
import pandas as pd, numpy as np

class PortfolioEngine:
    def build_portfolio(self, factor_ic_dict, factor_returns_df, regime="bull"):
        if not factor_ic_dict:
            return {}
        weights = {}
        total_abs = sum(abs(v) for v in factor_ic_dict.values()) or 1
        for fname, ic in factor_ic_dict.items():
            weights[fname] = ic / total_abs
        total = sum(abs(v) for v in weights.values())
        if total > 0:
            weights = {k: v / total for k, v in weights.items()}
        return weights
