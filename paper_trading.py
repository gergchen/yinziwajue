#!/usr/bin/env python3
"""
paper_trading.py — 虚拟盘交易系统 (Walk-Forward Simulation)
============================================================
功能:
  在历史数据上模拟实盘交易流程，使用 PaperBroker 跟踪持仓。
  比回测更真实：有现金管理、持仓成本、逐笔交易记录。

工作流程:
  1. 加载数据，预计算所有因子 + 市场状态
  2. 按月遍历调仓日
  3. 每个调仓日: 基于当时已知信息选股 → 执行调仓
  4. 非调仓日: 持仓盯市，计算每日盈亏
  5. 输出: 交易记录、净值曲线、绩效报表

用法:
  python paper_trading.py --top-n 30
  python paper_trading.py --top-n 20 --initial-cash 500000
  python paper_trading.py --regime-only          # 只测试空仓机制效果
  python paper_trading.py --output results/      # 指定输出目录
============================================================
"""
import os
import sys
import json
import argparse
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd
import numpy as np

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from config import TOP_N, REPORT_DIR, HOLDING_COST
from data.loader import load_data
from factors.factory import list_factors, get_factor
from evaluation.ic import calc_daily_ic_series, calc_ic_stats
from regime.regime_detector import RegimeDetector
from execution.qmt_broker import PaperBroker

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [PT] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("PaperTrading")


# ============================================================
#  空仓规则 (与 generate_signal.py 保持一致)
# ============================================================
REGIME_RULES = {
    "bull":     {"position": 1.0, "label": "牛市 满仓做多"},
    "sideways": {"position": 0.7, "label": "震荡 七成仓位"},
    "high_vol": {"position": 0.0, "label": "高波动 空仓"},
    "bear":     {"position": 0.0, "label": "熊市 空仓"},
}


def get_category(name: str) -> str:
    """因子分类（用于轮动）。"""
    if "momentum" in name or "trend" in name:
        return "momentum"
    if "volatility" in name or "reversal" in name:
        return "volatility"
    if "efficiency" in name or "mean_reversion" in name:
        return "efficiency"
    if "liquidity" in name or "turnover" in name or "volume" in name:
        return "liquidity"
    return "other"


# ============================================================
#  预计算: 因子 + 日度 IC + 市场状态
# ============================================================

def precompute_all(
    df: pd.DataFrame,
) -> tuple:
    """
    预计算所有因子、日度 IC、市场状态。

    返回
    -------
    (df_with_factors, ic_series_dict, df_with_regime)
    """
    print(f"\n{'='*60}")
    print(f"  [预计算] 加载因子 + IC + 市场状态")
    print(f"{'='*60}")

    # 1. 确保收益列存在
    for col in ["returns", "next_return"]:
        if col not in df.columns:
            df[col] = df.groupby("ts_code")["close"].pct_change()
            if col == "next_return":
                df[col] = df.groupby("ts_code")["returns"].shift(-1)
    df = df.replace([np.inf, -np.inf], np.nan)
    print(f"  Data: {df['ts_code'].nunique()} stocks, "
          f"{df['trade_date'].nunique()} days, "
          f"{df['trade_date'].min().date()} ~ {df['trade_date'].max().date()}")

    # 2. 计算所有因子
    factor_names = list_factors()
    print(f"  Factors: {len(factor_names)} total")
    for name in factor_names:
        try:
            df[name] = get_factor(name).compute(df)
        except Exception as e:
            logger.warning("Factor %s failed: %s", name, e)
    print(f"  Factors computed OK")

    # 3. 预计算日度 IC 序列 (每个因子)
    ic_series = {}
    for name in factor_names:
        if name not in df.columns or df[name].isnull().all():
            continue
        daily_ic = calc_daily_ic_series(df, name, "next_return")
        if len(daily_ic) >= 20:
            ic_series[name] = daily_ic
    print(f"  IC series: {len(ic_series)} factors with >=20 daily data points")

    # 4. 市场状态识别
    detector = RegimeDetector()
    df = detector.classify(df)
    regime_summary = detector.get_regime_summary(df)
    for r, v in regime_summary.items():
        print(f"  Regime {r}: {v['count']}d ({v['ratio']*100:.1f}%)")

    return df, ic_series, df


# ============================================================
#  单日信号生成 (无 look-ahead)
# ============================================================

