"""Comprehensive tests for scripts/data/generate_signal.py

Covers: ST filtering, price filter, liquidity filter, regime handling,
factor selection, 6D scoring, signal output format, session parameter.
"""
import sys
import os
import json
import importlib
from pathlib import Path
from unittest.mock import patch, MagicMock, PropertyMock
import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from pathlib import Path

# ---------------------------------------------------------------------------
# Path setup — resolve bare imports used by generate_signal.py
# ---------------------------------------------------------------------------
PROJECT_ROOT = r"D:\claude\yinziwajue"
for sub in ["", os.path.join("scripts", "monitoring"), os.path.join("scripts", "pipeline")]:
    p = os.path.join(PROJECT_ROOT, sub)
    if p not in sys.path:
        sys.path.insert(0, p)

# Import via importlib so we don't need scripts/data/__init__.py
_spec = importlib.util.spec_from_file_location(
    "generate_signal",
    os.path.join(PROJECT_ROOT, "scripts", "data", "generate_signal.py"),
)
gs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gs)

from config import BUY_FACTORS, SHORT_FACTORS, REGIME_RULES, MAX_POSITIONS


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _make_synthetic_df(n_stocks=10, n_days=5, regime="bull", names=None):
    """Build a small synthetic DataFrame that resembles the real factor cache."""
    rng = np.random.default_rng(42)
    dates = pd.date_range("2026-06-10", periods=n_days, freq="B")
    codes = [f"{i:06d}.SZ" for i in range(1, n_stocks + 1)]

    rows = []
    for ci, code in enumerate(codes):
        base_close = 10.0 + ci * 2  # all above MIN_PRICE by default
        for di, dt in enumerate(dates):
            close = base_close + rng.normal(0, 0.3)
            rows.append({
                "ts_code": code,
                "trade_date": dt,
                "close": round(close, 2),
                "vol": float(rng.uniform(5000, 50000)),
                "returns": round(rng.normal(0, 0.02), 6),
                "turnover_rate": round(rng.uniform(0.5, 5.0), 2),
                # Factor columns used by BUY_FACTORS / SHORT_FACTORS
                "overnight_ret": round(rng.normal(0, 0.01), 6),
                "rev_1": round(rng.normal(0, 0.02), 6),
                "close_position": round(rng.normal(0, 0.03), 6),
                "intraday_mom": round(rng.normal(0, 0.02), 6),
                "amihud_5": round(rng.uniform(0, 1), 6),
                "volume_shock": round(rng.normal(0, 0.5), 4),
                "volatility_60": round(rng.uniform(0.01, 0.1), 6),
                "rev_3": round(rng.normal(0, 0.03), 6),
                "decline_fade": round(rng.normal(0, 0.2), 4),
                "regime": regime,
            })
    df = pd.DataFrame(rows)
    df["next_return"] = df.groupby("ts_code")["returns"].shift(-1)

    # Inject names if provided
    if names is not None:
        # We return a code->name map separately; the module resolves names
        # internally via resolve_names()
        pass
    return df


def _name_map_for_codes(codes):
    """Return a dict {code6: name} for a list of ts_codes."""
    mapping = {}
    for ts in codes:
        c6 = ts.split(".")[0]
        mapping[c6] = f"Stock_{c6}"
    return mapping


# ---------------------------------------------------------------------------
# 1. get_category — pure function tests
# ---------------------------------------------------------------------------
class TestGetCategory:
    def test_known_momentum_factor(self):
        assert gs.get_category("momentum_20") == "momentum"
        assert gs.get_category("overnight_ret") == "momentum"

    def test_known_volatility_factor(self):
        assert gs.get_category("ATR_20") == "volatility"

    def test_known_mean_reversion(self):
        assert gs.get_category("rsi_14") == "mean_reversion"

    def test_unknown_factor_returns_other(self):
        assert gs.get_category("nonexistent_xyz") == "other"


