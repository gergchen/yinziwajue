import numpy as np
import pandas as pd


class FactorHealth:

    def __init__(self):
        pass

    def ic_stability(self, rolling_ic: pd.Series):
        if len(rolling_ic) < 5:
            return 0
        return 1 - np.std(rolling_ic)

    def decay_score(self, ic_series: pd.Series):
        if len(ic_series) < 5:
            return 0
        x = np.arange(len(ic_series))
        slope = np.polyfit(x, ic_series, 1)[0]
        return max(0, 1 + slope)

    def consistency(self, ic_series: pd.Series):
        if len(ic_series) == 0:
            return 0
        return np.mean(ic_series > 0)

    def cost_score(self, turnover: float):
        return max(0, 1 - turnover)

    def score(self, rolling_ic, ic_series, turnover=0.2):
        ic_s = self.ic_stability(rolling_ic)
        decay_s = self.decay_score(ic_series)
        cons_s = self.consistency(ic_series)
        cost_s = self.cost_score(turnover)
        return (0.4 * ic_s + 0.3 * decay_s + 0.2 * cons_s + 0.1 * cost_s) * 100
