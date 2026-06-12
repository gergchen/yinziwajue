# -*- coding: utf-8 -*-
"""SectorFlowAnalyzer – classify stocks into sectors and analyse fund flow."""
from __future__ import annotations


class SectorFlowAnalyzer:
    """Classify stocks by sector, compute sector-level flow metrics, and
    compare individual stock performance against its sector."""

    # Hardcoded sector map: sector_name -> list of stock codes
    _SECTOR_MAP: dict[str, list[str]] = {
        "banking": ["000001", "600000", "600016", "601166", "601398", "601988"],
        "baijiu": ["600519", "000858", "000568"],
        "new_energy": ["300750", "002594", "601012"],
        "insurance": ["601318", "601628"],
        "real_estate": ["000002", "600048"],
        "consumer": ["000651"],
        "tech": ["002230", "300059", "002415"],
        "healthcare": ["300015"],
    }

    # Code-prefix fallback when code is not in _SECTOR_MAP
    _CODE_SECTOR: dict[str, str] = {
        "688": "tech_star",
        "300": "chinext",
        "601": "large_cap",
        "600": "main_board",
        "000": "sz_main",
        "002": "sme",
    }

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------

    def _build_reverse_map(self) -> dict[str, str]:
        """Build code -> sector lookup from _SECTOR_MAP."""
        return {code: sector for sector, codes in self._SECTOR_MAP.items() for code in codes}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def classify_sector(self, code: str) -> str:
        """Return the sector name for *code*.

        Looks up ``_SECTOR_MAP`` first; falls back to ``_CODE_SECTOR``
        prefix matching.  Returns ``"other"`` when nothing matches.
        """
        reverse = self._build_reverse_map()
        if code in reverse:
            return reverse[code]
        for prefix, sector in self._CODE_SECTOR.items():
            if code.startswith(prefix):
                return sector
        return "other"

    def analyze_sector(self, stocks: list[dict]) -> dict:
        """Analyse a list of stock dicts belonging to ONE sector.

        Each stock dict must contain ``"change"`` and ``"volume"`` keys.

        Returns
        -------
        dict
            ``sector_change``  – average change across stocks
            ``flow_direction`` – ``"inflow"`` / ``"outflow"`` / ``"neutral"``
            ``stock_count``    – number of stocks
            ``avg_volume``     – average volume
        """
        if not stocks:
            return {
                "sector_change": 0.0,
                "flow_direction": "neutral",
                "stock_count": 0,
                "avg_volume": 0.0,
            }

        changes = [s["change"] for s in stocks]
        volumes = [s["volume"] for s in stocks]
        avg_change = sum(changes) / len(changes)
        avg_volume = sum(volumes) / len(volumes)

        if avg_change > 0.5:
            flow = "inflow"
        elif avg_change < -0.5:
            flow = "outflow"
        else:
            flow = "neutral"

        return {
            "sector_change": avg_change,
            "flow_direction": flow,
            "stock_count": len(stocks),
            "avg_volume": avg_volume,
        }

    def compare_stock_to_sector(self, stock_change: float, sector_change: float) -> str:
        """Compare individual stock change to sector average.

        Returns ``"stronger"`` if the stock beats the sector by more than 1.0,
        ``"weaker"`` if it lags by more than 1.0, else ``"inline"``.
        """
        diff = stock_change - sector_change
        if diff >= 1.0:
            return "stronger"
        elif diff <= -1.0:
            return "weaker"
        return "inline"

    def analyze_all_sectors(self, stock_data: list[dict]) -> dict:
        """Group *stock_data* by sector and compute metrics for each.

        Each stock dict must contain ``"code"``, ``"change"`` and ``"volume"``.
        The function mutates each stock dict by adding a ``"vs_sector"`` key
        that shows how the stock compares to its sector average.

        Returns
        -------
        dict
            Mapping of sector_name -> metrics dict (from :meth:`analyze_sector`).
        """
        # Group by sector
        sector_stocks: dict[str, list[dict]] = {}
        for stock in stock_data:
            sector = self.classify_sector(stock["code"])
            sector_stocks.setdefault(sector, []).append(stock)

        results: dict[str, dict] = {}
        for sector, stocks in sector_stocks.items():
            metrics = self.analyze_sector(stocks)
            results[sector] = metrics
            for stock in stocks:
                stock["vs_sector"] = self.compare_stock_to_sector(
                    stock["change"], metrics["sector_change"]
                )

        return results