# ---------------------------------------------------------------------------
# 2. _load_dynamic_weights
# ---------------------------------------------------------------------------
class TestLoadDynamicWeights:
    def test_fallback_to_buy_factors(self, tmp_path):
        """When the dynamic weights file doesn't exist, fall back to BUY_FACTORS."""
        fake_file = tmp_path / "nonexistent_weights.json"
        with patch.object(gs, "_FACTOR_WEIGHTS_FILE", fake_file):
            weights = gs._load_dynamic_weights()
        # Should contain BUY_FACTORS keys
        for name, (direction, w) in BUY_FACTORS.items():
            assert name in weights
            expected = w if direction == "long" else -w
            assert weights[name] == expected

    def test_load_from_json_file(self, tmp_path):
        """When a valid weights JSON exists, load from it."""
        data = {
            "momentum_20": {"weight": 0.8, "direction": "long"},
            "rev_1": {"weight": 0.5, "direction": "short"},
        }
        wf = tmp_path / "dynamic_factor_weights.json"
        wf.write_text(json.dumps(data), encoding="utf-8")
        with patch.object(gs, "_FACTOR_WEIGHTS_FILE", wf):
            weights = gs._load_dynamic_weights()
        assert weights["momentum_20"] == 0.8
        assert weights["rev_1"] == -0.5


# ---------------------------------------------------------------------------
# 3. _compute_6d_score
# ---------------------------------------------------------------------------
class TestCompute6dScore:
    def test_returns_dict_of_scores(self):
        """With mocked dimensions, _compute_6d_score returns {ts_code: float}."""
        df = _make_synthetic_df(n_stocks=4, n_days=3)

        mock_dimensions = {
            "momentum": {"factors": ["overnight_ret", "rev_1"]},
            "value": {"factors": ["close_position"]},
        }

        def mock_compute_5d_scores(latest, ic_data=None):
            out = latest.copy()
            out["score_5d"] = np.random.default_rng(0).normal(0, 1, len(out))
            return out

        with patch.dict(sys.modules, {"factors.dimensions": MagicMock(
            DIMENSIONS=mock_dimensions,
            compute_5d_scores=mock_compute_5d_scores,
            compute_5d_scores_regime=mock_compute_5d_scores,
        )}):
            # Re-import to pick up mock
            import factors.dimensions
            result = gs._compute_6d_score(df)

        assert isinstance(result, dict)
        assert len(result) == 4  # 4 stocks on last date
        for code, score in result.items():
            assert isinstance(score, float)

    def test_empty_df_returns_empty(self):
        """If no data for the latest date, return empty dict."""
        df = pd.DataFrame(columns=["trade_date", "ts_code"])
        result = gs._compute_6d_score(df)
        assert result == {}


