"""
evaluation/ic_monitor.py - 因子IC衰减监控 + 自动淘汰
============================================================
核心功能:
  1. 每日计算每个因子的滚动IC (20日均值)
  2. 检测IC衰减趋势 (60日线性回归斜率)
  3. 统计连续低于阈值的天数
  4. 输出判定: keep / reduce / eliminate
  5. 持久化IC历史到JSON，供复盘和可视化

判定规则:
  KEEP:     20日IC均值 > 0.015 且 趋势斜率 > -0.0005
  REDUCE:   20日IC均值 > 0 或 连续低于阈值 < 20天  - 权重减半
  ELIMINATE: 20日IC均值 <= 0 且 连续低于阈值 >= 20天 - 权重归零

用法:
  from evaluation.ic_monitor import ICMonitor
  monitor = ICMonitor()
  report = monitor.evaluate_all(df, factor_names)
  weights = monitor.get_adjusted_weights(base_weights)
============================================================
"""
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).parent.parent
IC_HISTORY_FILE = PROJECT_ROOT / "data" / "factor_ic_history.json"

# 阈值配置
IC_MEAN_THRESHOLD = 0.015       # 20日IC均值最低门槛
IC_DECAY_SLOPE_THRESHOLD = -0.0005  # 60日斜率低于此值视为衰减
CONSECUTIVE_BELOW_LIMIT = 20    # 连续低于阈值天数上限 - 淘汰
MIN_IC_SAMPLES = 30             # 至少需要30天IC数据才能判定


