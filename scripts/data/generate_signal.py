#!/usr/bin/env python3
"""
generate_signal.py - 每日买卖信号生成器 (含空仓机制)
============================================================
Regime 规则:
  bull     -> 100% 仓位, 正常选股
  sideways -> 70% 仓位, 正常选股
  high_vol -> 0% 仓位, 全部空仓
  bear     -> 0% 仓位, 全部空仓
============================================================
"""
import os, sys, json, argparse
from pathlib import Path
from datetime import datetime
import pandas as pd, numpy as np

PROJECT_ROOT = r"D:\claude\yinziwajue"
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
from config import MAX_POSITIONS, REPORTS_DIR, SHORT_FACTORS, REGIME_RULES, REGIME_FACTOR_ADJUST, is_limit_up, is_near_limit, has_main_force_turnover
from data.loader import load_data
TOP_N = MAX_POSITIONS
from factors.factory import list_factors, get_factor
TOP_N = MAX_POSITIONS
REPORT_DIR = REPORTS_DIR
from regime.regime_detector import RegimeDetector
from regime.factor_rotation import FactorRotation
from portfolio.optimizer import PortfolioEngine
from market_microstate import compute_lag1_autocorr, get_regime_label
from evaluation.factor_health import FactorHealth
from evaluation.ic import calc_daily_ic_series, calc_ic_stats
from evaluation.ic_monitor import ICMonitor
from morning_briefing import review_yesterday, combine_signals
from utils.name_resolver import get_stock_name, resolve_names


_FACTOR_CATEGORY_MAP = {
    # Momentum — 趋势跟踪
    "momentum_20": "momentum", "momentum_60": "momentum", "momentum_120": "momentum",
    "momentum_acceleration": "momentum", "momentum_quality": "momentum",
    "volume_confirmed_mom": "momentum", "volume_weighted_mom": "momentum",
    "relative_strength_60": "momentum", "overnight_ret": "momentum",
    "intraday_mom": "momentum", "close_position": "momentum",
    # Volatility — 波动风险
    "volatility_20": "volatility", "volatility_60": "volatility", "ATR_20": "volatility",
    "high_low_ratio": "volatility", "range_compress": "volatility",
    # Trend — 均线趋势
    "ma_gap_20_60": "trend", "price_above_ma60": "trend", "trend_strength": "trend",
    "ma_gap_5_20": "trend",
    # Efficiency — 效率系数
    "efficiency_ratio": "efficiency", "up_efficiency": "efficiency",
    "down_efficiency": "efficiency", "rolling_sharpe_60": "efficiency",
    # Mean Reversion — 均值回复
    "rsi_14": "mean_reversion", "rsi_6": "mean_reversion",
    "bollinger_pos": "mean_reversion", "dist_52w_high": "mean_reversion",
    "mean_reversion_20": "mean_reversion", "rev_1": "mean_reversion",
    "rev_3": "mean_reversion", "rev_5": "mean_reversion",
    # Liquidity — 流动性
    "turnover_rate": "liquidity", "volume_ratio": "liquidity", "amount_change": "liquidity",
    "volume_trend": "liquidity", "volume_shock": "liquidity", "amihud_5": "liquidity",
    "obv_trend": "liquidity", "volume_price_corr": "liquidity",
    "smart_money_flow": "liquidity",
    # Risk / Quality — 风险质量
    "return_skew_20": "risk", "downside_deviation": "risk",
    "return_consistency": "quality", "max_recovery_speed": "quality",
    # Sell signals — 卖出信号
    "rsi_overbought": "sell", "bollinger_upper": "sell", "volume_climax": "sell",
    "smart_money_outflow": "sell", "momentum_exhaustion": "sell",
    "atr_stop": "sell", "turnover_spike": "sell",
    # T-trading — 做T信号
    "intraday_range": "t_trading", "gap_reversal": "t_trading",
    "close_position_extreme": "t_trading", "volume_reversal": "t_trading",
    # Setup — 洗盘检测 (V9)
    "decline_fade": "setup", "washout_composite": "setup",
}