def generate_signal_for_date(
    df: pd.DataFrame,
    date: pd.Timestamp,
    ic_series: Dict[str, pd.Series],
    regime: str,
    top_n: int = 30,
) -> Optional[tuple]:
    """
    为特定调仓日生成交易信号。

    使用截至 date 为止的已知信息，无 look-ahead。

    返回
    -------
    (selected_factors, target_weights, composite_scores) 或 None (空仓)
    """
    rule = REGIME_RULES.get(regime)
    if rule is None or rule["position"] == 0:
        return None  # 空仓

    position_ratio = rule["position"]

    # 1. 选择因子: 使用截至当前日期的 IC 数据
    factor_ic_stats = {}
    for name, daily_ic in ic_series.items():
        # 只取当前日期之前的 IC
        past_ic = daily_ic[daily_ic.index < date]
        if len(past_ic) < 20:
            continue
        stats = calc_ic_stats(past_ic)
        if stats["mean_ic"] is not None and not np.isnan(stats["mean_ic"]):
            factor_ic_stats[name] = stats

    if not factor_ic_stats:
        return None

    # 2. 因子分类 + 轮动筛选
    candidates = []
    for name, stats in factor_ic_stats.items():
        cat = get_category(name)
        # 在对应 regime 下优先选对应分类的因子
        if regime == "bull" and cat in ("momentum", "trend"):
            candidates.append((name, abs(stats["mean_ic"])))
        elif regime == "bear" and cat in ("volatility", "reversal"):
            candidates.append((name, abs(stats["mean_ic"])))
        elif regime == "sideways" and cat in ("efficiency", "mean_reversion"):
            candidates.append((name, abs(stats["mean_ic"])))
        elif regime == "high_vol" and cat in ("liquidity", "volatility"):
            candidates.append((name, abs(stats["mean_ic"])))
        else:
            candidates.append((name, abs(stats["mean_ic"])))

    if not candidates:
        return None

    # 按 IC 绝对值排序取前 5 个
    candidates.sort(key=lambda x: -x[1])
    selected = [c[0] for c in candidates[:5]]

    # 3. 计算因子权重 (IC 加权)
    total_ic = sum(abs(factor_ic_stats[n]["mean_ic"]) for n in selected)
    if total_ic == 0:
        return None
    weights = {n: abs(factor_ic_stats[n]["mean_ic"]) / total_ic for n in selected}

    # 4. 获取当日截面数据
    daily_data = df[df["trade_date"] == date].copy()
    if daily_data.empty or len(daily_data) < top_n:
        return None

    # 5. 计算复合得分
    composite = pd.Series(0.0, index=daily_data.index)
    for col in selected:
        if col not in daily_data.columns:
            continue
        z = (daily_data[col] - daily_data[col].mean()) / (daily_data[col].std() + 1e-10)
        w = weights.get(col, 0)
        composite += z.fillna(0) * w

    daily_data["_score"] = composite.values

    # 6. 选 Top N
    ranked = daily_data.dropna(subset=["_score"]).sort_values("_score", ascending=False)
    buy_list = ranked.head(top_n)

    if buy_list.empty:
        return None

    # 7. 构建目标权重 (等权 * 仓位比例)
    target = {}
    for _, row in buy_list.iterrows():
        code = row["ts_code"]
        price = row["close"]
        target[code] = {
            "weight": position_ratio / top_n,
            "price": float(price) if pd.notna(price) else 10.0,
            "score": float(row["_score"]),
        }

    return selected, target, buy_list


# ============================================================
#  虚拟盘模拟器
# ============================================================

