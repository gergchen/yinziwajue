# -*- coding: utf-8 -*-
"""Tests for PortfolioAttributor."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from analysis.portfolio_attribution import PortfolioAttributor


@pytest.fixture
def attributor():
    return PortfolioAttributor()


class TestComputeExposure:
    """test_factor_exposure: Holdings with weights and factor values -> weighted exposure that sums to ~1.0."""

    def test_factor_exposure(self, attributor):
        holdings = [
            {"weight": 0.5, "factors": {"momentum": 0.8, "value": 0.6}},
            {"weight": 0.3, "factors": {"momentum": 0.4, "value": 0.9}},
            {"weight": 0.2, "factors": {"momentum": 0.6, "value": 0.3}},
        ]
        result = attributor.compute_exposure(holdings)

        assert set(result.keys()) == {"momentum", "value"}
        assert sum(result.values()) == pytest.approx(1.0, abs=0.01)
        assert all(v >= 0 for v in result.values())


class TestComputeConcentration:
    """test_concentration: Equal weights -> low HHI, concentrated weights -> high HHI."""

    def test_concentration_equal_weights(self, attributor):
        weights = [0.2, 0.2, 0.2, 0.2, 0.2]
        result = attributor.compute_concentration(weights)
        assert result == pytest.approx(0.2, abs=0.01)

    def test_concentration_concentrated_weights(self, attributor):
        weights = [0.45, 0.45, 0.10]
        result = attributor.compute_concentration(weights)
        assert result > 0.3
        assert result == pytest.approx(0.415, abs=0.01)


class TestComputePnlAttribution:
    """test_pnl_attribution: Pnl attributed proportionally to factor strength."""

    def test_pnl_attribution_basic(self, attributor):
        holdings = [
            {"pnl": 100.0, "factors": {"momentum": 0.6, "value": 0.4}},
            {"pnl": -50.0, "factors": {"momentum": 0.3, "value": 0.7}},
        ]
        result = attributor.compute_pnl_attribution(holdings)

        assert set(result.keys()) == {"momentum", "value"}
        # momentum: 100 * 0.6/1.0 + (-50) * 0.3/1.0 = 60 - 15 = 45.0
        assert result["momentum"] == pytest.approx(45.0, abs=0.01)
        # value: 100 * 0.4/1.0 + (-50) * 0.7/1.0 = 40 - 35 = 5.0
        assert result["value"] == pytest.approx(5.0, abs=0.01)
