import sys, json
sys.stdout.reconfigure(encoding='utf-8')
import pandas as pd

# 1. 检查百度经济新闻数据
print("=== news_baidu_economic.parquet ===")
try:
    df1 = pd.read_parquet(r"d:\claude\yinziwajue\data\raw\news_baidu_economic.parquet")
    print(f"行数: {len(df1):,}")
    print(f"列: {list(df1.columns)}")
    print(f"日期范围: {df1.iloc[:,0].min()} -> {df1.iloc[:,0].max()}")
    print(f"样例:")
    print(df1.head(3).to_string())
except Exception as e:
    print(f"读取失败: {e}")

print()

# 2. 检查CCTV新闻数据
print("=== news_cctv.parquet ===")
try:
    df2 = pd.read_parquet(r"d:\claude\yinziwajue\data\raw\news_cctv.parquet")
    print(f"行数: {len(df2):,}")
    print(f"列: {list(df2.columns)}")
    print(f"日期范围: {df2.iloc[:,0].min()} -> {df2.iloc[:,0].max()}")
    print(f"样例:")
    print(df2.head(3).to_string())
except Exception as e:
    print(f"读取失败: {e}")

print()

# 3. 检查akshare是否有减持公告接口
print("=== akshare 减持公告接口测试 ===")
try:
    import akshare as ak
    # 测试股东减持接口
    df_reduce = ak.stock_dzjy_mrtj()
    print(f"大宗交易每日统计: {len(df_reduce)} 行")
    print(f"列: {list(df_reduce.columns)}")
except Exception as e:
    print(f"大宗交易: {e}")

try:
    # 测试股东减持
    df_holder = ak.stock_dzjy_sctj()
    print(f"大宗交易: {len(df_holder)} 行")
except Exception as e:
    print(f"大宗交易2: {e}")

# 4. 测试公告接口
try:
    df_notice = ak.stock_notice_report(symbol="全部", date="20260606")
    print(f"公告数据: {len(df_notice)} 行")
    print(f"列: {list(df_notice.columns)}")
    if len(df_notice) > 0:
        print(df_notice.head(3).to_string())
except Exception as e:
    print(f"公告接口: {e}")

# 5. 测试个股公告
try:
    df_info = ak.stock_individual_info_em(symbol="002749")
    print(f"\n002749 个股信息:")
    print(df_info.to_string())
except Exception as e:
    print(f"个股信息: {e}")
