# -*- coding: utf-8 -*-
"""
Breadth Regime Detector
========================
Real-time market breadth based regime detection.
Complements the MA-based RegimeDetector with leading indicators.

Dimensions:
  1. Advance/Decline ratio (40%) - real-time breadth
  2. % stocks above MA20 (30%) - trend participation
  3. 5-day market return (20%) - momentum
  4. Volume trend (10%) - confirmation
"""
import pandas as pd
import numpy as np


class BreadthRegimeDetector:
    """Market breadth based regime detection (leading indicator)."""

    def classify(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add 'breadth_regime' column to df based on market breadth."""
        dates = sorted(df['trade_date'].unique())
        results = []

        for date in dates:
            day = df[df['trade_date'] == date]
            if len(day) < 100:
                continue

            # 1. Advance/Decline ratio
            up = (day['returns'] > 0).sum()
            down = (day['returns'] < 0).sum()
            total = up + down
            ad_ratio = up / total if total > 0 else 0.5

            # 2. % above MA20
            if '_ma20' in day.columns:
                above_ma20 = (day['close'] > day['_ma20']).mean()
            else:
                ma20 = df[df['trade_date'] == date].copy()
                above_ma20 = 0.5  # fallback

            # 3. 5-day market return
            date_idx = dates.index(date)
            if date_idx >= 5:
                prev_date = dates[date_idx - 5]
                prev_day = df[df['trade_date'] == prev_date]
                if len(prev_day) > 0:
                    ret5 = (day['close'].mean() / prev_day['close'].mean() - 1)
                else:
                    ret5 = 0
            else:
                ret5 = 0

            # 4. Volume trend (today vs 5d avg)
            if date_idx >= 5:
                vol_5d = df[(df['trade_date'] > dates[max(0, date_idx-5)]) & 
                            (df['trade_date'] < date)]['amount'].mean()
                vol_today = day['amount'].mean()
                vol_ratio = vol_today / vol_5d if vol_5d > 0 else 1.0
            else:
                vol_ratio = 1.0

            # Score: 0 (bear) to 100 (bull)
            score = (
                ad_ratio * 40 +          # 0-40
                above_ma20 * 30 +         # 0-30
                (ret5 + 0.05) / 0.10 * 20 +  # -5%~+5% -> 0-20
                min(vol_ratio, 1.5) / 1.5 * 10  # 0-10
            )
            score = max(0, min(100, score))

            if score >= 65:
                regime = 'bull'
            elif score >= 45:
                regime = 'sideways'
            elif score >= 30:
                regime = 'weak'
            else:
                regime = 'bear'

            # High vol check
            vol_std = day['returns'].std()
            if vol_std > 0.03:
                regime = 'high_vol'

            results.append({
                'trade_date': date,
                'breadth_score': round(score, 1),
                'breadth_regime': regime,
                'ad_ratio': round(ad_ratio, 3),
                'pct_above_ma20': round(above_ma20, 3),
                'ret5': round(ret5 * 100, 2),
                'vol_ratio': round(vol_ratio, 2),
            })

        return pd.DataFrame(results)


def get_consensus_regime(df: pd.DataFrame) -> dict:
    """Run both detectors and return consensus."""
    from regime.regime_detector import RegimeDetector

    # MA-based (lagging)
    df_copy = df.copy()
    df_copy = RegimeDetector().classify(df_copy)
    latest = df_copy['trade_date'].max()
    ma_regime = df_copy[df_copy['trade_date'] == latest]['regime'].mode()[0]

    # Breadth-based (leading)
    breadth = BreadthRegimeDetector()
    # Need MA20 for breadth
    df_copy['_ma20'] = df_copy.groupby('ts_code')['close'].transform(
        lambda s: s.rolling(20, min_periods=10).mean()
    )
    breadth_df = breadth.classify(df_copy)
    if len(breadth_df) > 0:
        last = breadth_df.iloc[-1]
        br_regime = last['breadth_regime']
        br_score = last['breadth_score']
        ad_ratio = last['ad_ratio']
        pct_ma20 = last['pct_above_ma20']
        ret5 = last['ret5']
        vol_ratio = last['vol_ratio']
    else:
        br_regime = 'unknown'
        br_score = 0
        ad_ratio = 0
        pct_ma20 = 0
        ret5 = 0
        vol_ratio = 0

    # Consensus
    regime_map = {'bull': 2, 'sideways': 1, 'weak': 0, 'bear': -1, 'high_vol': -2}
    ma_val = regime_map.get(ma_regime, 0)
    br_val = regime_map.get(br_regime, 0)
    avg = (ma_val + br_val) / 2

    if avg >= 1.5:
        consensus = 'bull'
    elif avg >= 0.5:
        consensus = 'sideways'
    elif avg >= -0.5:
        consensus = 'weak'
    else:
        consensus = 'bear'

    return {
        'ma_regime': ma_regime,
        'breadth_regime': br_regime,
        'breadth_score': br_score,
        'consensus': consensus,
        'details': {
            'ad_ratio': ad_ratio,
            'pct_above_ma20': pct_ma20,
            'ret5d_pct': ret5,
            'vol_ratio': vol_ratio,
        }
    }
