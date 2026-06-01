"""
download_all_market.py - 全市场 A 股下载
============================================================
"""
import os, sys, time, pandas as pd
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
from config import DATA_DIR


def get_stock_list(client, market):
    """获取指定市场的 A 股列表"""
    stocks = []
    start = 0
    while True:
        batch = client.get_security_list(market=market, start=start)
        if not batch:
            break
        for s in batch:
            code = s["code"]
            if market == 0:  # 深市
                if code.startswith(("000", "001", "002", "003", "300", "301")):
                    stocks.append(code)
            else:  # 沪市
                if code.startswith(("600", "601", "603", "605", "688", "689")):
                    stocks.append(code)
        start += len(batch)
        if len(batch) < 1000:
            break
    return stocks


def main():
    import tdxrs
    print("Connecting to TDX ...")
    client = tdxrs.TdxHqClient()
    client.connect_to_any()

    # Get stock lists
    sz_stocks = get_stock_list(client, 0)
    sh_stocks = get_stock_list(client, 1)
    print(f"  SZ: {len(sz_stocks)} stocks, SH: {len(sh_stocks)} stocks")
    print(f"  Total: {len(sz_stocks) + len(sh_stocks)} stocks")

    all_dfs = []
    success = 0
    failed = 0
    start_time = time.time()

    # Download SZ
    print(f"\nDownloading SZ ({len(sz_stocks)} stocks) ...")
    for i, code in enumerate(sz_stocks):
        try:
            df = client.get_security_bars_dataframe(category=9, market=0, code=code, start=0, count=800)
            if df is not None and len(df) > 100:
                df["ts_code"] = f"{code}.SZ"
                df["trade_date"] = pd.to_datetime(df["datetime"])
                df = df[["ts_code", "trade_date", "open", "high", "low", "close", "vol", "amount"]]
                df = df.sort_values("trade_date").drop_duplicates("trade_date").reset_index(drop=True)
                all_dfs.append(df)
                success += 1
        except:
            failed += 1
        if (i + 1) % 200 == 0:
            elapsed = time.time() - start_time
            print(f"  [{i+1}/{len(sz_stocks)}] OK={success} FAIL={failed} ({elapsed:.0f}s)")

    # Download SH
    print(f"\nDownloading SH ({len(sh_stocks)} stocks) ...")
    for i, code in enumerate(sh_stocks):
        try:
            df = client.get_security_bars_dataframe(category=9, market=1, code=code, start=0, count=800)
            if df is not None and len(df) > 100:
                df["ts_code"] = f"{code}.SH"
                df["trade_date"] = pd.to_datetime(df["datetime"])
                df = df[["ts_code", "trade_date", "open", "high", "low", "close", "vol", "amount"]]
                df = df.sort_values("trade_date").drop_duplicates("trade_date").reset_index(drop=True)
                all_dfs.append(df)
                success += 1
        except:
            failed += 1
        if (i + 1) % 200 == 0:
            elapsed = time.time() - start_time
            print(f"  [{i+1}/{len(sh_stocks)}] OK={success} FAIL={failed} ({elapsed:.0f}s)")

    client.disconnect()

    if not all_dfs:
        print("No data!")
        return

    result = pd.concat(all_dfs, ignore_index=True)
    result = result.sort_values(["ts_code", "trade_date"]).reset_index(drop=True)
    result["returns"] = result.groupby("ts_code")["close"].pct_change()
    result["next_return"] = result.groupby("ts_code")["returns"].shift(-1)

    output_path = DATA_DIR / "daily.parquet"
    result.to_parquet(output_path, index=False)

    elapsed = time.time() - start_time
    print(f"\n{'='*60}")
    print(f"  Done! {result['ts_code'].nunique()} stocks, {len(result):,} rows")
    print(f"  Date: {result['trade_date'].min().date()} ~ {result['trade_date'].max().date()}")
    print(f"  Time: {elapsed:.0f}s")
    print(f"  Saved: {output_path}")
    print(f"{'='*60}")

if __name__ == "__main__":
    main()