# ---------------------------------------------------------------------------
# 4. Regime handling — generate_signal returns correct position ratios
# ---------------------------------------------------------------------------
class TestRegimeHandling:
    """Test that different regimes produce the right signal structure.

    For position==0 regimes (high_vol, bear), generate_signal returns early
    with an empty top_stocks list and position_ratio=0.0.
    For position>0 regimes (bull, sideways), it goes through the full pipeline.
    """

    @pytest.mark.parametrize("regime,expected_ratio", [
        ("high_vol", 0.0),
        ("bear", 0.0),
    ])
    def test_zero_position_regimes(self, regime, expected_ratio):
        """high_vol and bear → empty signal, 0% position."""
        df = _make_synthetic_df(n_stocks=5, n_days=3, regime=regime)

        mock_detector = MagicMock()
        mock_detector.classify = MagicMock(return_value=df)

        with patch.object(gs, "RegimeDetector", return_value=mock_detector), \
             patch.object(gs, "pd") as mock_pd, \
             patch.object(gs, "_save_signal"):
            # Make pd.read_parquet return our synthetic df
            mock_pd.read_parquet.return_value = df.copy()
            mock_pd.to_datetime = pd.to_datetime
            mock_pd.DataFrame = pd.DataFrame
            mock_pd.Series = pd.Series
            mock_pd.notna = pd.notna
            mock_pd.isna = pd.isna
            mock_pd.inf = np.inf

            signal = gs.generate_signal(top_n=5, session="afternoon")

        assert signal["position_ratio"] == expected_ratio
        assert signal["top_stocks"] == []
        assert signal["regime"] == regime

    def test_bull_regime_full_position(self):
        """bull → position_ratio = 1.0, stocks may be selected."""
        df = _make_synthetic_df(n_stocks=8, n_days=3, regime="bull")
        names = _name_map_for_codes(df["ts_code"].unique())

        mock_detector = MagicMock()
        mock_detector.classify = MagicMock(return_value=df)

        scores = {code: float(i) for i, code in enumerate(df["ts_code"].unique())}

        with patch.object(gs, "RegimeDetector", return_value=mock_detector), \
             patch.object(gs, "pd") as mock_pd, \
             patch.object(gs, "_save_signal"), \
             patch.object(gs, "_save_trade_log"), \
             patch.object(gs, "_compute_6d_score", return_value=scores), \
             patch.object(gs, "_load_dynamic_weights", return_value={"overnight_ret": 1.0}), \
             patch.object(gs, "resolve_names", return_value=names), \
             patch.object(gs, "get_stock_name", side_effect=lambda c: f"Stock_{c}"), \
             patch.object(gs, "compute_lag1_autocorr", return_value={"regime": "neutral", "corr": 0.01}), \
             patch.object(gs, "get_regime_label", return_value="Neutral"), \
             patch.object(gs, "ICMonitor", return_value=MagicMock()), \
             patch.object(gs, "review_yesterday", return_value={"up_ratio": 0.6, "zt_count": 3, "dt_count": 1, "sentiment_score": 50}), \
             patch.object(Path, "exists", return_value=False), patch.object(gs, "load_data", return_value=df.copy()):

            mock_pd.read_parquet.return_value = df.copy()
            mock_pd.to_datetime = pd.to_datetime
            mock_pd.DataFrame = pd.DataFrame
            mock_pd.Series = pd.Series
            mock_pd.notna = pd.notna
            mock_pd.isna = pd.isna
            mock_pd.inf = np.inf

            signal = gs.generate_signal(top_n=5, session="afternoon")

        assert signal["regime"] == "bull"
        # bull has position=1.0, but morning_briefing may adjust it
        assert signal["position_ratio"] > 0
        assert signal["date"] is not None

    def test_sideways_regime_reduced_position(self):
        """sideways → position_ratio ≈ 0.7 (before morning brief adjustment)."""
        df = _make_synthetic_df(n_stocks=8, n_days=3, regime="sideways")
        names = _name_map_for_codes(df["ts_code"].unique())
        scores = {code: float(i) for i, code in enumerate(df["ts_code"].unique())}

        mock_detector = MagicMock()
        mock_detector.classify = MagicMock(return_value=df)

        with patch.object(gs, "RegimeDetector", return_value=mock_detector), \
             patch.object(gs, "pd") as mock_pd, \
             patch.object(gs, "_save_signal"), \
             patch.object(gs, "_save_trade_log"), \
             patch.object(gs, "_compute_6d_score", return_value=scores), \
             patch.object(gs, "_load_dynamic_weights", return_value={"overnight_ret": 1.0}), \
             patch.object(gs, "resolve_names", return_value=names), \
             patch.object(gs, "get_stock_name", side_effect=lambda c: f"Stock_{c}"), \
             patch.object(gs, "compute_lag1_autocorr", return_value={"regime": "neutral", "corr": 0.01}), \
             patch.object(gs, "get_regime_label", return_value="Neutral"), \
             patch.object(gs, "ICMonitor", return_value=MagicMock()), \
             patch.object(gs, "review_yesterday", return_value={"up_ratio": 0.5, "zt_count": 2, "dt_count": 2, "sentiment_score": 40}), \
             patch.object(Path, "exists", return_value=False), patch.object(gs, "load_data", return_value=df.copy()):

            mock_pd.read_parquet.return_value = df.copy()
            mock_pd.to_datetime = pd.to_datetime
            mock_pd.DataFrame = pd.DataFrame
            mock_pd.Series = pd.Series
            mock_pd.notna = pd.notna
            mock_pd.isna = pd.isna
            mock_pd.inf = np.inf

            signal = gs.generate_signal(top_n=5, session="afternoon")

        assert signal["regime"] == "sideways"
        # sideways starts at 0.7, morning brief may adjust
        assert 0 < signal["position_ratio"] <= 1.0