class PaperTradingSimulator:
    """
    虚拟盘交易模拟器。

    月度调仓，PaperBroker 执行，逐日盯市。
    """

    def __init__(
        self,
        initial_cash: float = 1_000_000,
        top_n: int = TOP_N,
        rebalance_freq: str = "M",
    ):
        self.initial_cash = initial_cash
        self.top_n = top_n
        self.rebalance_freq = rebalance_freq

        self.broker = PaperBroker(initial_cash=initial_cash)
        self.trade_log = []
        self.daily_records: List[dict] = []
        self.equity_curve: pd.Series = pd.Series(dtype=float)

    def get_rebalance_dates(self, trade_dates: pd.Series) -> List[pd.Timestamp]:
        """获取调仓日期序列 (月末)。"""
        dates = pd.Series(sorted(trade_dates.unique()))
        if self.rebalance_freq == "M":
            key = dates.dt.year.astype(str) + "-" + dates.dt.month.astype(str)
            return list(dates.groupby(key, sort=False).max())
        elif self.rebalance_freq == "W":
            key = dates.dt.isocalendar().year.astype(str) + "-W" + dates.dt.isocalendar().week.astype(str)
            return list(dates.groupby(key, sort=False).max())
        else:
            return list(dates)

    def run(
        self,
        df: pd.DataFrame,
        ic_series: Dict[str, pd.Series],
    ) -> dict:
        """
        执行完整虚拟盘模拟。

        参数
        ----------
        df        : DataFrame (含因子值、regime、close)
        ic_series : {factor_name: daily_ic_series}

        返回
        -------
        dict : 包含净值曲线、交易记录、绩效指标
        """
        print(f"\n{'='*60}")
        print(f"  虚拟盘交易模拟")
        print(f"  初始资金: {self.initial_cash:>12,.0f}")
        print(f"  持仓上限: {self.top_n} 只")
        print(f"  调仓频率: {self.rebalance_freq}")
        print(f"{'='*60}")

        all_dates = sorted(df["trade_date"].unique())
        rebalance_dates = self.get_rebalance_dates(df["trade_date"])
        regime_by_date = df.groupby("trade_date")["regime"].first().to_dict()

        print(f"  交易日: {len(all_dates)} 天")
        print(f"  调仓日: {len(rebalance_dates)} 次")

        # ---- 逐日遍历 ----
        last_rebalance_date = None
        period_count = 0
        empty_periods = 0

        for current_date in all_dates:
            date_str = current_date.strftime("%Y-%m-%d")
            regime = regime_by_date.get(current_date, "sideways")
            rule = REGIME_RULES.get(regime, REGIME_RULES["sideways"])

            # 获取当日行情
            daily_data = df[df["trade_date"] == current_date]
            if daily_data.empty:
                continue

            # 计算持仓盯市 (前一日已有持仓)
            close_map = daily_data.set_index("ts_code")["close"].to_dict()
            self._mark_to_market(close_map)

            # 检查是否为调仓日
            is_rebalance = current_date in rebalance_dates

            if is_rebalance:
                # ---- 调仓日: 生成信号 + 执行 ----
                result = generate_signal_for_date(
                    df, current_date, ic_series, regime, self.top_n
                )

                if result is None:
                    # 空仓: 清空所有持仓
                    empty_periods += 1
                    self._liquidate_all(current_date, daily_data)
                    self._record_daily(date_str, current_date, regime, 0, "空仓")
                else:
                    period_count += 1
                    selected_factors, target_weights, buy_list = result

                    # 计算当前总资产
                    balance = self.broker.get_balance()
                    total_assets = balance["total_asset"]

                    # 执行调仓
                    if total_assets > 0:
                        # 构建 {code: weight} dict
                        target = {
                            code: info["weight"]
                            for code, info in target_weights.items()
                        }
                        trades = self.broker.rebalance(target, total_assets)

                        n_trades = len(trades.get("trades", []))
                        self._record_daily(
                            date_str, current_date, regime,
                            len(target_weights), "调仓",
                            n_trades=n_trades,
                            factors=selected_factors[:3],
                        )
                last_rebalance_date = current_date

            else:
                # ---- 非调仓日: 记录持仓状态 ----
                balance = self.broker.get_balance()
                positions = self.broker.get_positions()
                self._record_daily(
                    date_str, current_date, regime,
                    len(positions), "持有",
                )

        # ---- 收尾: 构建净值曲线 ----
        self._build_equity_curve()
        results = self._generate_report()

        # ---- 打印摘要 ----
        print(f"\n{'='*60}")
        print(f"  虚拟盘交易结束")
        print(f"  {'调仓次数':20s}: {period_count}")
        print(f"  {'空仓期数':20s}: {empty_periods}")
        print(f"  {'总交易天数':20s}: {len(self.daily_records)}")
        print(f"{'='*60}")

        return results

    def _mark_to_market(self, close_map: Dict[str, float]):
        """按当日收盘价重估持仓市值。"""
        if not self.broker.positions:
            return
        for code, pos in list(self.broker.positions.items()):
            if pos["amount"] <= 0:
                continue
            price = close_map.get(code)
            if price and price > 0:
                pos["market_value"] = pos["amount"] * price

    def _liquidate_all(self, date: pd.Timestamp, daily_data: pd.DataFrame):
        """清空所有持仓 (空仓信号)。"""
        positions = self.broker.get_positions()
        if not positions:
            return

        close_map = daily_data.set_index("ts_code")["close"].to_dict()
        for pos in positions:
            code = pos["code"]
            price = close_map.get(code, 10.0)
            amount = pos["amount"]
            if amount > 0:
                self.broker.sell(code, amount, price)

        logger.info("[%s] 全仓清空 (空仓信号)", date.strftime("%Y-%m-%d"))

    def _record_daily(
        self,
        date_str: str,
        date: pd.Timestamp,
        regime: str,
        n_positions: int,
        action: str,
        n_trades: int = 0,
        factors: list = None,
    ):
        """记录每日快照。"""
        balance = self.broker.get_balance()
        self.daily_records.append({
            "date": date_str,
            "date_obj": date,
            "regime": regime,
            "action": action,
            "total_asset": balance["total_asset"],
            "cash": balance["cash"],
            "market_value": balance["market_value"],
            "n_positions": n_positions,
            "n_trades": n_trades,
            "factors": factors or [],
        })

    def _build_equity_curve(self):
        """从每日记录构建净值曲线。"""
        if not self.daily_records:
            return
        df = pd.DataFrame(self.daily_records)
        df = df.set_index("date_obj")
        self.equity_curve = df["total_asset"] / self.initial_cash
        self._equity_df = df

    def _generate_report(self) -> dict:
        """生成绩效报告。"""
        if self.equity_curve.empty or len(self.equity_curve) < 10:
            return {"error": "数据不足"}

        eq = self.equity_curve
        rets = eq.pct_change().dropna()
        total_ret = eq.iloc[-1] - 1

        # 年化收益
        n_days = len(eq)
        annual_ret = (1 + total_ret) ** (252 / n_days) - 1 if n_days > 0 else 0

        # 年化波动
        annual_vol = rets.std() * np.sqrt(252)

        # Sharpe
        sharpe = (rets.mean() / rets.std() * np.sqrt(252)) if rets.std() > 0 else 0

        # 最大回撤
        rolling_max = eq.expanding().max()
        dd = (eq - rolling_max) / rolling_max
        max_dd = dd.min()

        # 胜率
        win_rate = (rets > 0).mean()

        # Calmar
        calmar = annual_ret / abs(max_dd) if max_dd != 0 else 0

        # 交易统计
        if self._equity_df is not None:
            trade_days = len(self._equity_df)
            cash_days = (self._equity_df["market_value"] < 1000).sum()
            regime_counts = self._equity_df["regime"].value_counts()
        else:
            trade_days = cash_days = 0
            regime_counts = pd.Series()

        summary = {
            "total_return": total_ret,
            "annual_return": annual_ret,
            "annual_vol": annual_vol,
            "sharpe": sharpe,
            "max_drawdown": max_dd,
            "win_rate": win_rate,
            "calmar": calmar,
            "n_trading_days": n_days,
            "n_trade_days": trade_days,
            "n_cash_days": cash_days,
            "regime_days": regime_counts.to_dict() if not regime_counts.empty else {},
            "initial_cash": self.initial_cash,
            "final_asset": self.equity_curve.iloc[-1] * self.initial_cash,
        }

        # 打印绩效
        print(f"\n{'='*60}")
        print(f"  📊 虚拟盘绩效报告")
        print(f"{'='*60}")
        print(f"  {'初始资金':20s}: {self.initial_cash:>12,.0f}")
        print(f"  {'最终资产':20s}: {summary['final_asset']:>12,.0f}")
        print(f"  {'总收益率':20s}: {total_ret:>12.2%}")
        print(f"  {'年化收益':20s}: {annual_ret:>12.2%}")
        print(f"  {'年化波动':20s}: {annual_vol:>12.2%}")
        print(f"  {'Sharpe':20s}: {sharpe:>12.4f}")
        print(f"  {'最大回撤':20s}: {max_dd:>12.2%}")
        print(f"  {'胜率(日)':20s}: {win_rate:>12.2%}")
        print(f"  {'Calmar':20s}: {calmar:>12.4f}")
        print(f"  {'交易天数':20s}: {n_days:>12d}")
        print(f"  {'空仓天数':20s}: {cash_days:>12d}")
        print(f"{'='*60}")

        return summary


