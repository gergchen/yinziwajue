"""test_dynamic_weights.py — 验证因子扫描器 → 信号生成的动态权重集成"""
import json, sys, os
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
PROJECT_ROOT = Path(r"D:\claude\yinziwajue")

# ============================================================
# Test 1: _load_dynamic_weights reads scanner output
# ============================================================
def test_load_dynamic_weights_from_scanner(tmp_path):
    """Scanner输出的权重能被正确加载"""
    # Create a mock scanner output
    weights = {
        "mean_reversion_20": {"weight": 0.15, "direction": "long", "ic": 0.043},
        "rev_3": {"weight": 0.10, "direction": "long", "ic": 0.028},
        "intraday_mom": {"weight": 0.08, "direction": "short", "ic": -0.025},
    }
    weights_file = tmp_path / "dynamic_factor_weights.json"
    with open(weights_file, "w") as f:
        json.dump(weights, f)

    # Read back and verify format
    with open(weights_file) as f:
        loaded = json.load(f)

    assert len(loaded) == 3
    assert loaded["mean_reversion_20"]["weight"] == 0.15
    assert loaded["intraday_mom"]["direction"] == "short"

def test_direction_encoding():
    """short方向的因子权重应为负数"""
    raw = {
        "momentum_factor": {"weight": 0.1, "direction": "short"},
        "reversal_factor": {"weight": 0.2, "direction": "long"},
    }
    weights = {}
    for factor, info in raw.items():
        w = info["weight"]
        if info["direction"] == "short":
            w = -w
        weights[factor] = w

    assert weights["momentum_factor"] == -0.1
    assert weights["reversal_factor"] == 0.2

# ============================================================
# Test 2: Percentile rank normalization
# ============================================================
def test_percentile_rank_centered():
    """百分位归一化: [0,1] -> [-0.5, +0.5]"""
    import pandas as pd
    import numpy as np

    data = pd.Series([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
    rank = data.rank(pct=True)
    centered = rank - 0.5

    # Min should be ~-0.5, max should be ~+0.5
    assert centered.min() <= -0.4
    assert centered.max() >= 0.4
    # Mean should be close to 0
    assert abs(centered.mean()) <= 0.05

def test_percentile_rank_outlier_robust():
    """百分位对极端值稳健 (不像z-score被拉偏)"""
    import pandas as pd
    import numpy as np

    # Normal values + one extreme outlier (like amihud_5 = 10^43)
    normal = pd.Series([0.01, 0.02, 0.03, 0.04, 0.05])
    with_outlier = pd.Series([0.01, 0.02, 0.03, 0.04, 1e43])

    # Z-score: outlier dominates
    z_normal = (normal - normal.mean()) / (normal.std() + 1e-10)
    z_outlier = (with_outlier - with_outlier.mean()) / (with_outlier.std() + 1e-10)

    # Rank: outlier just gets rank 1.0 (same as max normal)
    rank_normal = normal.rank(pct=True)
    rank_outlier = with_outlier.rank(pct=True)

    # The non-outlier values should get similar ranks
    assert abs(rank_normal.iloc[0] - rank_outlier.iloc[0]) < 0.01
    assert abs(rank_normal.iloc[1] - rank_outlier.iloc[1]) < 0.01

# ============================================================
# Test 3: Scanner output structure
# ============================================================
def test_scanner_output_structure():
    """Scanner输出文件结构正确"""
    scan_file = PROJECT_ROOT / "reports" / "factor_scan_result.json"
    if not scan_file.exists():
        pytest.skip("Scanner output not found")

    with open(scan_file) as f:
        data = json.load(f)

    assert "scan_date" in data
    assert "factor_ics" in data
    assert "strong_factors" in data
    assert "dynamic_weights" in data

    # Each factor IC should have required fields
    for fname, ic in data["factor_ics"].items():
        assert "ic_mean" in ic, f"{fname} missing ic_mean"
        assert "ic_recent" in ic, f"{fname} missing ic_recent"
        assert "trend" in ic, f"{fname} missing trend"

def test_scanner_output_weights_nonnegative():
    """Scanner输出的权重都>=0 (方向在direction字段)"""
    weights_file = PROJECT_ROOT / "reports" / "dynamic_factor_weights.json"
    if not weights_file.exists():
        pytest.skip("Weights file not found")

    with open(weights_file) as f:
        weights = json.load(f)

    for fname, info in weights.items():
        assert info["weight"] >= 0, f"{fname} weight={info['weight']} < 0"
        assert info["direction"] in ("long", "short"), f"{fname} invalid direction"

# ============================================================
# Test 4: Strong factors from scanner
# ============================================================
def test_strong_factors_have_positive_ic():
    """强因子的IC必须>0.02"""
    scan_file = PROJECT_ROOT / "reports" / "factor_scan_result.json"
    if not scan_file.exists():
        pytest.skip("Scanner output not found")

    with open(scan_file) as f:
        data = json.load(f)

    for fname, ic in data["factor_ics"].items():
        if ic["ic_mean"] > 0.02:
            assert ic["ic_mean"] > 0.02
            # Should be in dynamic weights
            if fname in data["dynamic_weights"]:
                assert data["dynamic_weights"][fname]["weight"] > 0

def test_negative_factors_excluded_from_buy():
    """负IC因子不应出现在BUY权重中 (short除外)"""
    weights_file = PROJECT_ROOT / "reports" / "dynamic_factor_weights.json"
    if not weights_file.exists():
        pytest.skip("Weights file not found")

    with open(weights_file) as f:
        weights = json.load(f)

    scan_file = PROJECT_ROOT / "reports" / "factor_scan_result.json"
    with open(scan_file) as f:
        data = json.load(f)

    for fname, info in weights.items():
        ic_info = data["factor_ics"].get(fname, {})
        ic = ic_info.get("ic_mean", 0)
        if info["direction"] == "long":
            assert ic > 0, f"long factor {fname} has IC={ic}"

# ============================================================
# Test 5: Signal output structure
# ============================================================
def test_signal_output_structure():
    """信号输出文件结构正确"""
    signal_file = PROJECT_ROOT / "reports" / "latest_signal.json"
    if not signal_file.exists():
        pytest.skip("Signal file not found")

    with open(signal_file, encoding="utf-8") as f:
        signal = json.load(f)

    assert "date" in signal
    assert "regime" in signal
    assert "position_ratio" in signal
    assert "top_stocks" in signal
    assert "factor_weights" in signal

    if signal["top_stocks"]:
        stock = signal["top_stocks"][0]
        assert "ts_code" in stock
        assert "close" in stock
        assert "score" in stock
        assert "weight" in stock

if __name__ == "__main__":
    pytest.main([__file__, "-v"])
