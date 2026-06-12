# -*- coding: utf-8 -*-
"""P2: Block trade signal factor"""
import pandas as pd


class BlockTradeFactor:
    """Block trade signal factor"""

    def compute(self, code, block_trades):
        stock_trades = block_trades[block_trades["code"] == code]
        if stock_trades.empty:
            return 0.0

        signals = []
        for _, row in stock_trades.iterrows():
            premium = float(row.get("premium_pct", 0))
            if premium < -5:
                signals.append(-0.5)
            elif premium < -2:
                signals.append(-0.2)
            elif premium > 2:
                signals.append(0.5)
            else:
                signals.append(0.0)

        return max(-1.0, min(1.0, sum(signals) / len(signals)))
