"""
新闻因子模块 (入门级 - 免费)
============================================================
使用 akshare 的新闻数据源:
  - news_cctv: 央视新闻联播
  - news_economic_baidu: 百度经济新闻

因子设计:
  news_count: 新闻数量 (关注度)
  news_surge: 新闻量突增 (事件驱动)
  policy_sentiment: 政策关键词情绪
============================================================
"""
import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime
import re


# 政策关键词 (正面/负面)
POLICY_KEYWORDS = {
    'positive': ['利好', '支持', '鼓励', '促进', '增长', '上涨', '突破', '创新高', '牛市', '反弹'],
    'negative': ['利空', '限制', '收紧', '下跌', '暴跌', '熊市', '风险', '警告', '监管', '处罚'],
}


def download_cctv_news(start_date='20220901', end_date=None, cache_dir='d:/claude/yinziwajue/data/raw'):
    if end_date is None:
        end_date = datetime.now().strftime('%Y%m%d')
    """
    下载央视新闻联播数据。
    
    返回: DataFrame with columns [date, title, content]
    """
    import akshare as ak
    
    cache_path = Path(cache_dir) / "news_cctv.parquet"
    if cache_path.exists():
        print(f"  Loading cached CCTV news: {cache_path}")
        return pd.read_parquet(cache_path)
    
    print(f"  Downloading CCTV news ({start_date} ~ {end_date}) ...")
    all_news = []
    
    # 按日期下载
    current = pd.Timestamp(start_date)
    end = pd.Timestamp(end_date)
    
    while current <= end:
        date_str = current.strftime('%Y%m%d')
        try:
            df = ak.news_cctv(date=date_str)
            if df is not None and len(df) > 0:
                df['date'] = current
                all_news.append(df)
        except Exception as e:
            pass  # 跳过没有新闻的日期
        
        current += pd.Timedelta(days=1)
        
        # 进度提示
        if current.day == 1:
            print(f"    {current.strftime('%Y-%m')} ...")
    
    if not all_news:
        print("  [WARN] No CCTV news downloaded")
        return pd.DataFrame()
    
    result = pd.concat(all_news, ignore_index=True)
    result.to_parquet(cache_path, index=False)
    print(f"  Saved {len(result)} news to {cache_path}")
    return result


def download_baidu_economic_news(cache_dir='d:/claude/yinziwajue/data/raw'):
    """
    下载百度经济新闻数据。
    
    返回: DataFrame with columns [date, title, content]
    """
    import akshare as ak
    
    cache_path = Path(cache_dir) / "news_baidu_economic.parquet"
    if cache_path.exists():
        print(f"  Loading cached Baidu news: {cache_path}")
        return pd.read_parquet(cache_path)
    
    print("  Downloading Baidu economic news ...")
    try:
        df = ak.news_economic_baidu()
        if df is not None and len(df) > 0:
            # 重命名列
            df.columns = ['date', 'time', 'country', 'event', 'impact', 'forecast', 'actual', 'importance']
            df['date'] = pd.to_datetime(df['date'])
            df.to_parquet(cache_path, index=False)
            print(f"  Saved {len(df)} news to {cache_path}")
            return df
    except Exception as e:
        print(f"  [ERROR] {e}")
    
    return pd.DataFrame()


def compute_news_factors(df, news_df, factor_type='cctv'):
    """
    计算新闻因子, 添加到股票 DataFrame。
    
    参数:
      df: 股票数据 (包含 ts_code, trade_date)
      news_df: 新闻数据 (包含 date, title, content)
      factor_type: 'cctv' 或 'baidu'
    
    返回: 添加了新闻因子的 DataFrame
    """
    df = df.copy()
    
    if news_df is None or len(news_df) == 0:
        print("  [WARN] No news data, skipping news factors")
        # 添加空因子列
        df['news_count'] = 0
        df['news_surge'] = 0
        df['policy_sentiment'] = 0
        return df
    
    # 1. 计算每日新闻数量
    if factor_type == 'cctv':
        # 央视新闻: 按日期统计
        daily_count = news_df.groupby('date').size().reset_index(name='news_count')
        daily_count['date'] = pd.to_datetime(daily_count['date'])
    else:
        # 百度新闻: 按日期统计
        daily_count = news_df.groupby('date').size().reset_index(name='news_count')
        daily_count['date'] = pd.to_datetime(daily_count['date'])
    
    # 2. 计算新闻量突增 (今日量 / 20日均量)
    daily_count = daily_count.sort_values('date')
    daily_count['news_ma20'] = daily_count['news_count'].rolling(20, min_periods=5).mean()
    daily_count['news_surge'] = daily_count['news_count'] / daily_count['news_ma20'].replace(0, np.nan)
    
    # 3. 计算政策情绪 (关键词统计)
    if 'content' in news_df.columns or 'title' in news_df.columns:
        text_col = 'content' if 'content' in news_df.columns else 'title'
        
        def count_keywords(text, keywords):
            if pd.isna(text):
                return 0
            text = str(text)
            return sum(1 for kw in keywords if kw in text)
        
        news_df['positive_count'] = news_df[text_col].apply(lambda x: count_keywords(x, POLICY_KEYWORDS['positive']))
        news_df['negative_count'] = news_df[text_col].apply(lambda x: count_keywords(x, POLICY_KEYWORDS['negative']))
        
        # 每日情绪分数 = (正面 - 负面) / 总数
        daily_sentiment = news_df.groupby('date').agg({
            'positive_count': 'sum',
            'negative_count': 'sum'
        }).reset_index()
        daily_sentiment['total'] = daily_sentiment['positive_count'] + daily_sentiment['negative_count']
        daily_sentiment['policy_sentiment'] = np.where(
            daily_sentiment['total'] > 0,
            (daily_sentiment['positive_count'] - daily_sentiment['negative_count']) / daily_sentiment['total'],
            0
        )
        daily_sentiment['date'] = pd.to_datetime(daily_sentiment['date'])
        
        # 合并
        daily_count = daily_count.merge(daily_sentiment[['date', 'policy_sentiment']], on='date', how='left')
    
    # 4. 合并到股票数据
    # 重命名日期列以匹配
    daily_count = daily_count.rename(columns={'date': 'trade_date'})
    
    # 合并
    df = df.merge(daily_count[['trade_date', 'news_count', 'news_surge', 'policy_sentiment']], 
                  on='trade_date', how='left')
    
    # 填充缺失值
    for col in ['news_count', 'news_surge', 'policy_sentiment']:
        if col in df.columns:
            df[col] = df[col].fillna(0)
    
    return df


# 新闻因子配置
NEWS_FACTOR_CONFIG = {
    'news_count':       {'direction': 'short', 'weight': 0.5, 'category': 'news'},
    'news_surge':       {'direction': 'short', 'weight': 0.7, 'category': 'news'},
    'policy_sentiment': {'direction': 'long',  'weight': 0.6, 'category': 'news'},
}