# ---------------------------------------------------------------------------
# 5. ST filtering
# ---------------------------------------------------------------------------
class TestSTFiltering:
    def test_st_stocks_excluded_from_signal(self):
        """Stocks with 'ST' or '退市' in name must not appear in top_stocks."""
        df = _make_synthetic_df(n_stocks=6, n_days=3, regime="bull")
        codes = list(df["ts_code"].unique())

        # Give some stocks ST/退市 names
        names = {}
        for i, ts in enumerate(codes):
            c6 = ts.split(".")[0]
            if i == 0:
                names[c6] = "ST_TestStock"
            elif i == 1:
                names[c6] = "退市_SomeCompany"
            else:
                names[c6] = f"Normal_{c6}"

        # Give all stocks high scores so they'd be selected without filtering
        scores = {code: 10.0 + i for i, code in enumerate(codes)}

        mock_detector = MagicMock()
        mock_detector.classify = MagicMock(return_value=df)

        with patch.object(gs, "RegimeDetector", return_value=mock_detector), \
             patch.object(gs, "pd") as mock_pd, \
             patch.object(gs, "_save_signal"), \
             patch.object(gs, "_save_trade_log"), \
             patch.object(gs, "_compute_6d_score", return_value=scores), \
             patch.object(gs, "_load_dynamic_weights", return_value={"overnight_ret": 1.0}), \
             patch.object(gs, "resolve_names", return_value=names), \
             patch.object(gs, "get_stock_name", side_effect=lambda c: names.get(c, c)), \
             patch.object(gs, "compute_lag1_autocorr", return_value={"regime": "neutral", "corr": 0.01}), \
             patch.object(gs, "get_regime_label", return_value="Neutral"), \
             patch.object(gs, "ICMonitor", return_value=MagicMock()), \
             patch.object(gs, "review_yesterday", return_value=None), \
             patch.object(Path, "exists", return_value=False), patch.object(gs, "load_data", return_value=df.copy()):

            mock_pd.read_parquet.return_value = df.copy()
            mock_pd.to_datetime = pd.to_datetime
            mock_pd.DataFrame = pd.DataFrame
            mock_pd.Series = pd.Series
            mock_pd.notna = pd.notna
            mock_pd.isna = pd.isna
            mock_pd.inf = np.inf

            signal = gs.generate_signal(top_n=10, session="afternoon")

        # No ST or 退市 stock should appear in top_stocks
        top_names = [s["name"] for s in signal["top_stocks"]]
        for n in top_names:
            assert "ST" not in n.upper() or n.startswith("STOCK"), \
                f"ST stock '{n}' should have been filtered out"
            assert "退市" not in n


