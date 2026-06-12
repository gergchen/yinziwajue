"""evaluation/factor_health.py - 因子健康度评分"""
import numpy as np

class FactorHealth:
    def score(self, rolling_ic=None, ic_series=None, turnover=0.2):
        if ic_series is None or len(ic_series) < 10:
            return 0
        arr = ic_series.dropna()
        mean_ic = float(arr.mean())
        win_rate = float((arr > 0).mean())
        consistency = float((arr.rolling(5).mean().dropna() > 0).mean()) if len(arr) > 10 else 0
        score = mean_ic * 200 + win_rate * 50 + consistency * 30
        return max(0, min(100, score))
