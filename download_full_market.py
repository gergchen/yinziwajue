"""
download_full_market.py - 下载全市场 A 股数据
============================================================
目标: 沪深300 + 中证500 = 800 只成分股
方法: 通过 tdxrs 获取股票列表，筛选主板+中小板股票
============================================================
"""
import os, sys, time, pandas as pd, numpy as np

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
from config import DATA_DIR


def get_a_share_list(client):
    """获取全市场 A 股列表 (过滤掉指数、B股、债券等)。"""
    all_stocks = []

    for market in [0, 1]:  # 0=深市, 1=沪市
        start = 0
        while True:
            stocks = client.get_security_list(market=market, start=start)
            if not stocks:
                break
            for s in stocks:
                code = s["code"]
                name = s.get("name", "")
                # 只要 A 股: 深市 000/001/002/003/300 开头, 沪市 600/601/603/605/688 开头
                if market == 0 and (code.startswith("000") or code.startswith("001") or
                                    code.startswith("002") or code.startswith("003") or
                                    code.startswith("300")):
                    all_stocks.append({"code": code, "market": market, "name": name})
                elif market == 1 and (code.startswith("600") or code.startswith("601") or
                                      code.startswith("603") or code.startswith("605") or
                                      code.startswith("688")):
                    all_stocks.append({"code": code, "market": market, "name": name})
            start += len(stocks)
            if len(stocks) < 1000:
                break

    return all_stocks


def download_stock(client, code, market, count=800):
    """下载单只股票日线数据。"""
    try:
        df = client.get_security_bars_dataframe(
            category=9, market=market, code=code, start=0, count=count
        )
        if df is None or df.empty:
            return None
        df["ts_code"] = f"{code}.{'SZ' if market == 0 else 'SH'}"
        df["trade_date"] = pd.to_datetime(df["datetime"])
        df = df[["ts_code", "trade_date", "open", "high", "low", "close", "vol", "amount"]]
        df = df.sort_values("trade_date").drop_duplicates("trade_date").reset_index(drop=True)
        return df
    except:
        return None


def main():
    import tdxrs

    print("Connecting to TDX ...")
    client = tdxrs.TdxHqClient()
    client.connect_to_any()
    print(f"  Connected: {client.is_connected()}")

    # 1. 获取股票列表
    print("\n[1/3] Getting A-share stock list ...")
    stock_list = get_a_share_list(client)
    print(f"  Found {len(stock_list)} A-share stocks")

    # 2. 下载数据 (最多800只)
    max_stocks = 800
    target_stocks = stock_list[:max_stocks]
    print(f"\n[2/3] Downloading {len(target_stocks)} stocks (800 bars each) ...")

    all_dfs = []
    success = 0
    failed = 0
    start_time = time.time()

    for i, stock in enumerate(target_stocks):
        code = stock["code"]
        market = stock["market"]

        df = download_stock(client, code, market, count=800)
        if df is not None and len(df) > 100:
            all_dfs.append(df)
            success += 1
        else:
            failed += 1

        if (i + 1) % 50 == 0:
            elapsed = time.time() - start_time
            rate = (i + 1) / elapsed
            eta = (len(target_stocks) - i - 1) / rate
            print(f"  [{i+1}/{len(target_stocks)}] OK={success} FAIL={failed} ETA={eta:.0f}s")

    client.disconnect()

    if not all_dfs:
        print("No data downloaded!")
        return

    # 3. 合并保存
    print(f"\n[3/3] Merging and saving ...")
    result = pd.concat(all_dfs, ignore_index=True)
    result = result.sort_values(["ts_code", "trade_date"]).reset_index(drop=True)

    # 计算收益率
    result["returns"] = result.groupby("ts_code")["close"].pct_change()
    result["next_return"] = result.groupby("ts_code")["returns"].shift(-1)

    output_path = DATA_DIR / "daily.parquet"
    result.to_parquet(output_path, index=False)

    elapsed = time.time() - start_time
    print(f"\n{'='*60}")
    print(f"  Download complete!")
    print(f"  Stocks: {result['ts_code'].nunique()}")
    print(f"  Rows: {len(result):,}")
    print(f"  Date: {result['trade_date'].min().date()} ~ {result['trade_date'].max().date()}")
    print(f"  Time: {elapsed:.0f}s")
    print(f"  Saved: {output_path}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
