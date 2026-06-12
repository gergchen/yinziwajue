# -*- coding: utf-8 -*-
"""
auto_generator.py - gplearn 自动因子搜索引擎
============================================================
Phase 1: 用 gplearn SymbolicTransformer 搜索因子公式，
通过 Rank IC 评估，去重筛选后输出高 IC 因子。
"""
import json
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from pathlib import Path

from gplearn.functions import make_function
from gplearn.genetic import SymbolicTransformer

PROJECT_ROOT = Path(__file__).parent.parent

# ============================================================
# Custom time-series functions (arity=1, fixed windows)
# gplearn passes arrays, so each window size is a separate function.
# ============================================================

def _make_ts_mean(window):
    def _ts_mean(x):
        w = max(2, window)
        s = pd.Series(x)
        result = s.rolling(w, min_periods=max(w // 2, 2)).mean().values
        return pd.Series(result).ffill().fillna(0).values
    _ts_mean.__name__ = f'ts_mean_{window}'
    return _ts_mean

def _make_ts_std(window):
    def _ts_std(x):
        w = max(2, window)
        s = pd.Series(x)
        result = s.rolling(w, min_periods=max(w // 2, 2)).std().values
        return pd.Series(result).ffill().fillna(0).values
    _ts_std.__name__ = f'ts_std_{window}'
    return _ts_std

def _make_ts_max(window):
    def _ts_max(x):
        w = max(2, window)
        s = pd.Series(x)
        result = s.rolling(w, min_periods=max(w // 2, 2)).max().values
        return pd.Series(result).ffill().fillna(0).values
    _ts_max.__name__ = f'ts_max_{window}'
    return _ts_max

def _make_ts_min(window):
    def _ts_min(x):
        w = max(2, window)
        s = pd.Series(x)
        result = s.rolling(w, min_periods=max(w // 2, 2)).min().values
        return pd.Series(result).ffill().fillna(0).values
    _ts_min.__name__ = f'ts_min_{window}'
    return _ts_min

def _make_ts_rank(window):
    def _ts_rank(x):
        w = max(2, window)
        s = pd.Series(x)
        result = s.rolling(w, min_periods=max(w // 2, 2)).rank(pct=True).values
        return pd.Series(result).ffill().fillna(0.5).values
    _ts_rank.__name__ = f'ts_rank_{window}'
    return _ts_rank

def _ts_delay_1(x):
    """Delay by 1 period."""
    result = np.roll(x, 1)
    result[0] = x[0]
    return result

def _ts_delay_5(x):
    """Delay by 5 periods."""
    result = np.roll(x, 5)
    result[:5] = x[0]
    return result

def _ts_delta_5(x):
    """Change over 5 periods."""
    delayed = np.roll(x, 5)
    delayed[:5] = x[0]
    return x - delayed

def _ts_delta_10(x):
    """Change over 10 periods."""
    delayed = np.roll(x, 10)
    delayed[:10] = x[0]
    return x - delayed

def _ts_corr_10(x, y):
    """Rolling correlation over 10 periods."""
    s1 = pd.Series(x)
    s2 = pd.Series(y)
    result = s1.rolling(10, min_periods=6).corr(s2).values
    return pd.Series(result).ffill().fillna(0).values

def _ts_corr_20(x, y):
    """Rolling correlation over 20 periods."""
    s1 = pd.Series(x)
    s2 = pd.Series(y)
    result = s1.rolling(20, min_periods=10).corr(s2).values
    return pd.Series(result).ffill().fillna(0).values

def _safe_div(x, y):
    """Safe division."""
    return np.where(np.abs(y) < 1e-8, 0, x / y)

def _neg(x):
    """Negation."""
    return -x

def _abs(x):
    """Absolute value."""
    return np.abs(x)


def get_function_set():
    """Return the gplearn function set for factor generation."""
    fs = [
        # Arithmetic (arity=2)
        'add', 'sub', 'mul', 'div',
        # Unary (arity=1)
        make_function(function=_neg, name='neg', arity=1),
        make_function(function=_abs, name='abs', arity=1),
        # Delay/Delta (arity=1)
        make_function(function=_ts_delay_1, name='delay1', arity=1),
        make_function(function=_ts_delay_5, name='delay5', arity=1),
        make_function(function=_ts_delta_5, name='delta5', arity=1),
        make_function(function=_ts_delta_10, name='delta10', arity=1),
    ]
    # Rolling stats with multiple windows (arity=1)
    for w in [5, 10, 20]:
        fs.append(make_function(function=_make_ts_mean(w), name=f'mean{w}', arity=1))
        fs.append(make_function(function=_make_ts_std(w), name=f'std{w}', arity=1))
        fs.append(make_function(function=_make_ts_max(w), name=f'max{w}', arity=1))
        fs.append(make_function(function=_make_ts_min(w), name=f'min{w}', arity=1))
        fs.append(make_function(function=_make_ts_rank(w), name=f'rank{w}', arity=1))
    # Correlation (arity=2)
    fs.append(make_function(function=_ts_corr_10, name='corr10', arity=2))
    fs.append(make_function(function=_ts_corr_20, name='corr20', arity=2))
    # Safe div (arity=2)
    fs.append(make_function(function=_safe_div, name='sdiv', arity=2))
    return fs


# ============================================================
# IC Scorer
# ============================================================

def ic_scorer(y_true, y_pred):
    """
    Rank IC scorer: Spearman correlation between factor values and returns.
    """
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    mask = np.isfinite(y_true) & np.isfinite(y_pred)
    if mask.sum() < 10:
        return 0.0
    try:
        corr, _ = spearmanr(y_true[mask], y_pred[mask])
        return float(corr) if np.isfinite(corr) else 0.0
    except Exception:
        return 0.0


# ============================================================
# Feature preparation
# ============================================================

FEATURE_COLS = ['open', 'high', 'low', 'close', 'vol', 'amount', 'returns']

def _prepare_features(df):
    """Extract feature matrix from OHLCV DataFrame."""
    feature_data = {}
    for col in FEATURE_COLS:
        if col in df.columns:
            vals = df[col].values.astype(float)
            vals = np.where(np.isfinite(vals), vals, 0)
            feature_data[col] = vals
    return feature_data


# ============================================================
# Main generation function
# ============================================================

def generate_factors(df, n_factors=10, generations=20, population_size=500,
                     tournament_size=20, hall_of_fame=100, random_state=42):
    """
    Generate factor expressions using gplearn SymbolicTransformer.

    Returns list of {expression, ic, abs_ic, depth, length}.
    """
    feature_data = _prepare_features(df)
    feature_names = list(feature_data.keys())
    X = np.column_stack([feature_data[f] for f in feature_names])

    # Target: next-day returns
    y = df['returns'].shift(-1).values
    X = X[:-1]
    y = y[:-1]

    valid = np.isfinite(y)
    X = X[valid]
    y = y[valid]

    if len(X) < 100:
        return []

    st = SymbolicTransformer(
        population_size=population_size,
        hall_of_fame=hall_of_fame,
        n_components=min(n_factors, hall_of_fame),
        generations=generations,
        tournament_size=tournament_size,
        function_set=get_function_set(),
        metric='spearman',
        parsimony_coefficient=0.01,
        max_samples=min(1.0, 5000 / len(X)),
        feature_names=feature_names,
        random_state=random_state,
        verbose=0,
    )

    # Auto-adjust hall_of_fame
    hall_of_fame = min(hall_of_fame, population_size)
    
    try:
        st.fit(X, y)
    except Exception as e:
        print(f"[auto_generator] gplearn error: {e}")
        return []

    results = []
    seen = set()
    # _best_programs is a list of _Program objects
    for p in st._best_programs:
        expr = str(p)
        if expr in feature_names or expr in seen:
            continue
        seen.add(expr)
        try:
            factor_vals = p.execute(X)
            ic_val = ic_scorer(y, factor_vals)
        except Exception:
            continue
        results.append({
            'expression': expr,
            'ic': round(ic_val, 6),
            'abs_ic': round(abs(ic_val), 6),
            'depth': p.depth_,
            'length': p.length_,
        })

    results.sort(key=lambda x: x['abs_ic'], reverse=True)
    return results[:n_factors]


# ============================================================
# Deduplication
# ============================================================

def deduplicate_factors(factors, threshold=0.9):
    """Remove factors with correlation > threshold. Keep higher IC."""
    if len(factors) <= 1:
        return factors
    factors = sorted(factors, key=lambda x: abs(x.get('ic', 0)), reverse=True)
    keep = []
    for f in factors:
        vals = f.get('values')
        if vals is None:
            keep.append(f)
            continue
        is_dup = False
        for k in keep:
            kvals = k.get('values')
            if kvals is None:
                continue
            try:
                corr = abs(vals.corr(kvals))
                if corr > threshold:
                    is_dup = True
                    break
            except Exception:
                continue
        if not is_dup:
            keep.append(f)
    return keep


# ============================================================
# Persistence
# ============================================================

def save_auto_factors(factors, path=None):
    """Save auto-generated factors to JSON."""
    if path is None:
        path = PROJECT_ROOT / "reports" / "auto_factor_ranking.json"
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    clean = [{k: v for k, v in f.items() if k != 'values'} for f in factors]
    with open(path, 'w', encoding='utf-8') as fp:
        json.dump({'factors': clean, 'count': len(clean)}, fp, indent=2, ensure_ascii=False)
    return str(path)



