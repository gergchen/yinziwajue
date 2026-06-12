# -*- coding: utf-8 -*-
"""新闻因子集成 - 接入回测系统"""
import pandas as pd
import numpy as np
from pathlib import Path

def compute_news_factors(df, cache_dir='d:/claude/yinziwajue/data/raw'):
    df = df.copy()
    cctv_path = Path(cache_dir) / 'news_cctv.parquet'
    baidu_path = Path(cache_dir) / 'news_baidu_economic.parquet'
    news_frames = []
    if cctv_path.exists():
        try:
            news_frames.append(pd.read_parquet(cctv_path))
        except: pass
    if baidu_path.exists():
        try:
            news_frames.append(pd.read_parquet(baidu_path))
        except: pass
    if not news_frames:
        df['news_sentiment'] = 0
        df['news_surge'] = 0
        return df
    news = pd.concat(news_frames, ignore_index=True)
    pos_kw = ['利好','支持','鼓励','促进','增长','上涨','突破','创新高','牛市','反弹','增持','回购']
    neg_kw = ['利空','限制','收紧','下跌','暴跌','熊市','风险','警告','监管','处罚','减持','爆雷']
    text_col = 'content' if 'content' in news.columns else 'title'
    if text_col not in news.columns:
        df['news_sentiment'] = 0
        df['news_surge'] = 0
        return df
    def _count(text, kws):
        if pd.isna(text): return 0
        return sum(1 for kw in kws if kw in str(text))
    news['pos'] = news[text_col].apply(lambda x: _count(x, pos_kw))
    news['neg'] = news[text_col].apply(lambda x: _count(x, neg_kw))
    news['date'] = pd.to_datetime(news['date'])
    daily = news.groupby('date').agg(
        news_count=('pos','count'), pos_sum=('pos','sum'), neg_sum=('neg','sum')
    ).reset_index()
    daily['total'] = daily['pos_sum'] + daily['neg_sum']
    daily['news_sentiment'] = np.where(daily['total'] > 0, (daily['pos_sum'] - daily['neg_sum']) / daily['total'], 0)
    daily = daily.sort_values('date')
    daily['_ma20'] = daily['news_count'].rolling(20, min_periods=5).mean()
    daily['news_surge'] = daily['news_count'] / daily['_ma20'].replace(0, np.nan)
    daily['news_surge'] = daily['news_surge'].fillna(1.0)
    daily = daily.rename(columns={'date': 'trade_date'})
    df = df.merge(daily[['trade_date', 'news_sentiment', 'news_surge']], on='trade_date', how='left')
    df['news_sentiment'] = df['news_sentiment'].fillna(0)
    df['news_surge'] = df['news_surge'].fillna(1.0)
    return df

NEWS_FACTOR_CONFIG = {
    'news_sentiment': {'direction': 'long',  'weight': 0.6, 'category': 'news'},
    'news_surge':     {'direction': 'short', 'weight': 0.5, 'category': 'news'},
}
