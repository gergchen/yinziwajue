# -*- coding: utf-8 -*-
"""PortfolioAttributor – factor exposure, concentration, and PnL attribution."""
from __future__ import annotations


class PortfolioAttributor:
    """Compute portfolio-level factor exposure, concentration (HHI),
    and PnL attribution across factor dimensions."""

    # ------------------------------------------------------------------
    # factor exposure
    # ------------------------------------------------------------------

    def compute_exposure(self, holdings: list[dict]) -> dict:
        """Compute weighted factor exposure and normalise so the sum is 1.0.

        Parameters
        ----------
        holdings : list[dict]
            Each holding has *weight* (float) and *factors*
            (dict[str, float] mapping factor name -> value).

        Returns
        -------
        dict[str, float]
            Factor name -> normalised exposure (sum == 1.0).
        """
        if not holdings:
            return {}

        # Weighted sum of |factor_value| * weight for each factor
        raw: dict[str, float] = {}
        for h in holdings:
            w = h["weight"]
            for factor, value in h["factors"].items():
                raw[factor] = raw.get(factor, 0.0) + abs(value) * w

        total = sum(raw.values())
        if total == 0:
            # All zero – distribute equally
            n = len(raw)
            return {k: round(1.0 / n, 6) for k in raw} if n else {}

        return {k: round(v / total, 6) for k, v in raw.items()}

    # ------------------------------------------------------------------
    # concentration (HHI)
    # ------------------------------------------------------------------

    def compute_concentration(self, weights: list[float]) -> float:
        """Return the Herfindahl-Hirschman Index (HHI) of portfolio weights.

        HHI = sum(w_i^2).  Range: 1/N (equal weight) to 1.0 (single stock).

        Returns
        -------
        float
            HHI rounded to 4 decimal places.
        """
        return round(sum(w * w for w in weights), 4)

    # ------------------------------------------------------------------
    # PnL attribution
    # ------------------------------------------------------------------

    def compute_pnl_attribution(self, holdings: list[dict]) -> dict:
        """Attribute PnL proportionally to factor strength.

        For each holding, the holding's pnl is split across factors in
        proportion to each factor's value relative to the sum of absolute
        factor values for that holding.

        Parameters
        ----------
        holdings : list[dict]
            Each holding has *pnl* (float) and *factors*
            (dict[str, float]).

        Returns
        -------
        dict[str, float]
            Factor name -> attributed PnL, rounded to 2 decimals.
        """
        if not holdings:
            return {}

        result: dict[str, float] = {}
        for h in holdings:
            pnl = h["pnl"]
            factors = h["factors"]
            total_strength = sum(abs(v) for v in factors.values())
            if total_strength == 0:
                continue
            for factor, value in factors.items():
                share = abs(value) / total_strength
                result[factor] = result.get(factor, 0.0) + pnl * share

        return {k: round(v, 2) for k, v in result.items()}
