# -*- coding: utf-8 -*-
"""
momentum_scorer.py - 动量追涨三路信号加权打分器
============================================================
权重: 资金驱动(40%) + 技术突破(35%) + 板块轮动(25%)
"""
import json
import pandas as pd
import numpy as np
from pathlib import Path

from .capital_flow import fetch_capital_flow_rank, compute_capital_score
from .dragon_tiger import compute_dragon_score
from .sector_rotation import compute_sector_score

PROJECT_ROOT = Path(__file__).parent.parent


def _compute_tech_score(code, price_data=None):
    """
    Compute technical breakout score (0-100).

    Factors:
    - Price above N-day high (40%)
    - Volume confirmation (30%)
    - Breakout persistence (30%)
    """
    # Simplified: use price data if available
    if price_data is None:
        return 50.0  # neutral default

    try:
        close = price_data.get('close', [])
        vol = price_data.get('vol', [])
        if len(close) < 20:
            return 50.0

        current = close[-1]
        high_20 = max(close[-20:])

        # Price above 20-day high
        if current >= high_20:
            breakout_score = 100
        else:
            ratio = current / high_20
            breakout_score = max(0, ratio * 100)

        # Volume confirmation
        if len(vol) >= 5:
            avg_vol = np.mean(vol[-20:]) if len(vol) >= 20 else np.mean(vol)
            recent_vol = np.mean(vol[-3:])
            vol_ratio = recent_vol / (avg_vol + 1)
            vol_score = min(vol_ratio * 50, 100)
        else:
            vol_score = 50

        return breakout_score * 0.4 + vol_score * 0.3 + 50 * 0.3
    except Exception:
        return 50.0


def score_stocks(top_n=10):
    """
    Score stocks using three-signal weighted approach.

    Returns list of {code, name, score, breakdown: {capital, tech, sector}}.
    """
    # Get capital flow ranking
    flow_df = fetch_capital_flow_rank()
    if flow_df is None or len(flow_df) == 0:
        return []

    # Find code and name columns
    code_col = None
    name_col = None
    for col in flow_df.columns:
        if '代码' in col:
            code_col = col
        if '名称' in col:
            name_col = col

    if code_col is None:
        return []

    # Take top N by flow
    candidates = flow_df.head(top_n * 3)  # Get extra to filter later

    results = []
    for _, row in candidates.iterrows():
        code = str(row[code_col]).zfill(6)
        name = str(row[name_col]) if name_col else code

        # Three scores
        capital = compute_capital_score(code)
        tech = _compute_tech_score(code)  # simplified without price data
        sector = compute_sector_score(code)

        # Weighted combination
        total = capital * 0.40 + tech * 0.35 + sector * 0.25

        results.append({
            'code': code,
            'name': name,
            'score': round(total, 1),
            'breakdown': {
                'capital': round(capital, 1),
                'tech': round(tech, 1),
                'sector': round(sector, 1),
            }
        })

    # Sort by score descending
    results.sort(key=lambda x: x['score'], reverse=True)
    return results[:top_n]


def save_momentum_signal(results, path=None):
    """Save momentum signal to JSON."""
    if path is None:
        path = PROJECT_ROOT / "reports" / "momentum_signal.json"
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fp:
        json.dump({'stocks': results, 'count': len(results)}, fp, indent=2, ensure_ascii=False)
    return str(path)