def get_category(name):
    """获取因子分类 — 精确查表，不再使用关键词猜测"""
    return _FACTOR_CATEGORY_MAP.get(name, "other")


_FACTOR_WEIGHTS_FILE = Path(PROJECT_ROOT) / "reports" / "dynamic_factor_weights.json"


# ============================================================
# 6D Orthogonal Scoring
# ============================================================
def _compute_6d_score(df, ic_data=None, regime_series=None):
    """Compute 6D orthogonal dimension scores with regime-aware weights.

    Args:
        df: DataFrame with factor columns
        ic_data: Optional IC data from scanner
        regime_series: pd.Series mapping trade_date -> regime ("bull"/"sideways"/"bear")

    Returns dict: {ts_code: score_6d} for the latest date.
    """
    from factors.dimensions import DIMENSIONS, compute_5d_scores, compute_5d_scores_regime

    last_date = df["trade_date"].max()
    latest = df[df["trade_date"] == last_date].copy()

    if latest.empty:
        return {}

    # Z-score all factor columns by cross-section
    factor_cols = []
    for dim in DIMENSIONS.values():
        factor_cols.extend(dim["factors"])
    factor_cols = list(set(factor_cols))

    for col in factor_cols:
        if col in latest.columns:
            s = latest[col]
            if s.std() > 0:
                latest[col] = (s - s.mean()) / s.std()

    # Use regime-aware scoring
    if regime_series is not None:
        scored = compute_5d_scores_regime(latest, ic_data, regime_series)
    else:
        scored = compute_5d_scores(latest, ic_data)

    if "score_5d" not in scored.columns:
        return {}

    result = {}
    for _, row in scored.iterrows():
        code = row.get("ts_code", "")
        s = row.get("score_5d", 0)
        if pd.notna(s):
            result[code] = float(s)

    return result