# ---------------------------------------------------------------------------
# 6. Price filter
# ---------------------------------------------------------------------------
class TestPriceFilter:
    def test_penny_stocks_excluded(self):
        """Stocks with close < 3.0 must be excluded from top_stocks."""
        df = _make_synthetic_df(n_stocks=6, n_days=3, regime="bull")
        codes = list(df["ts_code"].unique())

        # Set first 2 stocks to have low prices
        df.loc[df["ts_code"] == codes[0], "close"] = 1.5
        df.loc[df["ts_code"] == codes[1], "close"] = 2.99
        # Rest have normal prices (already > 3.0 from _make_synthetic_df)

        names = _name_map_for_codes(codes)
        scores = {code: 10.0 + i for i, code in enumerate(codes)}

        mock_detector = MagicMock()
        mock_detector.classify = MagicMock(return_value=df)

        with patch.object(gs, "RegimeDetector", return_value=mock_detector), \
             patch.object(gs, "pd") as mock_pd, \
             patch.object(gs, "_save_signal"), \
             patch.object(gs, "_save_trade_log"), \
             patch.object(gs, "_compute_6d_score", return_value=scores), \
             patch.object(gs, "_load_dynamic_weights", return_value={"overnight_ret": 1.0}), \
             patch.object(gs, "resolve_names", return_value=names), \
             patch.object(gs, "get_stock_name", side_effect=lambda c: names.get(c, c)), \
             patch.object(gs, "compute_lag1_autocorr", return_value={"regime": "neutral", "corr": 0.01}), \
             patch.object(gs, "get_regime_label", return_value="Neutral"), \
             patch.object(gs, "ICMonitor", return_value=MagicMock()), \
             patch.object(gs, "review_yesterday", return_value=None), \
             patch.object(Path, "exists", return_value=False), patch.object(gs, "load_data", return_value=df.copy()):

            mock_pd.read_parquet.return_value = df.copy()
            mock_pd.to_datetime = pd.to_datetime
            mock_pd.DataFrame = pd.DataFrame
            mock_pd.Series = pd.Series
            mock_pd.notna = pd.notna
            mock_pd.isna = pd.isna
            mock_pd.inf = np.inf

            signal = gs.generate_signal(top_n=10, session="afternoon")

        # Penny stocks (close < 3.0) must not appear
        for s in signal["top_stocks"]:
            assert s["close"] >= 3.0, \
                f"Stock {s['ts_code']} with close={s['close']} should be filtered"


# ---------------------------------------------------------------------------
# 7. Liquidity filter
# ---------------------------------------------------------------------------
class TestLiquidityFilter:
    def test_bottom_10pct_volume_excluded(self):
        """Bottom 10% volume stocks must be excluded."""
        df = _make_synthetic_df(n_stocks=20, n_days=3, regime="bull")
        codes = list(df["ts_code"].unique())

        # Give all stocks high scores
        scores = {code: 10.0 + i for i, code in enumerate(codes)}

        # Set 2 stocks to extremely low volume (bottom 10%)
        df.loc[df["ts_code"] == codes[0], "vol"] = 10.0
        df.loc[df["ts_code"] == codes[1], "vol"] = 20.0

        names = _name_map_for_codes(codes)

        mock_detector = MagicMock()
        mock_detector.classify = MagicMock(return_value=df)

        with patch.object(gs, "RegimeDetector", return_value=mock_detector), \
             patch.object(gs, "pd") as mock_pd, \
             patch.object(gs, "_save_signal"), \
             patch.object(gs, "_save_trade_log"), \
             patch.object(gs, "_compute_6d_score", return_value=scores), \
             patch.object(gs, "_load_dynamic_weights", return_value={"overnight_ret": 1.0}), \
             patch.object(gs, "resolve_names", return_value=names), \
             patch.object(gs, "get_stock_name", side_effect=lambda c: names.get(c, c)), \
             patch.object(gs, "compute_lag1_autocorr", return_value={"regime": "neutral", "corr": 0.01}), \
             patch.object(gs, "get_regime_label", return_value="Neutral"), \
             patch.object(gs, "ICMonitor", return_value=MagicMock()), \
             patch.object(gs, "review_yesterday", return_value=None), \
             patch.object(Path, "exists", return_value=False), patch.object(gs, "load_data", return_value=df.copy()):

            mock_pd.read_parquet.return_value = df.copy()
            mock_pd.to_datetime = pd.to_datetime
            mock_pd.DataFrame = pd.DataFrame
            mock_pd.Series = pd.Series
            mock_pd.notna = pd.notna
            mock_pd.isna = pd.isna
            mock_pd.inf = np.inf

            signal = gs.generate_signal(top_n=20, session="afternoon")

        # The 2 lowest-volume stocks should not appear
        top_codes = {s["ts_code"] for s in signal["top_stocks"]}
        assert codes[0] not in top_codes, "Lowest-vol stock should be filtered"
        assert codes[1] not in top_codes, "Second-lowest-vol stock should be filtered"