# ============================================================
#  可视化 (简单 ASCII + CSV 输出)
# ============================================================

def save_results(
    equity_curve: pd.Series,
    daily_records: List[dict],
    summary: dict,
    output_dir: str = None,
):
    """保存结果到文件。"""
    if output_dir is None:
        output_dir = str(REPORT_DIR)

    os.makedirs(output_dir, exist_ok=True)

    # 1. 净值曲线 CSV
    if not equity_curve.empty:
        path = os.path.join(output_dir, "paper_equity.csv")
        equity_curve.to_csv(path, header=["nav"])
        print(f"  净值曲线 -> {path}")

    # 2. 每日交易记录
    if daily_records:
        records_df = pd.DataFrame(daily_records)
        records_df = records_df.drop(columns=["date_obj"], errors="ignore")
        path = os.path.join(output_dir, "paper_daily.csv")
        records_df.to_csv(path, index=False)
        print(f"  每日记录 -> {path}")

    # 3. 绩效摘要
    if summary:
        path = os.path.join(output_dir, "paper_summary.json")
        with open(path, "w", encoding="utf-8") as f:
            clean_summary = {
                k: v for k, v in summary.items()
                if isinstance(v, (int, float, str))
            }
            clean_summary["regime_days"] = {
                str(k): v for k, v in summary.get("regime_days", {}).items()
            }
            json.dump(clean_summary, f, ensure_ascii=False, indent=2)
        print(f"  绩效摘要 -> {path}")

    # 4. 打印 ASCII 净值曲线
    _print_ascii_equity(equity_curve, summary)


