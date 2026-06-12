"""
portfolio/exposure.py - 组合暴露分析
============================================================
分析当前持仓的:
  1. 因子集中度 (Herfindahl指数)
  2. 行业集中度
  3. 单因子暴露风险

用法:
  from portfolio.exposure import PortfolioExposure
  pe = PortfolioExposure()
  report = pe.analyze(holdings_csv, df, selected_factors, factor_weights)
============================================================
"""
import pandas as pd
import numpy as np
from pathlib import Path
from typing import Dict, List, Optional

PROJECT_ROOT = Path(__file__).parent.parent
HOLDINGS_FILE = PROJECT_ROOT / "data" / "portfolio_holdings.csv"

# 行业映射 (按代码前缀粗分, 精确需要申万行业数据)
# 这是粗粒度分类, 后续可接入真实行业数据
SECTOR_PREFIX_MAP = {
    # 按代码段粗分 — 仅供集中度参考
    "600": "沪主板-传统",
    "601": "沪主板-大盘",
    "603": "沪主板-中小",
    "605": "沪主板-中小",
    "000": "深主板-传统",
    "001": "深主板-传统",
    "002": "中小板",
    "003": "中小板",
    "300": "创业板",
    "301": "创业板",
    "688": "科创板",
    "689": "科创板",
}