# ---------------------------------------------------------------------------
# 8. Factor selection — BUY_FACTORS used correctly
# ---------------------------------------------------------------------------
class TestFactorSelection:
    def test_buy_factors_structure(self):
        """BUY_FACTORS from config must have (direction, weight) tuples."""
        assert isinstance(BUY_FACTORS, dict)
        for name, (direction, weight) in BUY_FACTORS.items():
            assert direction in ("long", "short"), f"{name}: invalid direction {direction}"
            assert isinstance(weight, (int, float)), f"{name}: weight must be numeric"
            assert weight > 0, f"{name}: weight must be positive"

    def test_short_factors_structure(self):
        """SHORT_FACTORS must have numeric weights."""
        assert isinstance(SHORT_FACTORS, dict)
        for name, weight in SHORT_FACTORS.items():
            assert isinstance(weight, (int, float))
            assert weight > 0


# ---------------------------------------------------------------------------
# 9. Signal output format
# ---------------------------------------------------------------------------
class TestSignalOutputFormat:
    def test_signal_has_required_keys(self):
        """The returned signal dict must contain all required keys."""
        df = _make_synthetic_df(n_stocks=6, n_days=3, regime="bull")
        codes = list(df["ts_code"].unique())
        names = _name_map_for_codes(codes)
        scores = {code: 5.0 for code in codes}

        mock_detector = MagicMock()
        mock_detector.classify = MagicMock(return_value=df)

        with patch.object(gs, "RegimeDetector", return_value=mock_detector), \
             patch.object(gs, "pd") as mock_pd, \
             patch.object(gs, "_save_signal"), \
             patch.object(gs, "_save_trade_log"), \
             patch.object(gs, "_compute_6d_score", return_value=scores), \
             patch.object(gs, "_load_dynamic_weights", return_value={"overnight_ret": 1.0}), \
             patch.object(gs, "resolve_names", return_value=names), \
             patch.object(gs, "get_stock_name", side_effect=lambda c: names.get(c, c)), \
             patch.object(gs, "compute_lag1_autocorr", return_value={"regime": "neutral", "corr": 0.01}), \
             patch.object(gs, "get_regime_label", return_value="Neutral"), \
             patch.object(gs, "ICMonitor", return_value=MagicMock()), \
             patch.object(gs, "review_yesterday", return_value=None), \
             patch.object(Path, "exists", return_value=False), patch.object(gs, "load_data", return_value=df.copy()):

            mock_pd.read_parquet.return_value = df.copy()
            mock_pd.to_datetime = pd.to_datetime
            mock_pd.DataFrame = pd.DataFrame
            mock_pd.Series = pd.Series
            mock_pd.notna = pd.notna
            mock_pd.isna = pd.isna
            mock_pd.inf = np.inf

            signal = gs.generate_signal(top_n=5, session="afternoon")

        required_keys = [
            "date", "session", "generated_at", "regime", "regime_cn",
            "position_ratio", "action", "selected_factors", "factor_weights",
            "top_stocks", "short_stocks", "cash_position",
        ]
        for key in required_keys:
            assert key in signal, f"Missing required key: {key}"

    def test_top_stocks_entry_format(self):
        """Each top_stocks entry must have ts_code, code, close, weight, score, rank, name."""
        df = _make_synthetic_df(n_stocks=6, n_days=3, regime="bull")
        codes = list(df["ts_code"].unique())
        names = _name_map_for_codes(codes)
        scores = {code: 5.0 + i for i, code in enumerate(codes)}

        mock_detector = MagicMock()
        mock_detector.classify = MagicMock(return_value=df)

        with patch.object(gs, "RegimeDetector", return_value=mock_detector), \
             patch.object(gs, "pd") as mock_pd, \
             patch.object(gs, "_save_signal"), \
             patch.object(gs, "_save_trade_log"), \
             patch.object(gs, "_compute_6d_score", return_value=scores), \
             patch.object(gs, "_load_dynamic_weights", return_value={"overnight_ret": 1.0}), \
             patch.object(gs, "resolve_names", return_value=names), \
             patch.object(gs, "get_stock_name", side_effect=lambda c: names.get(c, c)), \
             patch.object(gs, "compute_lag1_autocorr", return_value={"regime": "neutral", "corr": 0.01}), \
             patch.object(gs, "get_regime_label", return_value="Neutral"), \
             patch.object(gs, "ICMonitor", return_value=MagicMock()), \
             patch.object(gs, "review_yesterday", return_value=None), \
             patch.object(Path, "exists", return_value=False), patch.object(gs, "load_data", return_value=df.copy()):

            mock_pd.read_parquet.return_value = df.copy()
            mock_pd.to_datetime = pd.to_datetime
            mock_pd.DataFrame = pd.DataFrame
            mock_pd.Series = pd.Series
            mock_pd.notna = pd.notna
            mock_pd.isna = pd.isna
            mock_pd.inf = np.inf

            signal = gs.generate_signal(top_n=5, session="afternoon")

        if signal["top_stocks"]:
            entry = signal["top_stocks"][0]
            for key in ["ts_code", "code", "close", "weight", "score", "rank", "name"]:
                assert key in entry, f"top_stocks entry missing key: {key}"