def _load_dynamic_weights():
    """加载因子扫描器输出的动态权重，失败时回退到config.BUY_FACTORS。
    返回 dict: {factor_name: float_weight}  (已含方向: long=正, short=负)
    """
    try:
        if _FACTOR_WEIGHTS_FILE.exists():
            with open(_FACTOR_WEIGHTS_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if raw:
                weights = {}
                for factor, info in raw.items():
                    w = info.get("weight", 0)
                    direction = info.get("direction", "long")
                    if direction == "short":
                        w = -w
                    weights[factor] = w
                n = len(weights)
                print(f"  Loaded {n} dynamic factors from scanner")
                return weights
    except Exception as e:
        print(f"  Dynamic weights load failed: {e}")

    # Fallback: config.BUY_FACTORS
    from config import BUY_FACTORS
    weights = {}
    for name, (direction, w) in BUY_FACTORS.items():
        weights[name] = w if direction == "long" else -w
    n = len(weights)
    print(f"  Using static BUY_FACTORS ({n} factors)")
    return weights


def generate_signal(top_n=TOP_N, session='afternoon'):
    today = datetime.now().strftime("%Y-%m-%d")
    print(f"\n{'='*60}")
    print(f"  AStock Signal Generator  |  {today}  |  session={session}")
    print(f"{'='*60}")

    # 1. Load data
    print("\n[1/6] Loading data ...")
    # Load from factor cache (pre-computed) for speed
    _cache_file = Path(PROJECT_ROOT) / "data" / "cache" / "sample500_factors.parquet"
    if not _cache_file.exists():
        _cache_file = Path(PROJECT_ROOT) / "data" / "cache" / "daily_full_factors.parquet"
    if _cache_file.exists():
        df = pd.read_parquet(_cache_file)
        df["trade_date"] = pd.to_datetime(df["trade_date"])
        # Ensure basic columns
        if "returns" not in df.columns:
            df["returns"] = df.groupby("ts_code")["close"].pct_change()
        if "next_return" not in df.columns:
            df["next_return"] = df.groupby("ts_code")["returns"].shift(-1)
        print(f"  Loaded from factor cache: {len(df):,} rows, {df.columns.size} cols")
    else:
        df = load_data(use_cache=False)
    df = df.replace([np.inf, -np.inf], np.nan)
    for col in ["returns", "next_return"]:
        if col not in df.columns:
            df[col] = df.groupby("ts_code")["close"].pct_change()
            if col == "next_return":
                df[col] = df.groupby("ts_code")["returns"].shift(-1)
    last_date = df["trade_date"].max()
    print(f"  {df['ts_code'].nunique()} stocks, data up to {last_date.date()}")

    # 2. Regime Detection
    print("\n[2/6] Detecting market regime ...")
    df = RegimeDetector().classify(df)
    current_regime = df.groupby("trade_date")["regime"].last().mode()[0]
    rule = REGIME_RULES[current_regime]
    print(f"  Regime: {rule['cn']} ({current_regime})")
    print(f"  Position: {rule['position'] * 100:.0f}%")
    print(f"  Action: {rule['action']}")

    # 3. 空仓判断 — 提前返回
    if rule["position"] == 0:
        signal = {
            "date": str(last_date.date()),
            "session": session,
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "regime": current_regime,
            "regime_cn": rule["cn"],
            "position_ratio": 0.0,
            "action": rule["action"],
            "selected_factors": [],
            "factor_weights": {},
            "top_stocks": [],
            "short_stocks": [],
            "cash_position": 1.0,
            "warning": f"市场处于{rule['cn']}状态, 全部空仓, 持有现金或货币基金",
        }
        print(f"\n{'='*60}")
        print(f"  *** 空仓信号 ***")
        print(f"  市场状态: {rule['cn']}")
        print(f"  建议操作: {rule['action']}")
        print(f"  仓位: 0% (全部现金)")
        print(f"{'='*60}")
        _save_signal(signal)
        return signal

    # 5. Load scanner results (pre-computed IC + weights)
    print("\n[4/6] Loading factor scan results ...")
    _scan_file = Path(PROJECT_ROOT) / "reports" / "factor_scan_result.json"
    scan_ics = {}
    if _scan_file.exists():
        with open(_scan_file, "r", encoding="utf-8") as f:
            scan_data = json.load(f)
        scan_ics = scan_data.get("factor_ics", {})
        strong = scan_data.get("strong_factors", 0)
        total = scan_data.get("scanned_factors", 0)
        scan_date = scan_data.get("scan_date", "unknown")
        print(f"  Scanner: {strong}/{total} strong factors (scan date: {scan_date})")
    else:
        print(f"  WARNING: No scan results, using fallback IC calculation")

    # Build ic_results compatible format from scanner
    ic_results = {}
    for fname, ic_info in scan_ics.items():
        ic_mean = ic_info.get("ic_mean", 0)
        ic_std = ic_info.get("ic_std", 0.01)
        ic_recent = ic_info.get("ic_recent", ic_mean)
        ic_results[fname] = {
            "mean_ic": ic_mean,
            "ic_std": ic_std,
            "ic_ir": ic_info.get("ic_ir", 0),
            "ic_recent": ic_recent,
            "positive_rate": ic_info.get("ic_positive_rate", 50),
            "trend": ic_info.get("trend", "neutral"),
        }
    print(f"  IC loaded: {len(ic_results)} factors")

    # Health scores from scanner (use IC as proxy: higher IC = higher health)
    health_scores = {}
    for fname, ic_info in scan_ics.items():
        ic_val = ic_info.get("ic_mean", 0)
        # Scale to 0-100: IC=0.05 -> 100, IC=0 -> 0, IC<0 -> negative
        health_scores[fname] = max(0, min(100, ic_val * 2000))
    print(f"  Health scores: {len(health_scores)} factors")

    # 6. Factor Selection (simplified: use scanner's top factors)
    print("\n[5/6] Selecting factors ...")
    # Use all factors with positive IC from scanner
    selected = [f for f, ic in ic_results.items()
                if ic["mean_ic"] > 0.01 and f in df.columns]
    # Fallback to health-based selection if scanner has few results
    if len(selected) < 3:
        selected = [k for k, v in health_scores.items() if v > 40 and k in df.columns]
    print(f"  Selected: {selected[:8]}... ({len(selected)} total)")

    # Market microstate (keep existing)
    micro = compute_lag1_autocorr(df, lookback=10)
    micro_regime = micro["regime"]
    micro_corr = micro["corr"]
    micro_label = get_regime_label(micro_regime)
    adjust_cfg = REGIME_FACTOR_ADJUST.get(micro_regime, REGIME_FACTOR_ADJUST["neutral"])
    print(f"  Market Microstate: {micro_label} (corr={micro_corr:+.4f})")

    # IC Decay Monitor (lightweight: use scanner IC data)
    ic_monitor = ICMonitor()
    ic_monitor_report = pd.DataFrame([
        {"factor": f, "verdict": "keep" if v["mean_ic"] > 0.015 else "reduce" if v["mean_ic"] > 0 else "eliminate",
         "score": max(0, v["mean_ic"] * 2000)}
        for f, v in ic_results.items()
    ])

    # Morning Briefing (keep existing)
    try:
        review = review_yesterday(df)
        if review and "up_ratio" in review:
            pos_mult = 1.0
            try:
                from morning_briefing import check_auction_mood
                auction = check_auction_mood(n_sample=30)
                if auction.get("is_trading_hours"):
                    combined = combine_signals(review, auction, current_position_ratio=rule["position"])
                    pos_mult = combined.get("position_multiplier", 1.0)
                    print(f"  Morning Brief: {combined.get('summary', '')}")
                else:
                    print(f"  Morning Brief: up_ratio={review['up_ratio']*100:.0f}% "
                          f"zt={review['zt_count']}/dt={review['dt_count']} "
                          f"sentiment={review['sentiment_score']:.0f}")
            except Exception as e:
                print(f"  Morning Brief: {e}")
            rule["position"] = min(rule["position"] * pos_mult, 1.0)
    except Exception as e:
        print(f"  Morning Brief: skipped ({e})")
    
    # === 6D Orthogonal Scoring (primary) ===
    print("\n[6D] Computing 6D orthogonal dimension scores ...")
    # Compute rolling regime for dynamic weighting
    mkt = df.groupby("trade_date")["returns"].mean().sort_index()
    mkt_ma20 = mkt.rolling(20, min_periods=10).mean()
    _regime_map = {}
    for dt, ma in mkt_ma20.items():
        if pd.isna(ma): _regime_map[dt] = "unknown"
        elif abs(ma) > 0.003: _regime_map[dt] = "trend"  # bull + bear merged
        else: _regime_map[dt] = "sideways"
    regime_series = pd.Series(_regime_map)

    scores_6d = _compute_6d_score(df, scan_ics, regime_series=regime_series)
    if scores_6d:
        n_6d = len(scores_6d)
        print(f"  6D scores computed for {n_6d} stocks")
        # Use 6D scores as primary ranking
        factor_weights = {}  # Reset - 6D handles its own weighting
        use_6d = True
    else:
        print(f"  6D scoring failed, falling back to legacy weights")
        use_6d = False

    # 7. Dynamic Weight Scoring (IC scanner based)
    print("\n[6/7] Building signal (dynamic weights) ...")
    factor_weights = _load_dynamic_weights()

    # Apply IC Monitor elimination: zero out degraded factors
    ic_eliminated = [v["factor"] for _, v in ic_monitor_report.iterrows()
                     if v.get("verdict") == "eliminate" and v.get("factor") in factor_weights]
    for f in ic_eliminated:
        print(f"  [X] IC Monitor eliminated: {f}")
        factor_weights[f] = 0.0
    ic_reduced = [v["factor"] for _, v in ic_monitor_report.iterrows()
                  if v.get("verdict") == "reduce" and v.get("factor") in factor_weights]
    for f in ic_reduced:
        print(f"  [!] IC Monitor reduced: {f}")
        factor_weights[f] *= 0.5

    # Filter to factors present in data
    active_factors = [f for f in factor_weights if f in df.columns]
    inactive = [f for f in factor_weights if f not in df.columns]
    if inactive:
        print(f"  Factors not in data: {inactive}")
    print(f"  Active factors: {len(active_factors)}")

    # Scoring: percentile rank normalization (robust to outliers)
    df_latest = df[df["trade_date"] == last_date].copy()

    # Resolve stock names for ST/delisted filtering
    _code6 = df_latest["ts_code"].str.split(".").str[0]
    _name_map = resolve_names(_code6)
    df_latest["name"] = _code6.map(_name_map)

    # === 6D ORTHOGONAL SCORING ===
    if use_6d and scores_6d:
        # Use 6D dimension scores directly
        df_latest["composite_score"] = df_latest["ts_code"].map(scores_6d).fillna(0).values
        print(f"  Using 6D orthogonal scoring ({len(scores_6d)} stocks scored)")
    else:
        # Legacy: IC-weighted factor composite
        composite = pd.Series(0.0, index=df_latest.index)
        for col in active_factors:
            w = factor_weights[col]
            if w == 0:
                continue
            rank = df_latest[col].rank(pct=True)
            centered = rank - 0.5
            composite += centered.fillna(0) * w
        df_latest["composite_score"] = composite.values
        print(f"  Using legacy IC-weighted scoring ({len(active_factors)} factors)")

    # === MOMENTUM CHASE (20%) ===
    # Load LHB net buy scores and blend with mean reversion
    MR_WEIGHT = 0.8  # Mean reversion weight
    MOM_WEIGHT = 0.2  # Momentum weight

    lhb_cache = Path(PROJECT_ROOT) / "data" / "cache" / "lhb_history.parquet"
    if lhb_cache.exists():
        try:
            import pyarrow  # noqa
            lhb_df = pd.read_parquet(lhb_cache)
            lhb_df["上榜日"] = pd.to_datetime(lhb_df["上榜日"])

            # Get latest LHB date
            latest_lhb_date = lhb_df["上榜日"].max()

            # Compute net buy score for each stock on the latest LHB date
            recent_lhb = lhb_df[lhb_df["上榜日"] == latest_lhb_date].copy()
            if not recent_lhb.empty and "龙虎榜净买额" in recent_lhb.columns:
                recent_lhb["net_buy_score"] = recent_lhb["龙虎榜净买额"].rank(pct=True)
                # Map code -> score
                lhb_scores = {}
                for _, row in recent_lhb.iterrows():
                    code = str(row["代码"]).zfill(6)
                    lhb_scores[code] = float(row["net_buy_score"])

                # Merge into df_latest
                df_latest["_code6"] = df_latest["ts_code"].str.split(".").str[0]
                df_latest["momentum_score"] = df_latest["_code6"].map(lhb_scores).fillna(0)

                # Normalize momentum to same scale as composite
                mom = df_latest["momentum_score"]
                if mom.std() > 0:
                    mom_centered = (mom.rank(pct=True) - 0.5)
                else:
                    mom_centered = mom * 0

                # Blend: 80% mean reversion + 20% momentum
                mr = df_latest["composite_score"]
                mr_norm = mr.rank(pct=True) - 0.5  # Normalize MR to same scale

                df_latest["composite_score"] = (mr_norm * MR_WEIGHT + mom_centered * MOM_WEIGHT).values
                df_latest.drop(columns=["_code6", "momentum_score"], inplace=True, errors="ignore")

                n_mom = sum(1 for v in lhb_scores.values() if v > 0.5)
                print(f"  Momentum: {n_mom} stocks from LHB ({latest_lhb_date.date()}), blend {MR_WEIGHT:.0%}MR + {MOM_WEIGHT:.0%}MOM")
            else:
                print(f"  Momentum: no LHB data for {latest_lhb_date.date()}, using pure MR")
        except Exception as e:
            print(f"  Momentum: skipped ({e})")
    else:
        print(f"  Momentum: no LHB cache, using pure MR")

    # Short signal channel (bidirectional)
    _disable_short = adjust_cfg.get("disable_short", False)
    if _disable_short:
        print(f"  Short channel DISABLED (momentum regime)")
    short_composite = pd.Series(0.0, index=df_latest.index)
    for sname, sweight in SHORT_FACTORS.items():
        if sname in df_latest.columns:
            z_s = (df_latest[sname] - df_latest[sname].mean()) / (df_latest[sname].std() + 1e-10)
            short_composite += z_s.fillna(0) * sweight
    if _disable_short:
        df_latest["short_score"] = 0.0
    else:
        df_latest["short_score"] = short_composite.values

    # Short stock candidates output
    _short_df = df_latest.dropna(subset=["short_score"]).sort_values("short_score", ascending=False)
    short_candidates = _short_df.head(10)

    df_sorted = df_latest.dropna(subset=["composite_score"]).sort_values("composite_score", ascending=False)
    # Filter: positive score only + top 20% by rank
    df_positive = df_sorted[df_sorted["composite_score"] > 0].copy()
    top_pct = max(1, int(len(df_sorted) * 0.20))
    # --- Price filter: exclude penny stocks and ST ---
    MIN_PRICE = 3.0  # Minimum stock price
    df_before_filter = len(df_positive)
    df_positive = df_positive[df_positive["close"] >= MIN_PRICE].copy()
    n_filtered = df_before_filter - len(df_positive)
    if n_filtered > 0:
        print(f"  Price filter: excluded {n_filtered} stocks below {MIN_PRICE} yuan")

    # ST filter: exclude ST/*ST stocks
    if "name" in df_positive.columns:
        before_st = len(df_positive)
        df_positive = df_positive[~df_positive["name"].str.contains(r"ST|退市", case=False, na=False, regex=True)].copy()
        n_st = before_st - len(df_positive)
        if n_st > 0:
            print(f"  ST filter: excluded {n_st} ST stocks")

    # Liquidity filter: exclude very low volume stocks (bottom 10%)
    if "vol" in df_positive.columns:
        before_liq = len(df_positive)
        vol_threshold = df_positive["vol"].quantile(0.10)
        df_positive = df_positive[df_positive["vol"] > vol_threshold].copy()
        n_liq = before_liq - len(df_positive)
        if n_liq > 0:
            print(f"  Liquidity filter: excluded {n_liq} low-volume stocks")

    df_top = df_positive.head(min(top_pct, top_n * 2))
    # --- Limit-up / Near-limit filter ---
    _prev_date = df[df["trade_date"] < last_date]["trade_date"].max()
    _exclude = set()
    if pd.notna(_prev_date):
        _prev_data = df[df["trade_date"] == _prev_date].set_index("ts_code")
        _prev_ret = _prev_data["returns"]
        for _, row in df_top.iterrows():
            ts = row["ts_code"]
            code = str(ts).split(".")[0]
            prev_r = _prev_ret.get(ts, 0)
            if not pd.notna(prev_r):
                continue
            # Hard filter: limit-up sealed -> exclude
            if is_limit_up(code, prev_r):
                _exclude.add(ts)
                continue
            # Soft filter: near-limit but not sealed
            if is_near_limit(code, prev_r):
                stock_hist = df[df["ts_code"] == ts].tail(20)
                if len(stock_hist) >= 5:
                    avg_vol = stock_hist["vol"].mean()
                    cur_vol = _prev_data["vol"].get(ts, 0) if "vol" in _prev_data.columns else 0
                    vol_ratio = cur_vol / avg_vol if avg_vol > 0 else 0
                    if "turnover_rate" in df.columns:
                        avg_turn = stock_hist["turnover_rate"].mean()
                        cur_turn = _prev_data["turnover_rate"].get(ts, 0) if "turnover_rate" in _prev_data.columns else 0
                        turn_ratio = cur_turn / avg_turn if avg_turn > 0 else 0
                    else:
                        turn_ratio = vol_ratio
                    if has_main_force_turnover(vol_ratio, turn_ratio):
                        print(f"  Near-limit KEEP: {ts} (main force: vol={vol_ratio:.1f}x)")
                    else:
                        _exclude.add(ts)
    if _exclude:
        print(f"  Limit/Near-limit filter: excluding {len(_exclude)} stocks")
        for lc in _exclude:
            print(f"    - {lc}")
        df_top = df_top[~df_top["ts_code"].isin(_exclude)]

    buy_list = df_top[["ts_code", "close", "composite_score"]].copy()
    buy_list["weight"] = rule["position"] / max(len(buy_list), 1)

    # 交易日志: 记录每只入选股票的因子驱动原因
    buy_list["rank"] = range(1, len(buy_list) + 1)
    _save_trade_log(buy_list, df_latest, selected, factor_weights,
                    current_regime, micro_regime, last_date)


    signal = {
        "date": str(last_date.date()),
        "session": session,
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "regime": current_regime,
        "regime_cn": rule["cn"],
        "position_ratio": rule["position"],
        "action": rule["action"],
        "selected_factors": selected[:5],
        "factor_weights": {k: round(float(v), 4) for k, v in factor_weights.items()},
        "top_stocks": [],
        "short_stocks": [],
        "cash_position": 1.0 - rule["position"],
    }

    for _, row in buy_list.iterrows():
        code = str(row["ts_code"]).split(".")[0] if "." in str(row["ts_code"]) else str(row["ts_code"])
        signal["top_stocks"].append({
            "ts_code": str(row["ts_code"]),
            "code": code,
            "close": round(float(row["close"]), 2),
            "weight": round(float(row["weight"]), 4),
            "score": round(float(row["composite_score"]), 4),
            "rank": int(row["rank"]),
            "name": get_stock_name(code),
        })

    # Populate short_stocks output
    for _, row in short_candidates.iterrows():
        code = str(row["ts_code"]).split(".")[0] if "." in str(row["ts_code"]) else str(row["ts_code"])
        signal["short_stocks"].append({
            "ts_code": str(row["ts_code"]),
            "code": code,
            "close": round(float(row["close"]), 2),
            "short_score": round(float(row["short_score"]), 4),
            "name": get_stock_name(code),
        })

    # 输出
    print(f"\n{'='*60}")
    print(f"  今日信号  |  {signal['date']}  |  {signal['regime_cn']}")
    print(f"{'='*60}")
    print(f"  仓位: {signal['position_ratio'] * 100:.0f}%")
    if signal["top_stocks"]:
        print(f"\n  {'Rank':<6}{'代码':<14}{'收盘价':<10}{'权重':<10}{'得分':<10}")
        print(f"  {'-'*50}")
        for s in signal["top_stocks"][:10]:
            print(f"  {s['rank']:<6}{s['ts_code']:<14}{s['close']:<10.2f}{s['weight']:<10.4f}{s['score']:<10.4f}")

    if signal.get("short_stocks"):
        print(f"\n  空头信号 (Top {len(signal['short_stocks'])}):")
        print(f"  {'代码':<14}{'收盘价':<10}{'空头评分':<10}")
        print(f"  {'-'*34}")
        for s in signal["short_stocks"]:
            print(f"  {s['ts_code']:<14}{s['close']:<10.2f}{s['short_score']:<10.4f}")

    _save_signal(signal)
    return signal


TRADE_LOG_FILE = REPORT_DIR / "trade_log.jsonl"

def _save_trade_log(buy_list, df_latest, selected_factors, factor_weights,
                    regime, microstate, trade_date):
    """
    记录每只入选股票的因子驱动原因。
    格式: JSONL, 每行一条记录。
    """
    TRADE_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

    latest_idx = df_latest.index
    records = []

    for _, row in buy_list.iterrows():
        ts = row["ts_code"]
        # 找到该股票在 df_latest 中的行
        mask = df_latest["ts_code"] == ts
        if not mask.any():
            continue
        stock_row = df_latest[mask].iloc[0]

        # 计算每个因子对该股票的贡献 (z-score * weight)
        factor_contributions = {}
        for col in selected_factors:
            if col not in df_latest.columns:
                continue
            w = factor_weights.get(col, 0)
            if w == 0:
                continue
            val = stock_row.get(col, np.nan)
            if pd.isna(val):
                continue
            col_mean = df_latest[col].mean()
            col_std = df_latest[col].std() + 1e-10
            z = (val - col_mean) / col_std
            contrib = z * w
            factor_contributions[col] = {
                "raw_value": round(float(val), 6),
                "z_score": round(float(z), 4),
                "weight": round(float(w), 4),
                "contribution": round(float(contrib), 6),
            }

        # 按贡献绝对值排序, 找到主要驱动因子
        sorted_contribs = sorted(
            factor_contributions.items(),
            key=lambda x: abs(x[1]["contribution"]),
            reverse=True,
        )
        top_drivers = [
            {"factor": k, **v} for k, v in sorted_contribs[:3]
        ]

        code = str(ts).split(".")[0] if "." in str(ts) else str(ts)
        records.append({
            "date": str(trade_date.date()) if hasattr(trade_date, "date") else str(trade_date),
            "ts_code": str(ts),
            "code": code,
            "rank": int(row["rank"]),
            "composite_score": round(float(row["composite_score"]), 4),
            "regime": regime,
            "microstate": microstate,
            "top_drivers": top_drivers,
            "all_contributions": factor_contributions,
            "logged_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })

    # 追加写入 JSONL
    with open(TRADE_LOG_FILE, "a", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"   Trade log: {len(records)} stocks -> {TRADE_LOG_FILE.name}")


def _save_signal(signal):
    output_path = REPORT_DIR / "latest_signal.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(signal, f, ensure_ascii=False, indent=2)
    csv_path = REPORT_DIR / "latest_signal.csv"
    if signal["top_stocks"]:
        pd.DataFrame(signal["top_stocks"]).to_csv(csv_path, index=False)
    print(f"\n  Saved: {output_path}")

    # --- Holdings Comparison ---
    account_file = Path(PROJECT_ROOT) / "paper_account.json"
    if account_file.exists():
        try:
            with open(account_file, "r", encoding="utf-8") as af:
                acct = json.load(af)
            holdings = acct.get("holdings", [])
            if holdings:
                buy_codes = {s["code"] for s in signal.get("top_stocks", [])}
                print(f"\n{'='*60}")
                print(f"  Holdings vs Signal")
                print(f"{'='*60}")
                for h in holdings:
                    code = h["code"]
                    name = h["name"]
                    pnl = h.get("pnl_pct", 0)
                    if code in buy_codes:
                        action = "HOLD (signal supports)"
                    else:
                        action = "REVIEW (not in signal)"
                    print(f"  {code} {name:8s}  pnl={pnl:+.2f}%  -> {action}")
                print(f"{'='*60}")
        except Exception as e:
            print(f"  Holdings check skipped: {e}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--top-n", type=int, default=TOP_N)
    parser.add_argument("--session", choices=["morning", "midday", "afternoon"], default="afternoon",
                        help="morning=用昨天数据(9:25), afternoon=用今天数据(14:30)")
    args = parser.parse_args()
    generate_signal(top_n=args.top_n, session=args.session)







