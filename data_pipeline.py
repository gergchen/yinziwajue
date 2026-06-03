"""
AStock Data Pipeline
============================================================
Unified data access layer. Single source of truth.
Only official data sources allowed.
"""
import socket
socket.setdefaulttimeout(10)

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from pathlib import Path
from pytdx.hq import TdxHq_API
from config import TDX_SERVERS, CACHE_DIR, PARQUET_FILE, STOCK_NAMES

# ============================================================
# TDX Realtime (通达信实时行情)
# ============================================================
class TdxDataSource:
    """通达信数据源"""
    
    def __init__(self):
        self.api = TdxHq_API()
        self.connected = False
    
    def connect(self):
        """连接服务器"""
        for host, port in TDX_SERVERS:
            try:
                if self.api.connect(host, port):
                    self.connected = True
                    return True
            except:
                continue
        return False
    
    def disconnect(self):
        """断开连接"""
        try:
            self.api.disconnect()
            self.connected = False
        except:
            pass
    
    def get_market(self, code):
        """判断市场: 6/9=上海(1), 其他=深圳(0)"""
        return 1 if code.startswith('6') or code.startswith('9') else 0
    
    def get_quotes(self, codes):
        """
        获取实时行情
        
        Args:
            codes: 股票代码列表 ['000001', '600000']
        
        Returns:
            list of dict: [{code, price, change, volume, ...}]
        """
        if not self.connected:
            if not self.connect():
                return []
        
        try:
            params = [(self.get_market(c), c) for c in codes]
            data = self.api.get_security_quotes(params)
            
            results = []
            if data:
                for d in data:
                    code = d.get('code', '')
                    price = d.get('price', 0)
                    last_close = d.get('last_close', 0)
                    
                    if price > 0 and last_close > 0:
                        change = (price - last_close) / last_close * 100
                        results.append({
                            'code': code,
                            'name': STOCK_NAMES.get(code, code),
                            'price': price,
                            'last_close': last_close,
                            'change': round(change, 2),
                            'open': d.get('open', 0),
                            'high': d.get('high', 0),
                            'low': d.get('low', 0),
                            'volume': d.get('vol', 0),
                            'amount': d.get('amount', 0),
                            'bid1': d.get('bid1', 0),
                            'ask1': d.get('ask1', 0),
                        })
            
            return results
        except Exception as e:
            print(f"Quote error: {e}")
            self.disconnect()
            return []
    
    def is_active(self, code):
        """检查股票是否在交易"""
        quotes = self.get_quotes([code])
        return len(quotes) > 0 and quotes[0]['volume'] > 0


# ============================================================
# Factor Data (因子数据)
# ============================================================
class FactorDataSource:
    """因子数据源 (从parquet加载)"""
    
    def __init__(self):
        self.df = None
        self.last_date = None
    
    def load(self, window=120):
        """加载因子数据"""
        if not PARQUET_FILE.exists():
            print(f"Factor file not found: {PARQUET_FILE}")
            return False
        
        try:
            df = pd.read_parquet(PARQUET_FILE)
            df = df.replace([np.inf, -np.inf], np.nan)
            df = df.sort_values(['ts_code', 'trade_date'])
            
            # Keep last N days
            all_dates = sorted(df['trade_date'].unique())
            recent_dates = all_dates[-window:]
            df = df[df['trade_date'].isin(recent_dates)].copy()
            
            self.df = df
            self.last_date = df['trade_date'].max()
            return True
        except Exception as e:
            print(f"Load error: {e}")
            return False
    
    def get_latest(self):
        """获取最新一天的数据"""
        if self.df is None:
            self.load()
        return self.df[self.df['trade_date'] == self.last_date].copy()
    
    def get_stock_history(self, code, days=30):
        """获取单只股票历史"""
        if self.df is None:
            self.load()
        
        ts_code = f"{code}.SZ" if code.startswith(('0', '3')) else f"{code}.SH"
        stock_data = self.df[self.df['ts_code'] == ts_code].tail(days)
        return stock_data


# ============================================================
# Official Announcements (官方公告)
# ============================================================
class AnnouncementSource:
    """官方公告数据源"""
    
    def __init__(self):
        self.cache = {}
    
    def get_today_notices(self):
        """获取今日交易所公告"""
        try:
            import akshare as ak
            date_str = datetime.now().strftime('%Y%m%d')
            
            if date_str in self.cache:
                return self.cache[date_str]
            
            df = ak.stock_notice_report(symbol='全部', date=date_str)
            if df is None or df.empty:
                return []
            
            notices = []
            for _, row in df.head(100).iterrows():
                code = str(row.iloc[0]).strip() if len(row) > 0 else ''
                title = str(row.iloc[1]).strip() if len(row) > 1 else ''
                notice_type = str(row.iloc[2]).strip() if len(row) > 2 else ''
                
                if code and title and title != 'nan':
                    notices.append({
                        'code': code,
                        'title': title,
                        'type': notice_type if notice_type != 'nan' else '',
                        'source': 'exchange',
                    })
            
            self.cache[date_str] = notices
            return notices
        except Exception as e:
            print(f"Notice error: {e}")
            return []
    
    def analyze_sentiment(self, notices):
        """分析公告情感"""
        POSITIVE = ['业绩预增', '净利润增长', '营收增长', '中标', '签约', 
                    '合作', '回购', '增持', '超预期', '分红']
        NEGATIVE = ['业绩预减', '净利润下降', '亏损', '减持', '质押', 
                    '处罚', '调查', '退市', '风险', '被ST']
        
        results = {'positive': [], 'negative': [], 'neutral': []}
        
        for n in notices:
            text = n['title']
            pos = sum(1 for kw in POSITIVE if kw in text)
            neg = sum(1 for kw in NEGATIVE if kw in text)
            
            if pos > neg:
                results['positive'].append(n)
            elif neg > pos:
                results['negative'].append(n)
            else:
                results['neutral'].append(n)
        
        return results


# ============================================================
# Unified Data Access
# ============================================================
class DataPipeline:
    """统一数据管道"""
    
    def __init__(self):
        self.tdx = TdxDataSource()
        self.factors = FactorDataSource()
        self.announcements = AnnouncementSource()
    
    def get_realtime(self, codes):
        """获取实时行情"""
        return self.tdx.get_quotes(codes)
    
    def get_factor_data(self):
        """获取因子数据"""
        return self.factors.get_latest()
    
    def get_announcements(self):
        """获取官方公告"""
        return self.announcements.get_today_notices()
    
    def is_stock_active(self, code):
        """检查股票是否在交易"""
        return self.tdx.is_active(code)
    
    def close(self):
        """关闭连接"""
        self.tdx.disconnect()


# Global instance
pipeline = DataPipeline()