class ICMonitor:
    """因子IC衰减监控器。"""

    def __init__(self, history_file: Path = IC_HISTORY_FILE):
        self.history_file = history_file
        self.history = self._load_history()

    # =========================================================
    #  核心评估
    # =========================================================

    def evaluate_factor(
        self,
        ic_series: pd.Series,
        factor_name: str,
    ) -> dict:
        """
        评估单个因子的IC健康状态。

        参数
        ----------
        ic_series    : 日频IC序列 (index=date, value=IC)
        factor_name  : 因子名

        返回
        -------
        dict: {
            factor, ic_mean_20d, ic_slope_60d, consecutive_below,
            verdict, reason, score
        }
        """
        if ic_series is None or len(ic_series.dropna()) < MIN_IC_SAMPLES:
            return {
                "factor": factor_name,
                "ic_mean_20d": None,
                "ic_slope_60d": None,
                "consecutive_below": None,
                "verdict": "insufficient_data",
                "reason": f"IC样本不足 ({len(ic_series) if ic_series is not None else 0} < {MIN_IC_SAMPLES})",
                "score": 0,
            }

        arr = ic_series.dropna().sort_index()

        # 1. 20日滚动IC均值 (最新值)
        rolling_20 = arr.rolling(20, min_periods=10).mean()
        ic_mean_20d = float(rolling_20.iloc[-1]) if len(rolling_20) > 0 else 0.0

        # 2. 60日IC趋势斜率 (线性回归)
        recent_60 = arr.tail(60)
        ic_slope_60d = self._calc_slope(recent_60)

        # 3. 连续低于阈值天数
        below_mask = arr < IC_MEAN_THRESHOLD
        consecutive_below = self._count_consecutive_true(below_mask)

        # 4. 综合评分 (0-100)
        score = self._calc_score(ic_mean_20d, ic_slope_60d, consecutive_below, arr)

        # 5. 判定
        verdict, reason = self._judge(
            ic_mean_20d, ic_slope_60d, consecutive_below, len(arr)
        )

        result = {
            "factor": factor_name,
            "ic_mean_20d": round(ic_mean_20d, 6),
            "ic_slope_60d": round(ic_slope_60d, 8),
            "consecutive_below": consecutive_below,
            "verdict": verdict,
            "reason": reason,
            "score": round(score, 1),
            "evaluated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }

        # 持久化到历史
        self._append_history(factor_name, result)

        return result

    def evaluate_all(
        self,
        df: pd.DataFrame,
        factor_names: List[str],
    ) -> pd.DataFrame:
        """
        批量评估所有因子。

        参数
        ----------
        df           : 含 trade_date, ts_code, next_return + 各因子列的DataFrame
        factor_names : 要评估的因子名列表

        返回
        -------
        DataFrame: 每行一个因子的评估结果
        """
        from evaluation.ic import calc_daily_ic_series

        results = []
        for name in factor_names:
            if name not in df.columns:
                results.append({
                    "factor": name, "verdict": "missing_data",
                    "reason": "因子列不存在", "score": 0,
                })
                continue

            try:
                ic_series = calc_daily_ic_series(df, name, "next_return")
                result = self.evaluate_factor(ic_series, name)
                results.append(result)
            except Exception as e:
                results.append({
                    "factor": name, "verdict": "error",
                    "reason": str(e), "score": 0,
                })

        report = pd.DataFrame(results)

        # 打印摘要
        self._print_summary(report)

        return report

    # =========================================================
    #  权重调整 — 直接对接 generate_signal.py
    # =========================================================

    def get_adjusted_weights(
        self,
        base_weights: Dict[str, tuple],
        ic_report: Optional[pd.DataFrame] = None,
    ) -> Dict[str, tuple]:
        """
        根据IC监控结果调整因子权重。

        参数
        ----------
        base_weights : config.BUY_FACTORS 格式 {name: (direction, weight)}
        ic_report    : evaluate_all() 的输出 (可选，不传则用历史记录)

        返回
        -------
        调整后的权重字典，格式同 base_weights
        """
        adjusted = {}

        for name, (direction, weight) in base_weights.items():
            verdict = self._get_verdict(name, ic_report)

            if verdict == "eliminate":
                adjusted[name] = (direction, 0.0)
            elif verdict == "reduce":
                adjusted[name] = (direction, weight * 0.5)
            else:
                adjusted[name] = (direction, weight)

        return adjusted

    # =========================================================
    #  内部方法
    # =========================================================

    def _judge(self, ic_mean_20d, ic_slope_60d, consecutive_below, total_samples):
        """判定因子状态。"""
        # ELIMINATE: IC为负且长期低于阈值
        if ic_mean_20d <= 0 and consecutive_below >= CONSECUTIVE_BELOW_LIMIT:
            return "eliminate", (
                f"IC均值={ic_mean_20d:.4f}<=0, "
                f"连续{consecutive_below}天低于阈值"
            )

        # REDUCE: IC偏弱或趋势下行
        if ic_mean_20d < IC_MEAN_THRESHOLD:
            return "reduce", (
                f"IC均值={ic_mean_20d:.4f}<{IC_MEAN_THRESHOLD}, "
                f"低于健康门槛"
            )
        if ic_slope_60d < IC_DECAY_SLOPE_THRESHOLD:
            return "reduce", (
                f"IC趋势斜率={ic_slope_60d:.6f}<{IC_DECAY_SLOPE_THRESHOLD}, "
                f"衰减中"
            )

        # KEEP
        return "keep", (
            f"IC均值={ic_mean_20d:.4f}, "
            f"斜率={ic_slope_60d:.6f}, 状态健康"
        )

    def _calc_score(self, ic_mean_20d, ic_slope_60d, consecutive_below, ic_arr):
        """综合评分 0-100。"""
        # IC均值贡献 (0-40分)
        ic_score = min(40, max(0, ic_mean_20d * 1000))

        # 趋势贡献 (0-30分): 斜率>0 满分, 斜率<-0.002 零分
        trend_score = max(0, min(30, (ic_slope_60d + 0.002) / 0.004 * 30))

        # 稳定性贡献 (0-30分): 胜率 + 连续低于阈值惩罚
        win_rate = float((ic_arr > 0).mean())
        stability_score = win_rate * 20
        if consecutive_below > 0:
            stability_score -= min(10, consecutive_below * 0.5)
        stability_score = max(0, min(30, stability_score + 10))

        return max(0, min(100, ic_score + trend_score + stability_score))

    def _calc_slope(self, series: pd.Series) -> float:
        """计算线性回归斜率。"""
        if len(series) < 10:
            return 0.0
        y = series.values
        x = np.arange(len(y))
        try:
            slope = np.polyfit(x, y, 1)[0]
            return float(slope)
        except:
            return 0.0

    def _count_consecutive_true(self, mask: pd.Series) -> int:
        """从序列末尾向前数连续True的个数。"""
        arr = mask.iloc[::-1]  # 反转
        count = 0
        for val in arr:
            if val:
                count += 1
            else:
                break
        return count

    def _get_verdict(self, factor_name, ic_report=None):
        """获取因子判定结果。"""
        if ic_report is not None and "factor" in ic_report.columns:
            row = ic_report[ic_report["factor"] == factor_name]
            if not row.empty:
                return row.iloc[0].get("verdict", "keep")

        # 从历史记录获取
        if factor_name in self.history:
            entries = self.history[factor_name]
            if entries:
                return entries[-1].get("verdict", "keep")

        return "keep"

    # =========================================================
    #  持久化
    # =========================================================

    def _load_history(self) -> dict:
        """加载IC历史记录。"""
        if self.history_file.exists():
            try:
                with open(self.history_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except:
                return {}
        return {}

    def _append_history(self, factor_name: str, result: dict):
        """追加一条历史记录 (每个因子最多保留120条)。"""
        if factor_name not in self.history:
            self.history[factor_name] = []

        # 避免同一天重复记录
        today = datetime.now().strftime("%Y-%m-%d")
        self.history[factor_name] = [
            e for e in self.history[factor_name]
            if not e.get("evaluated_at", "").startswith(today)
        ]

        self.history[factor_name].append(result)

        # 只保留最近120条
        if len(self.history[factor_name]) > 120:
            self.history[factor_name] = self.history[factor_name][-120:]

        self._save_history()

    def _save_history(self):
        """保存历史记录到JSON。"""
        self.history_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.history_file, "w", encoding="utf-8") as f:
            json.dump(self.history, f, ensure_ascii=False, indent=2)

    # =========================================================
    #  报告输出
    # =========================================================

    def _print_summary(self, report: pd.DataFrame):
        """打印评估摘要。"""
        if report.empty:
            return

        print(f"\n  {'='*55}")
        print(f"  因子IC健康度监控报告")
        print(f"  {'='*55}")

        counts = report["verdict"].value_counts()
        total = len(report)
        keep_n = counts.get("keep", 0)
        reduce_n = counts.get("reduce", 0)
        eliminate_n = counts.get("eliminate", 0)
        other_n = total - keep_n - reduce_n - eliminate_n

        print(f"  总计: {total} | "
              f"[OK] 保持: {keep_n} | "
              f"[!]  降权: {reduce_n} | "
              f"[X] 淘汰: {eliminate_n}", end="")
        if other_n > 0:
            print(f" | [?] 待定: {other_n}")
        else:
            print()

        # 淘汰详情
        eliminated = report[report["verdict"] == "eliminate"]
        if not eliminated.empty:
            print(f"\n  [X] 淘汰因子:")
            for _, row in eliminated.iterrows():
                print(f"     {row['factor']}: {row.get('reason', '')}")

        # 降权详情
        reduced = report[report["verdict"] == "reduce"]
        if not reduced.empty:
            print(f"\n  [!]  降权因子:")
            for _, row in reduced.iterrows():
                print(f"     {row['factor']}: {row.get('reason', '')}")

        # Top 5 健康因子
        healthy = report[report["verdict"] == "keep"].sort_values(
            "score", ascending=False
        ).head(5)
        if not healthy.empty:
            print(f"\n  [*] Top 5 健康因子:")
            for _, row in healthy.iterrows():
                print(f"     {row['factor']}: IC={row.get('ic_mean_20d', 0):.4f} "
                      f"score={row.get('score', 0):.1f}")

        print(f"  {'='*55}")

    def get_history_df(self, factor_name: str = None) -> pd.DataFrame:
        """获取IC历史记录为DataFrame。"""
        if factor_name:
            entries = self.history.get(factor_name, [])
            return pd.DataFrame(entries)
        # 全部
        all_entries = []
        for name, entries in self.history.items():
            for e in entries:
                e["factor"] = name
                all_entries.append(e)
        return pd.DataFrame(all_entries)