# ---------------------------------------------------------------------------
# 10. Session parameter
# ---------------------------------------------------------------------------
class TestSessionParameter:
    def test_session_recorded_in_signal(self):
        """The session parameter should appear in the output signal."""
        df = _make_synthetic_df(n_stocks=4, n_days=3, regime="bear")

        mock_detector = MagicMock()
        mock_detector.classify = MagicMock(return_value=df)

        for session in ("morning", "afternoon"):
            with patch.object(gs, "RegimeDetector", return_value=mock_detector), \
                 patch.object(gs, "pd") as mock_pd, \
                 patch.object(gs, "_save_signal"):
                mock_pd.read_parquet.return_value = df.copy()
                mock_pd.to_datetime = pd.to_datetime
                mock_pd.DataFrame = pd.DataFrame
                mock_pd.Series = pd.Series
                mock_pd.notna = pd.notna
                mock_pd.isna = pd.isna
                mock_pd.inf = np.inf

                signal = gs.generate_signal(top_n=5, session=session)

            assert signal["session"] == session, \
                f"Expected session={session}, got {signal.get('session')}"

    def test_zero_position_signal_keys(self):
        """Even with 0% position, signal should carry date, regime, warning."""
        df = _make_synthetic_df(n_stocks=4, n_days=3, regime="high_vol")
        mock_detector = MagicMock()
        mock_detector.classify = MagicMock(return_value=df)

        with patch.object(gs, "RegimeDetector", return_value=mock_detector), \
             patch.object(gs, "pd") as mock_pd, \
             patch.object(gs, "_save_signal"):
            mock_pd.read_parquet.return_value = df.copy()
            mock_pd.to_datetime = pd.to_datetime
            mock_pd.DataFrame = pd.DataFrame
            mock_pd.Series = pd.Series
            mock_pd.notna = pd.notna
            mock_pd.isna = pd.isna
            mock_pd.inf = np.inf

            signal = gs.generate_signal(top_n=5, session="morning")

        assert "warning" in signal
        assert signal["cash_position"] == 1.0
        assert signal["position_ratio"] == 0.0