def _print_ascii_equity(equity: pd.Series, summary: dict):
    """打印简单的 ASCII 净值曲线。"""
    if equity.empty:
        return

    print(f"\n{'='*60}")
    print(f"  净值曲线 (ASCII)")
    print(f"{'='*60}")

    # 重采样到月
    monthly = equity.resample("ME").last()

    if len(monthly) < 2:
        return

    min_nav = monthly.min()
    max_nav = monthly.max()
    if max_nav == min_nav:
        return

    height = 12
    for i in range(height - 1, -1, -1):
        threshold = min_nav + (max_nav - min_nav) * i / (height - 1)
        next_threshold = min_nav + (max_nav - min_nav) * (i - 1) / (height - 1) if i > 0 else float("-inf")

        line = ""
        for val in monthly.values:
            if val >= threshold:
                line += "█"
            elif val >= next_threshold:
                line += "▄"
            else:
                line += " "

        label = ""
        if i == height - 1:
            label = f" {max_nav:.3f}"
        elif i == 0:
            label = f" {min_nav:.3f}"
        elif i == height // 2:
            label = f" {(min_nav + max_nav) / 2:.3f}"

        print(f"  {line}{label}")

    # X 轴 (年)
    years = sorted(set(d.year for d in monthly.index))
    total_chars = len(monthly)
    line = "  "
    for y in years:
        pos = int((pd.Timestamp(f"{y}-06-15") - monthly.index[0]).days / (monthly.index[-1] - monthly.index[0]).days * total_chars)
        pos = min(pos, total_chars - 1)
        line = line.ljust(pos + 2, " ")
        line += str(y)
    print(line)

    print(f"  Initial: {equity.iloc[0]:.4f}  Final: {equity.iloc[-1]:.4f}")


# ============================================================
#  主入口
# ============================================================

def main():
    parser = argparse.ArgumentParser(description="AStock 虚拟盘交易系统")
    parser.add_argument("--top-n", type=int, default=TOP_N, help="持仓数量")
    parser.add_argument("--initial-cash", type=float, default=1_000_000, help="初始资金")
    parser.add_argument("--rebalance-freq", type=str, default="M", help="调仓频率 M/W")
    parser.add_argument("--output", type=str, default=None, help="输出目录")
    parser.add_argument("--regime-only", action="store_true",
                        help="仅测试空仓机制 (只买等权指数, 验证空仓能否扭亏)")
    args = parser.parse_args()

    print(f"\n{'#'*60}")
    print(f"  # AStock 虚拟盘交易系统")
    print(f"  # {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'#'*60}\n")

    # 1. 加载数据
    print("[1/3] Loading data ...")
    df = load_data(use_cache=False)

    # 2. 预计算
    print("\n[2/3] Precomputing factors, IC, regime ...")
    df, ic_series, df = precompute_all(df)

    # 3. 运行虚拟盘
    print("\n[3/3] Running paper trading simulation ...")
    simulator = PaperTradingSimulator(
        initial_cash=args.initial_cash,
        top_n=args.top_n,
        rebalance_freq=args.rebalance_freq,
    )

    results = simulator.run(df, ic_series)

    # 4. 保存结果
    save_results(
        simulator.equity_curve,
        simulator.daily_records,
        results,
        args.output,
    )

    return results


if __name__ == "__main__":
    main()