class PortfolioExposure:
    """组合暴露分析器。"""

    def __init__(self, holdings_file: Path = HOLDINGS_FILE):
        self.holdings_file = holdings_file

    def analyze(
        self,
        holdings_csv: Optional[pd.DataFrame] = None,
        df: Optional[pd.DataFrame] = None,
        selected_factors: Optional[List[str]] = None,
        factor_weights: Optional[Dict[str, float]] = None,
    ) -> dict:
        """
        分析组合暴露。

        参数
        ----------
        holdings_csv      : 持仓DataFrame (code, name, qty, cost_price, ...)
                           不传则从 portfolio_holdings.csv 读取
        df                : 全市场数据 (含 ts_code + 各因子列)
        selected_factors  : 当前选股使用的因子列表
        factor_weights    : 因子权重 {name: weight}

        返回
        -------
        dict: {
            holdings_count, sector_exposure, factor_exposure,
            concentration_warnings, summary
        }
        """
        # 加载持仓
        if holdings_csv is None:
            if not self.holdings_file.exists():
                return {"error": "持仓文件不存在", "holdings_count": 0}
            holdings_csv = pd.read_csv(self.holdings_file)

        if holdings_csv.empty:
            return {"error": "持仓为空", "holdings_count": 0}

        result = {
            "holdings_count": len(holdings_csv),
            "stocks": [],
            "sector_exposure": {},
            "factor_exposure": {},
            "concentration_warnings": [],
            "summary": "",
        }

        # 1. 行业暴露
        sector_weights = {}
        for _, row in holdings_csv.iterrows():
            code = str(row.get("code", "")).zfill(6)
            name = row.get("name", "")
            sector = self._get_sector(code)
            weight = float(row.get("qty", 0))  # 粗略用股数代替, 精确需要市值
            sector_weights[sector] = sector_weights.get(sector, 0) + weight

        # 归一化
        total_weight = sum(sector_weights.values()) or 1
        sector_pct = {k: round(v / total_weight * 100, 1) for k, v in sector_weights.items()}
        result["sector_exposure"] = sector_pct

        # 行业集中度 (Herfindahl)
        sector_hhi = sum((v / total_weight) ** 2 for v in sector_weights.values())
        result["sector_hhi"] = round(sector_hhi, 4)

        if sector_hhi > 0.25:
            result["concentration_warnings"].append(
                f"行业集中度过高: HHI={sector_hhi:.3f} (>0.25), "
                f"集中在 {max(sector_pct, key=sector_pct.get)}"
            )

        # 2. 因子暴露 (需要全市场数据)
        if df is not None and selected_factors and factor_weights:
            factor_exposure = self._calc_factor_exposure(
                holdings_csv, df, selected_factors, factor_weights
            )
            result["factor_exposure"] = factor_exposure

            # 因子集中度检查
            if factor_exposure:
                max_factor = max(factor_exposure, key=lambda k: abs(factor_exposure[k]["avg_contribution"]))
                max_pct = factor_exposure[max_factor]["pct_of_total"]
                if max_pct > 50:
                    result["concentration_warnings"].append(
                        f"因子暴露集中: {max_factor} 占总暴露的 {max_pct:.0f}% (>50%)"
                    )

        # 3. 汇总
        warnings = result["concentration_warnings"]
        if warnings:
            result["summary"] = f"⚠️ {len(warnings)} 个风险警告: " + "; ".join(warnings)
        else:
            result["summary"] = "✅ 组合暴露分散, 无集中度风险"

        # 打印报告
        self._print_report(result)

        return result

    def _get_sector(self, code: str) -> str:
        """根据代码前缀获取粗略行业分类。"""
        for prefix, sector in SECTOR_PREFIX_MAP.items():
            if code.startswith(prefix):
                return sector
        return "其他"

    def _calc_factor_exposure(self, holdings_csv, df, selected_factors, factor_weights):
        """计算持仓的因子暴露。"""
        if df is None or df.empty:
            return {}

        # 获取最新一天数据
        last_date = df["trade_date"].max()
        df_latest = df[df["trade_date"] == last_date].set_index("ts_code")

        # 持仓代码映射
        codes = [str(row.get("code", "")).zfill(6) for _, row in holdings_csv.iterrows()]
        # 转换为 ts_code 格式
        ts_codes = []
        for c in codes:
            if c.startswith(("0", "3")):
                ts_codes.append(f"{c}.SZ")
            else:
                ts_codes.append(f"{c}.SH")

        # 找到持仓在最新数据中的行
        held = df_latest[df_latest.index.isin(ts_codes)]
        if held.empty:
            return {}

        # 计算每个因子的暴露
        all_stocks_mean = df_latest[selected_factors].mean()
        all_stocks_std = df_latest[selected_factors].std() + 1e-10

        factor_exposure = {}
        for col in selected_factors:
            if col not in held.columns:
                continue
            w = factor_weights.get(col, 0)
            if w == 0:
                continue

            # 持仓在该因子上的平均z-score
            held_z = ((held[col] - all_stocks_mean[col]) / all_stocks_std[col]).mean()
            contribution = held_z * w

            factor_exposure[col] = {
                "avg_z_score": round(float(held_z), 4),
                "weight": round(float(w), 4),
                "avg_contribution": round(float(contribution), 4),
                "direction": "long" if w > 0 else "short",
            }

        # 计算各因子贡献占比
        total_abs = sum(abs(v["avg_contribution"]) for v in factor_exposure.values()) or 1
        for name in factor_exposure:
            factor_exposure[name]["pct_of_total"] = round(
                abs(factor_exposure[name]["avg_contribution"]) / total_abs * 100, 1
            )

        return factor_exposure

    def _print_report(self, result):
        """打印暴露分析报告。"""
        print(f"\n  {'='*55}")
        print(f"  组合暴露分析")
        print(f"  {'='*55}")
        print(f"  持仓数量: {result['holdings_count']}")

        # 行业暴露
        if result.get("sector_exposure"):
            print(f"\n  行业分布:")
            for sector, pct in sorted(result["sector_exposure"].items(),
                                       key=lambda x: x[1], reverse=True):
                bar = "█" * int(pct / 5)
                print(f"    {sector:<14} {pct:>5.1f}% {bar}")
            print(f"  行业HHI: {result.get('sector_hhi', 0):.4f}")

        # 因子暴露
        if result.get("factor_exposure"):
            print(f"\n  因子暴露 (持仓 vs 全市场):")
            for name, info in sorted(
                result["factor_exposure"].items(),
                key=lambda x: abs(x[1]["avg_contribution"]),
                reverse=True,
            ):
                contrib = info["avg_contribution"]
                pct = info["pct_of_total"]
                direction = "↑" if contrib > 0 else "↓"
                print(f"    {name:<22} z={info['avg_z_score']:+.2f} "
                      f"w={info['weight']:.2f} "
                      f"contrib={contrib:+.4f} {direction} ({pct:.0f}%)")

        # 警告
        warnings = result.get("concentration_warnings", [])
        if warnings:
            print(f"\n  ⚠️ 风险警告:")
            for w in warnings:
                print(f"    - {w}")
        else:
            print(f"\n  ✅ 组合暴露分散, 无集中度风险")

        print(f"  {'='*55}")
