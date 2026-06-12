"""
system_dashboard.py — A股因子交易系统 v3 | 全中文化 + 量化高端UI
"""
import streamlit as st
import plotly.graph_objects as go
import pandas as pd, numpy as np, json, subprocess, time
from datetime import datetime
from pathlib import Path

st.set_page_config(page_title="A股因子交易系统", page_icon=" ", layout="wide", initial_sidebar_state="collapsed")
PROJECT_ROOT = Path(r"d:\claude\yinziwajue")

st.markdown("""<style>
.stApp{background:linear-gradient(180deg,#0a0e1a 0%,#0d1117 50%,#0a0e1a 100%)}
.main .block-container{padding-top:1.5rem;max-width:1400px}
.kpi-card{background:linear-gradient(135deg,rgba(20,27,45,.9),rgba(13,17,23,.9));border:1px solid rgba(56,189,248,.15);border-radius:16px;padding:24px 20px;text-align:center;position:relative;overflow:hidden}
.kpi-card::before{content:'';position:absolute;top:0;left:0;right:0;height:3px;background:linear-gradient(90deg,#38bdf8,#818cf8,#a78bfa)}
.kpi-icon{font-size:1.8em;margin-bottom:8px}
.kpi-value{font-size:2.2em;font-weight:700;letter-spacing:-.02em}
.kpi-label{font-size:.85em;color:#94a3b8;margin-top:6px;font-weight:500}
.kpi-sub{font-size:.78em;color:#64748b;margin-top:4px}
.kpi-green{color:#34d399}.kpi-red{color:#f87171}.kpi-blue{color:#38bdf8}.kpi-yellow{color:#fbbf24}.kpi-purple{color:#a78bfa}
.stTabs [data-baseweb="tab-list"]{gap:4px;background:rgba(20,27,45,.6);border-radius:12px;padding:6px;border:1px solid rgba(56,189,248,.1)}
.stTabs [data-baseweb="tab"]{font-size:.95em!important;font-weight:600!important;padding:10px 20px!important;border-radius:8px!important;color:#94a3b8!important;background:transparent!important}
.stTabs [aria-selected="true"]{background:linear-gradient(135deg,rgba(56,189,248,.15),rgba(129,140,248,.15))!important;color:#38bdf8!important}
.stTabs [data-baseweb="tab-border"]{display:none}
.section-title{font-size:1.1em;font-weight:700;color:#e2e8f0;padding-bottom:8px;margin-bottom:16px;border-bottom:2px solid rgba(56,189,248,.2)}
div[data-testid="stMetric"]{background:rgba(20,27,45,.6);border:1px solid rgba(56,189,248,.1);border-radius:12px;padding:16px}
div[data-testid="stMetric"] label{color:#94a3b8!important;font-weight:500!important}
.badge{display:inline-block;padding:3px 10px;border-radius:20px;font-size:.75em;font-weight:600}
.badge-ok{background:rgba(52,211,153,.15);color:#34d399}.badge-warn{background:rgba(251,191,36,.15);color:#fbbf24}.badge-fail{background:rgba(248,113,113,.15);color:#f87171}
</style>""", unsafe_allow_html=True)

try:
    from analysis.realtime_engine import RealtimeAnalysisEngine
    ANALYSIS_AVAILABLE = True
except ImportError:
    ANALYSIS_AVAILABLE = False

FACTOR_CN={"ATR_20":"20日ATR","amihud_5":"5日非流动性","amount_change":"成交额变化","atr_stop":"ATR止损","bollinger_pos":"布林带位置","bollinger_upper":"布林上轨","close_position":"收盘位置","close_position_extreme":"收盘极端","decline_fade":"下跌衰竭","dist_52w_high":"距52周高点","down_efficiency":"下跌效率","downside_deviation":"下行偏差","efficiency_ratio":"效率系数","gap_reversal":"跳空反转","high_low_ratio":"高低比","intraday_mom":"日内动量","intraday_range":"日内振幅","ma_gap_5_20":"5-20均线差","ma_gap_20_60":"20-60均线差","max_recovery_speed":"最大恢复速度","mean_reversion_20":"20日均值回归","momentum_20":"20日动量","momentum_60":"60日动量","momentum_120":"120日动量","momentum_acceleration":"动量加速","momentum_exhaustion":"动量衰竭","momentum_quality":"动量质量","obv_trend":"OBV趋势","overnight_ret":"隔夜收益","price_above_ma60":"价格超MA60","range_compress":"振幅压缩","relative_strength_60":"60日相对强度","return_consistency":"收益一致性","return_skew_20":"20日收益偏度","rev_1":"1日反转","rev_3":"3日反转","rev_5":"5日反转","rolling_sharpe_60":"60日滚动夏普","rsi_14":"14日RSI","rsi_6":"6日RSI","rsi_overbought":"RSI超买","smart_money_flow":"主力资金流","smart_money_outflow":"主力流出","trend_strength":"趋势强度","turnover_rate":"换手率","turnover_spike":"换手飙升","up_efficiency":"上涨效率","volatility_20":"20日波动率","volatility_60":"60日波动率","volume_climax":"量能高潮","volume_confirmed_mom":"量价确认动量","volume_price_corr":"量价相关性","volume_ratio":"量比","volume_reversal":"量价反转","volume_shock":"成交量冲击","volume_trend":"成交量趋势","volume_weighted_mom":"量加权动量","washout_composite":"洗盘综合"}
TASK_CN={"StockSignalMorning":"09:25 早盘信号","StockTradeMorning":"09:30 早盘交易","StockDataUpdate":"15:05 数据更新","StockNewsUpdate":"15:05 新闻更新","StockRebuildCache":"15:10 因子重建","StockFactorScan":"15:18 因子扫描","StockSignalAfternoon":"15:20 午盘信号","StockTradeAfternoon":"15:25 午盘交易","StockDailyReview":"15:35 日终复盘","StockFactorAttribution":"15:40 因子归因"}
FILE_CN={"data/raw/daily.parquet":"日线行情","data/cache/daily_full_factors.parquet":"因子缓存","data/announcements.parquet":"公告数据","data/block_trades.parquet":"大宗交易","data/raw/news_cctv.parquet":"CCTV新闻"}
TEST_CN={"test_factors.py":"因子计算","test_news_factors.py":"新闻因子","test_daily_review.py":"日终复盘","test_dual_session.py":"双时段交易","test_dynamic_weights.py":"动态权重","test_feishu_bot.py":"飞书机器人","test_p0_integration.py":"P0集成","test_p1_p2_p3.py":"P1/P2/P3","test_robust_optimization.py":"鲁棒优化","test_buy.py":"买入逻辑","test_ths_32.py":"同花顺接口"}
def cn_f(n):return FACTOR_CN.get(n,n)
def cn_t(n):return TASK_CN.get(n,n)
def cn_file(n):return FILE_CN.get(n,n)
def cn_test(n):return TEST_CN.get(n,n)

@st.cache_data(ttl=60)
def load_factor_scan():
    f=PROJECT_ROOT/"reports"/"factor_scan_result.json"
    if f.exists():
        with open(f,encoding="utf-8") as fp:return json.load(fp)
    return None
@st.cache_data(ttl=30)
def load_signal():
    f=PROJECT_ROOT/"reports"/"latest_signal.json"
    if f.exists():
        with open(f,encoding="utf-8") as fp:return json.load(fp)
    return None
@st.cache_data(ttl=60)
def load_trade_log():
    f=PROJECT_ROOT/"reports"/"trade_log.jsonl"
    if f.exists():
        r=[]
        with open(f,encoding="utf-8") as fp:
            for line in fp:
                try:r.append(json.loads(line))
                except:pass
        return r
    return []
@st.cache_data(ttl=30)
def load_paper_trades():
    f=PROJECT_ROOT/"reports"/"paper_trades.jsonl"
    if f.exists():
        r=[]
        with open(f,encoding="utf-8") as fp:
            for line in fp:
                try:r.append(json.loads(line))
                except:pass
        return r
    return []
@st.cache_data(ttl=30)
def load_account():
    f=PROJECT_ROOT/"paper_account.json"
    if not f.exists():return None
    with open(f,encoding="utf-8") as fp:acct=json.load(fp)
    prices={}
    raw=acct.get("positions",{})
    codes=list(raw.keys())
    if codes:
        try:
            import urllib.request
            tc=[]
            for c in codes:
                p="sh" if c.startswith(('6','5')) else "sz"
                tc.append(f"{p}{c}")
            url=f"http://qt.gtimg.cn/q={','.join(tc)}"
            req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"})
            with urllib.request.urlopen(req,timeout=5) as resp:data=resp.read().decode("gbk")
            for line in data.strip().split(";"):
                if "~" not in line:continue
                parts=line.split("~")
                if len(parts)>=40:
                    c,name=parts[2],parts[1]
                    p=float(parts[3]) if parts[3] else 0
                    if c and p>0:
                        prices[c]=p
                        if c in raw and (not raw[c].get("name") or raw[c]["name"]==c):raw[c]["name"]=name
        except:pass
    positions=[]
    total_mv,total_cost,total_pnl=0,0,0
    for code,pos in raw.items():
        qty=pos.get("qty",0);cost=pos.get("cost_price",0);cur=prices.get(code,cost)
        mv,cv=qty*cur,qty*cost;pnl=mv-cv;pnl_pct=(pnl/cv*100) if cv>0 else 0
        total_mv+=mv;total_cost+=cv;total_pnl+=pnl
        positions.append({"code":code,"name":pos.get("name",code),"qty":qty,"cost":cost,"current_price":round(cur,2),"market_value":round(mv,2),"pnl":round(pnl,2),"pnl_pct":round(pnl_pct,2),"buy_date":pos.get("buy_date","")})
    cash=acct.get("cash",0)
    realized=sum(t.get("pnl",0) for t in acct.get("trades",[]) if t.get("action")=="SELL")
    acct["positions"]=positions;acct["total_value"]=round(total_mv+cash,2)
    acct["total_market_value"]=round(total_mv,2);acct["realized_pnl"]=round(realized,2)
    acct["unrealized_pnl"]=round(total_pnl,2);acct["total_pnl"]=round(realized+total_pnl,2)
    acct["total_pnl_pct"]=round((realized+total_pnl)/(total_cost+abs(realized)+1)*100,2)
    acct["position_count"]=len(positions)
    return acct

account=load_account();signal=load_signal();scan=load_factor_scan()

# === Header ===
st.markdown(f"""<div style="display:flex;align-items:center;justify-content:space-between;padding:10px 0 20px 0">
<div style="display:flex;align-items:center;gap:16px"><div style="font-size:2.4em"> </div><div>
<div style="font-size:1.8em;font-weight:700;color:#e2e8f0">A股因子交易系统</div>
<div style="font-size:.85em;color:#64748b;margin-top:2px">量化因子驱动 | 自动信号生成 | 智能风控</div></div></div>
<div style="text-align:right"><div style="font-size:1.1em;color:#94a3b8;font-weight:600">{datetime.now().strftime("%Y-%m-%d %H:%M")}</div>
<div style="font-size:.8em;color:#64748b">数据自动刷新</div></div></div>""", unsafe_allow_html=True)

# === KPI ===
def kpi(col,icon,val,label,sub="",cls="kpi-blue"):
    with col:st.markdown(f'<div class="kpi-card"><div class="kpi-icon">{icon}</div><div class="kpi-value {cls}">{val}</div><div class="kpi-label">{label}</div><div class="kpi-sub">{sub}</div></div>',unsafe_allow_html=True)

tv=account.get("total_value",0) if account else 0
kpi(st.columns(5)[0]," ",f"{tv:,.0f}","总资产(元)",f"现金 {account.get('cash',0):,.0f}" if account else "")
tp=account.get("total_pnl",0) if account else 0
rp=account.get("realized_pnl",0) if account else 0
up=account.get("unrealized_pnl",0) if account else 0
kpi(st.columns(5)[1]," ",f"{tp:+,.0f}","累计盈亏(元)",f"已实现{rp:+,.0f} | 未实现{up:+,.0f}","kpi-green" if tp>=0 else "kpi-red")
regime=signal.get("regime_cn","加载中") if signal else "加载中"
pos=signal.get("position_ratio",0) if signal else 0
kpi(st.columns(5)[2]," ",regime,f"市场状态 | 仓位{pos*100:.0f}%","","kpi-purple")
strong=scan.get("strong_factors",0) if scan else 0
total_f=scan.get("scanned_factors",0) if scan else 0
kpi(st.columns(5)[3]," ",f"{strong}/{total_f}","有效因子(个)","IC>0.02为强因子","kpi-yellow")
kpi(st.columns(5)[4]," ",f"{account.get('position_count',0) if account else 0}","持仓股票(只)","最大5只","kpi-green")

# === Tabs ===
tab1,tab2,tab3,tab4,tab5,tab6,tab7,tab8=st.tabs(["  因子有效性","  信号与交易","  收益分析","  风险监控","  回测报告","  系统运维","  实时分析","  多因子分析"])

with tab1:
    if scan and "factor_ics" in scan:
        ics=scan["factor_ics"]
        rows=[]
        for fn,info in ics.items():
            ic=info.get("ic_mean",0)
            st_str="  强" if ic>0.02 else "  弱" if ic>0 else "  负"
            rows.append({"因子":cn_f(fn),"IC值":ic,"近期IC":info.get("ic_recent",ic),"IR比率":info.get("ic_ir",0),"正IC占比":info.get("ic_positive_rate",50),"趋势":"  上升" if info.get("trend")=="up" else "  下降","状态":st_str})
        df_ic=pd.DataFrame(rows).sort_values("IC值",ascending=True)
        colors=["#34d399" if "强" in s else "#fbbf24" if "弱" in s else "#f87171" for s in df_ic["状态"]]
        fig=go.Figure();fig.add_trace(go.Bar(y=df_ic["因子"],x=df_ic["IC值"],orientation="h",marker_color=colors,text=[f"{v:+.4f}" for v in df_ic["IC值"]],textposition="auto",textfont=dict(color="white",size=10)))
        fig.add_vline(x=0,line_dash="dash",line_color="white",opacity=.2)
        fig.add_vline(x=.02,line_dash="dot",line_color="#34d399",opacity=.3,annotation_text="强因子阈值")
        fig.update_layout(height=max(400,len(df_ic)*18),margin=dict(l=10,r=10,t=10,b=10),paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",font=dict(color="#e2e8f0",size=11),xaxis=dict(title="IC (信息系数)",gridcolor="rgba(255,255,255,.05)"))
        st.plotly_chart(fig,use_container_width=True)
        ca,cb=st.columns(2)
        with ca:
            st.markdown('<div class="section-title">  强因子 (IC > 0.02)</div>',unsafe_allow_html=True)
            sdf=df_ic[df_ic["状态"].str.contains("强")][["因子","IC值","近期IC","趋势","正IC占比"]].sort_values("IC值",ascending=False)
            st.dataframe(sdf,use_container_width=True,hide_index=True,column_config={"IC值":st.column_config.NumberColumn(format="%+.4f"),"近期IC":st.column_config.NumberColumn(format="%+.4f"),"正IC占比":st.column_config.NumberColumn(format="%.0f%%")})
        with cb:
            st.markdown('<div class="section-title">  已淘汰因子 (IC < 0)</div>',unsafe_allow_html=True)
            ndf=df_ic[df_ic["状态"].str.contains("负")][["因子","IC值","近期IC","趋势"]].sort_values("IC值").head(15)
            st.dataframe(ndf,use_container_width=True,hide_index=True,column_config={"IC值":st.column_config.NumberColumn(format="%+.4f"),"近期IC":st.column_config.NumberColumn(format="%+.4f")})
    else:st.warning("暂无因子扫描数据")

with tab2:
    cs,cl=st.columns(2)
    with cs:
        st.markdown('<div class="section-title">  最新选股信号</div>',unsafe_allow_html=True)
        if signal:
            st.markdown(f'<div style="background:rgba(20,27,45,.6);border:1px solid rgba(56,189,248,.1);border-radius:12px;padding:16px;margin-bottom:16px"><span style="color:#94a3b8">日期</span> <b style="color:#e2e8f0">{signal.get("date","")}</b> | <span style="color:#94a3b8">市场</span> <b style="color:#a78bfa">{signal.get("regime_cn","")}</b> | <span style="color:#94a3b8">仓位</span> <b style="color:#38bdf8">{signal.get("position_ratio",0)*100:.0f}%</b></div>',unsafe_allow_html=True)
            if signal.get("top_stocks"):
                sd=[{"排名":i+1,"代码":s.get("ts_code",""),"收盘价":s.get("close",0),"综合得分":s.get("score",0),"权重":s.get("weight",0)} for i,s in enumerate(signal["top_stocks"])]
                st.dataframe(pd.DataFrame(sd),use_container_width=True,hide_index=True,column_config={"收盘价":st.column_config.NumberColumn(format="%.2f"),"综合得分":st.column_config.NumberColumn(format="%.4f"),"权重":st.column_config.NumberColumn(format="%.2%%")})
            if signal.get("factor_weights"):
                fw=sorted(signal["factor_weights"].items(),key=lambda x:abs(x[1]),reverse=True)[:10]
                st.markdown('<div class="section-title">  信号因子权重</div>',unsafe_allow_html=True)
                st.dataframe(pd.DataFrame([(cn_f(k),v) for k,v in fw],columns=["因子","权重"]),use_container_width=True,hide_index=True)
    with cl:
        st.markdown('<div class="section-title">  交易日志</div>',unsafe_allow_html=True)
        tl=load_trade_log()
        if tl:
            ld=[{"日期":t.get("date",""),"代码":t.get("code",""),"排名":t.get("rank",""),"得分":t.get("composite_score",0),"主驱动因子":cn_f(t.get("top_drivers",[{}])[0].get("factor","-")) if t.get("top_drivers") else "-"} for t in reversed(tl[-15:])]
            st.dataframe(pd.DataFrame(ld),use_container_width=True,hide_index=True)
    st.markdown('<div class="section-title">  交易历史</div>',unsafe_allow_html=True)
    pt=load_paper_trades()
    if pt:
        td=[{"时间":t.get("time",""),"操作":"买入" if t.get("action")=="BUY" else "卖出","代码":t.get("code",""),"名称":t.get("name",""),"数量":t.get("qty",0),"价格":t.get("price",0),"盈亏":t.get("pnl",0),"原因":t.get("reason","")} for t in reversed(pt[-25:])]
        st.dataframe(pd.DataFrame(td),use_container_width=True,hide_index=True,column_config={"价格":st.column_config.NumberColumn(format="%.2f"),"盈亏":st.column_config.NumberColumn(format="%+.0f")})

with tab3:
    at=load_paper_trades()
    # 计算所有卖出交易的盈亏(包括未记录pnl的)
    _buys={}
    for t in at:
        if t.get("action")=="BUY":
            c=t.get("code","");_buys[c]={"price":t.get("price",0),"qty":t.get("qty",0)}
    for t in at:
        if t.get("action")=="SELL" and "pnl" not in t:
            c=t.get("code","");b=_buys.get(c,{})
            if b:
                t["pnl"]=round((t.get("price",0)-b["price"])*t.get("qty",0),2)
                t["pnl_pct"]=round((t.get("price",0)/b["price"]-1)*100,2) if b["price"]>0 else 0
            else:
                t["pnl"]=0;t["pnl_pct"]=0
    st_list=[t for t in at if t.get("action")=="SELL"]
    if st_list:
        wins=[t for t in st_list if t["pnl"]>0];losses=[t for t in st_list if t["pnl"]<0];n=len(st_list)
        wr=len(wins)/n*100 if n else 0;tw=sum(t["pnl"] for t in wins);tl_sum=sum(t["pnl"] for t in losses)
        aw=tw/len(wins) if wins else 0;al=tl_sum/len(losses) if losses else 0;pf=abs(tw/tl_sum) if tl_sum else 999;pr=abs(aw/al) if al else 999
        m1,m2,m3,m4,m5=st.columns(5)
        m1.metric("总交易",f"{n}笔");m2.metric("胜率",f"{wr:.0f}%",f"{len(wins)}赢/{len(losses)}亏");m3.metric("累计盈亏",f"{tw+tl_sum:+,.0f}");m4.metric("盈亏比",f"{pr:.2f}");m5.metric("利润因子",f"{pf:.2f}")
        cc,ce=st.columns(2)
        with cc:
            pv=[t["pnl"] for t in st_list];bc=["#34d399" if v>0 else "#f87171" for v in pv]
            fb=go.Figure();fb.add_trace(go.Bar(x=list(range(1,len(pv)+1)),y=pv,marker_color=bc,text=[f"{v:+,.0f}" for v in pv],textposition="auto"))
            fb.update_layout(height=300,title="逐笔盈亏",margin=dict(l=10,r=10,t=40,b=10),paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",font=dict(color="#e2e8f0"),xaxis=dict(gridcolor="rgba(255,255,255,.05)"),yaxis=dict(title="盈亏(元)",gridcolor="rgba(255,255,255,.05)"))
            st.plotly_chart(fb,use_container_width=True)
        with ce:
            init=170000;eq=[init]
            for t in st_list:eq.append(eq[-1]+t["pnl"])
            feq=go.Figure();feq.add_trace(go.Scatter(x=list(range(len(eq))),y=eq,mode="lines+markers",line=dict(color="#38bdf8",width=2),fill="tozeroy",fillcolor="rgba(56,189,248,.08)"))
            feq.add_hline(y=init,line_dash="dash",line_color="white",opacity=.2,annotation_text=f"初始资金{init:,}")
            feq.update_layout(height=300,title="资金曲线",margin=dict(l=10,r=10,t=40,b=10),paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",font=dict(color="#e2e8f0"),xaxis=dict(gridcolor="rgba(255,255,255,.05)"),yaxis=dict(title="资金(元)",gridcolor="rgba(255,255,255,.05)"))
            st.plotly_chart(feq,use_container_width=True)
        st.markdown('<div class="section-title">  因子归因分析</div>',unsafe_allow_html=True)
        logs=load_trade_log()
        if logs:
            fp={}
            for l in logs:
                for d in l.get("top_drivers",[]):
                    fn=d.get("factor","");code=l.get("code","")
                    ms=[t for t in st_list if t.get("code")==code]
                    if ms:fp[fn]=fp.get(fn,0)+ms[0].get("pnl",0)
            if fp:
                fpdf=pd.DataFrame(sorted(fp.items(),key=lambda x:-x[1]),columns=["因子","盈亏贡献"])
                fpdf["因子"]=fpdf["因子"].apply(cn_f)
                ffp=go.Figure();ffp.add_trace(go.Bar(x=fpdf["盈亏贡献"],y=fpdf["因子"],orientation="h",marker_color=["#34d399" if v>0 else "#f87171" for v in fpdf["盈亏贡献"]]))
                ffp.update_layout(height=max(200,len(fpdf)*25),margin=dict(l=10,r=10,t=10,b=10),paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",font=dict(color="#e2e8f0"))
                st.plotly_chart(ffp,use_container_width=True)
    else:st.info("尚无已平仓交易")

with tab4:
    if account and account.get("positions"):
        pos_list=account["positions"];r1,r2=st.columns(2)
        with r1:
            st.markdown('<div class="section-title">  持仓风险指标</div>',unsafe_allow_html=True)
            rd=[{"代码":p["code"],"名称":p.get("name",p["code"]),"现价":p.get("current_price",0),"成本":p.get("cost",0),"盈亏%":round(p.get("pnl_pct",0),2),"止损线":-5,"距止损":round(p.get("pnl_pct",0)-(-5),2),"状态":"  危险" if p.get("pnl_pct",0)-(-5)<=2 else "  警告" if p.get("pnl_pct",0)-(-5)<=5 else "  安全"} for p in pos_list]
            st.dataframe(pd.DataFrame(rd),use_container_width=True,hide_index=True,column_config={"现价":st.column_config.NumberColumn(format="%.2f"),"成本":st.column_config.NumberColumn(format="%.2f"),"盈亏%":st.column_config.NumberColumn(format="%+.2f%%")})
        with r2:
            st.markdown('<div class="section-title">  持仓集中度</div>',unsafe_allow_html=True)
            tmv=sum(p.get("market_value",0) for p in pos_list)
            if tmv>0:
                fp2=go.Figure();fp2.add_trace(go.Pie(labels=[f"{p['code']} {p.get('name','')}" for p in pos_list],values=[p.get("market_value",0) for p in pos_list],hole=.5,marker=dict(colors=["#38bdf8","#a78bfa","#34d399","#fbbf24","#f87171"])))
                fp2.update_layout(height=300,margin=dict(l=10,r=10,t=10,b=10),paper_bgcolor="rgba(0,0,0,0)",font=dict(color="#e2e8f0"))
                st.plotly_chart(fp2,use_container_width=True)
    else:st.info("当前无持仓")

with tab5:
    at=load_paper_trades()
    # 计算所有卖出交易的盈亏(包括未记录pnl的)
    _buys={}
    for t in at:
        if t.get("action")=="BUY":
            c=t.get("code","");_buys[c]={"price":t.get("price",0),"qty":t.get("qty",0)}
    for t in at:
        if t.get("action")=="SELL" and "pnl" not in t:
            c=t.get("code","");b=_buys.get(c,{})
            if b:
                t["pnl"]=round((t.get("price",0)-b["price"])*t.get("qty",0),2)
                t["pnl_pct"]=round((t.get("price",0)/b["price"]-1)*100,2) if b["price"]>0 else 0
            else:
                t["pnl"]=0;t["pnl_pct"]=0
    st_list=[t for t in at if t.get("action")=="SELL"]
    if st_list:
        st.markdown('<div class="section-title">  逐笔交易明细</div>',unsafe_allow_html=True)
        dt=[{"日期":t.get("time",""),"代码":t.get("code",""),"名称":t.get("name",""),"数量":t.get("qty",0),"价格":t.get("price",0),"盈亏":t.get("pnl",0),"盈亏%":t.get("pnl_pct",0),"原因":t.get("reason","")} for t in st_list]
        st.dataframe(pd.DataFrame(dt),use_container_width=True,hide_index=True,column_config={"价格":st.column_config.NumberColumn(format="%.2f"),"盈亏":st.column_config.NumberColumn(format="%+.0f"),"盈亏%":st.column_config.NumberColumn(format="%+.2f%%")})
        st.markdown('<div class="section-title">  按因子归因的盈亏</div>',unsafe_allow_html=True)
        logs=load_trade_log()
        if logs:
            fp3={}
            for l in logs:
                code=l.get("code","");ms=[t for t in st_list if t.get("code")==code]
                if not ms:continue
                pnl=ms[0]["pnl"]
                for d in l.get("top_drivers",[]):
                    fn=cn_f(d.get("factor",""))
                    if fn not in fp3:fp3[fn]={"pnl":0,"count":0}
                    fp3[fn]["pnl"]+=pnl;fp3[fn]["count"]+=1
            if fp3:
                fr=[{"因子":k,"贡献盈亏":v["pnl"],"关联次数":v["count"],"平均":v["pnl"]/v["count"]} for k,v in sorted(fp3.items(),key=lambda x:-x[1]["pnl"])]
                st.dataframe(pd.DataFrame(fr),use_container_width=True,hide_index=True,column_config={"贡献盈亏":st.column_config.NumberColumn(format="%+.0f"),"平均":st.column_config.NumberColumn(format="%+.0f")})
    else:st.info("尚无已平仓交易记录")

with tab6:
    from dashboard_data import get_test_results,get_data_freshness,get_task_status
    s1,s2,s3=st.columns(3)
    with s1:
        st.markdown('<div class="section-title">  数据层状态</div>',unsafe_allow_html=True)
        for f in get_data_freshness().get("files",[]):
            icon=" " if f["status"]=="OK" else " ";badge="badge-ok" if f["status"]=="OK" else "badge-warn"
            st.markdown(f'<div style="display:flex;align-items:center;gap:8px;padding:6px 0;border-bottom:1px solid rgba(255,255,255,.05)"><span>{icon}</span><span style="color:#e2e8f0;font-weight:500;flex:1">{cn_file(f["file"])}</span><span class="badge {badge}">{f.get("latest","N/A")}</span><span style="color:#64748b;font-size:.8em">{f["size_mb"]}MB</span></div>',unsafe_allow_html=True)
    with s2:
        st.markdown('<div class="section-title">  定时任务</div>',unsafe_allow_html=True)
        for t in get_task_status().get("tasks",[]):
            icon=" " if t["status"]=="Ready" else " "
            st.markdown(f'<div style="display:flex;align-items:center;gap:8px;padding:6px 0;border-bottom:1px solid rgba(255,255,255,.05)"><span>{icon}</span><span style="color:#e2e8f0;font-weight:500;flex:1">{cn_t(t["name"])}</span><span class="badge badge-ok">{t["status"]}</span></div>',unsafe_allow_html=True)
    with s3:
        st.markdown('<div class="section-title">  单元测试</div>',unsafe_allow_html=True)
        for f in get_test_results().get("files",[]):
            icon=" " if f["status"]=="PASS" else " ";badge="badge-ok" if f["status"]=="PASS" else "badge-fail"
            st.markdown(f'<div style="display:flex;align-items:center;gap:8px;padding:6px 0;border-bottom:1px solid rgba(255,255,255,.05)"><span>{icon}</span><span style="color:#e2e8f0;font-weight:500;flex:1">{cn_test(f["file"])}</span><span class="badge {badge}">{f["passed"]}/{f["total"]}</span></div>',unsafe_allow_html=True)

st.markdown(f'<div style="text-align:center;padding:20px 0;color:#475569;font-size:.8em;border-top:1px solid rgba(56,189,248,.1);margin-top:20px">更新: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")} | 刷新间隔: 30秒 | A股因子交易系统 v3</div>',unsafe_allow_html=True)


# === Tab 7: Real-time Analysis ===
with tab7:
    if not ANALYSIS_AVAILABLE:
        st.warning("实时分析模块未可用。请检查 analysis/ 目录是否存在。")
    else:
        # Load cached result or compute fresh
        _engine = RealtimeAnalysisEngine()
        _result = _engine.load_cache()

        if not _result:
            if st.button("启动实时分析", key="btn_run_analysis"):
                with st.spinner("正在分析..."):
                    _result = _engine.analyze()

        if _result:
            # KPI row
            _ts = _result.get("timestamp", "")
            _n_stocks = len(_result.get("stocks", {}))
            _fh = _result.get("factor_health", {})
            _n_healthy = sum(1 for v in _fh.values() if isinstance(v, dict) and v.get("status") == "healthy")
            _n_total = len(_fh)

            _c1, _c2, _c3 = st.columns(3)
            with _c1:
                st.metric("分析股票数", _n_stocks)
            with _c2:
                st.metric("上次更新", _ts[-8:] if _ts else "N/A")
            with _c3:
                st.metric("健康因子", f"{_n_healthy}/{_n_total}")

            # Factor Trend table
            st.markdown("### 因子趋势")
            _trend_rows = []
            for _s in _result.get("stocks", []):
                _t = _s.get("trend", {})
                _trend_rows.append({
                    "代码": _s.get("code", ""),
                    "名称": _s.get("name", ""),
                    "价格": _s.get("price", 0),
                    "涨跌%": _s.get("change", 0),
                    "趋势": _t.get("stage", "unknown"),
                    "置信度": _t.get("confidence", 0),
                    "vs 板块": _s.get("stock_vs_sector", "N/A"),
                })
            if _trend_rows:
                st.dataframe(pd.DataFrame(_trend_rows), use_container_width=True, hide_index=True)

            # Factor Health table
            st.markdown("### 因子健康度")
            _health_rows = []
            for _name, _info in _fh.items():
                if isinstance(_info, dict):
                    _health_rows.append({
                        "因子": _name,
                        "状态": _info.get("status", "unknown"),
                        "IC(20d)": _info.get("ic_20d", 0),
                        "IC均值": _info.get("ic_mean", 0),
                        "趋势": _info.get("trend", "N/A"),
                    })
            if _health_rows:
                st.dataframe(pd.DataFrame(_health_rows), use_container_width=True, hide_index=True)

            # Sector Flow table
            st.markdown("### 板块资金流")
            _sector_rows = []
            for _sec, _info in _result.get("sectors", {}).items():
                _sector_rows.append({
                    "板块": _sec,
                    "平均涨跌%": _info.get("sector_change", 0),
                    "流向": _info.get("flow_direction", "neutral"),
                    "股票数": _info.get("stock_count", 0),
                })
            if _sector_rows:
                st.dataframe(pd.DataFrame(_sector_rows), use_container_width=True, hide_index=True)

            # News Sentiment
            _news = _result.get("news", {})
            if _news:
                st.markdown("### 新闻情感")
                _news_stock_rows = []
                for _code, _info in _news.get("stocks", {}).items():
                    _news_stock_rows.append({
                        "代码": _code,
                        "情感": _info.get("sentiment", 0),
                        "新闻数": _info.get("headline_count", 0),
                        "利好": _info.get("positive", 0),
                        "利空": _info.get("negative", 0),
                        "中性": _info.get("neutral", 0),
                    })
                if _news_stock_rows:
                    st.dataframe(pd.DataFrame(_news_stock_rows), use_container_width=True, hide_index=True)

                _macro = _news.get("macro", {})
                if _macro.get("headlines"):
                    st.markdown("#### 宏观新闻")
                    for _h in _macro["headlines"][:5]:
                        st.write(f"- {_h}")

            # Full Market Scan
            st.markdown("### 全市场 Top50 扫描")
            if st.button("扫描全市场 Top50", key="btn_market_scan"):
                with st.spinner("正在扫描全市场..."):
                    _scan = _engine.scan_market_top50()
                if _scan.get("top50"):
                    _scan_rows = []
                    for _q in _scan["top50"]:
                        _scan_rows.append({
                            "代码": _q.get("code", ""),
                            "价格": _q.get("price", 0),
                            "涨跌%": _q.get("change", 0),
                            "成交量": _q.get("volume", 0),
                            "评分": _q.get("score", 0),
                            "板块": _q.get("sector", ""),
                        })
                    st.dataframe(pd.DataFrame(_scan_rows), use_container_width=True, hide_index=True)
                    st.caption(f"扫描 {_scan.get('total_scanned', 0)} 只，活跃 {_scan.get('active_stocks', 0)} 只")
                elif _scan.get("error"):
                    st.error(_scan["error"])
                else:
                    st.info("未找到活跃股票")

            # Refresh button
            if st.button("刷新分析", key="btn_refresh_analysis"):
                with st.spinner("正在重新分析..."):
                    _result = _engine.analyze()
                    st.rerun()
        else:
            st.info("点击上方按钮启动实时分析")

with tab8:
    st.markdown('<div class="section-title">  多因子分层回测</div>', unsafe_allow_html=True)
    
    # Import multi_factor module
    try:
        from multi_factor.pipeline import MultiFactorPipeline
        from multi_factor.report import ReportGenerator
        MF_AVAILABLE = True
    except ImportError:
        MF_AVAILABLE = False
    
    if not MF_AVAILABLE:
        st.warning("多因子模块未安装，请先运行: pip install -r requirements.txt")
    else:
        # Configuration section
        col1, col2, col3 = st.columns(3)
        with col1:
            _factor_options = ["ATR_20", "amihud_5", "amount_change", "momentum_20", "momentum_60", 
                              "rsi_14", "volatility_20", "turnover_rate", "volume_ratio", "trend_strength"]
            _selected_factors = st.multiselect("选择因子", _factor_options, default=["ATR_20", "amihud_5", "momentum_20"])
        with col2:
            _quantiles = st.selectbox("分位数", [3, 5, 7, 10], index=1)
        with col3:
            _rebalance = st.selectbox("调仓频率", ["D", "W", "M"], index=1)
        
        # Run button
        if st.button("运行多因子回测", key="btn_run_mf"):
            if not _selected_factors:
                st.error("请至少选择一个因子")
            else:
                with st.spinner("正在运行多因子回测..."):
                    try:
                        pipeline = MultiFactorPipeline(n_quantiles=_quantiles, rebalance_freq=_rebalance)
                        result = pipeline.run(factor_cols=_selected_factors, use_ic_weights=True)
                        st.session_state["mf_result"] = result
                    except Exception as e:
                        st.error(f"回测失败: {e}")
        
        # Display results
        if "mf_result" in st.session_state:
            result = st.session_state["mf_result"]
            report = result.get("report", {})
            weights = result.get("weights", {})
            data_info = result.get("data_info", {})
            
            # KPI cards
            st.markdown("###   回测概览")
            kpi1, kpi2, kpi3, kpi4 = st.columns(4)
            with kpi1:
                _summary = report.get("summary", {})
                st.metric("股票数", f"{data_info.get('n_stocks', 0):,}")
                st.metric("交易日", f"{data_info.get('n_dates', 0):,}")
            with kpi2:
                st.metric("Spread夏普", f"{_summary.get('spread_sharpe', 0):.2f}")
                st.metric("Spread年化", f"{_summary.get('spread_annual_return', 0)*100:.1f}%")
            with kpi3:
                st.metric("IC均值", f"{_summary.get('ic_mean', 0):.4f}")
                st.metric("IC IR", f"{_summary.get('ic_ir', 0):.2f}")
            with kpi4:
                st.metric("IC胜率", f"{_summary.get('ic_win_rate', 0)*100:.1f}%")
                st.metric("因子数", data_info.get('n_factors', 0))
            
            # Factor weights
            st.markdown("### ⚖️ 因子权重")
            _weight_rows = []
            for _f, _w in sorted(weights.items(), key=lambda x: x[1], reverse=True):
                _weight_rows.append({
                    "因子": cn_f(_f) if 'cn_f' in dir() else _f,
                    "权重": f"{_w:.4f}",
                    "权重%": f"{_w*100:.1f}%"
                })
            if _weight_rows:
                st.dataframe(pd.DataFrame(_weight_rows), use_container_width=True, hide_index=True)
            
            # Quantile performance chart
            st.markdown("###   分层收益曲线")
            _quantile_metrics = report.get("quantile_metrics", {})
            if _quantile_metrics:
                _q_returns = {}
                for _q, _metrics in _quantile_metrics.items():
                    if "daily_returns" in result["backtest"]["quantiles"].get(_q, {}):
                        _q_returns[_q] = result["backtest"]["quantiles"][_q]["daily_returns"]
                
                if _q_returns:
                    # Create cumulative return chart
                    fig = go.Figure()
                    _colors = ["#f87171", "#fb923c", "#fbbf24", "#34d399", "#38bdf8", "#818cf8", "#a78bfa", "#e879f9"]
                    for _i, (_q, _ret) in enumerate(sorted(_q_returns.items())):
                        _cum = (1 + _ret).cumprod()
                        fig.add_trace(go.Scatter(
                            x=_cum.index, y=_cum.values,
                            name=_q, mode='lines',
                            line=dict(color=_colors[_i % len(_colors)], width=2)
                        ))
                    fig.update_layout(
                        template="plotly_dark",
                        height=400,
                        xaxis_title="日期", yaxis_title="累计收益",
                        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
                    )
                    st.plotly_chart(fig, use_container_width=True)
            
            # Quantile metrics table
            st.markdown("###   分层指标对比")
            _q_table_rows = []
            for _q, _metrics in sorted(_quantile_metrics.items()):
                _q_table_rows.append({
                    "分位": _q,
                    "年化收益": f"{_metrics.get('annual_return', 0)*100:.1f}%",
                    "年化波动": f"{_metrics.get('annual_volatility', 0)*100:.1f}%",
                    "夏普比率": f"{_metrics.get('sharpe', 0):.2f}",
                    "最大回撤": f"{_metrics.get('max_drawdown', 0)*100:.1f}%"
                })
            if _q_table_rows:
                st.dataframe(pd.DataFrame(_q_table_rows), use_container_width=True, hide_index=True)
            
            # Spread metrics
            _spread = report.get("spread_metrics", {})
            if "error" not in _spread:
                st.markdown("###   Spread (Q5-Q1)")
                _spread_cols = st.columns(4)
                with _spread_cols[0]:
                    st.metric("年化收益", f"{_spread.get('annual_return', 0)*100:.1f}%")
                with _spread_cols[1]:
                    st.metric("夏普比率", f"{_spread.get('sharpe', 0):.2f}")
                with _spread_cols[2]:
                    st.metric("信息比", f"{_spread.get('information_ratio', 0):.2f}")
                with _spread_cols[3]:
                    st.metric("累计收益", f"{_spread.get('cumulative', 0)*100:.1f}%")
            
            # IC analysis
            _ic_metrics = report.get("ic_metrics", {})
            if _ic_metrics:
                st.markdown("###   IC分析")
                _ic_cols = st.columns(4)
                with _ic_cols[0]:
                    st.metric("IC均值", f"{_ic_metrics.get('mean', 0):.4f}")
                with _ic_cols[1]:
                    st.metric("IC标准差", f"{_ic_metrics.get('std', 0):.4f}")
                with _ic_cols[2]:
                    st.metric("IC IR", f"{_ic_metrics.get('ir', 0):.2f}")
                with _ic_cols[3]:
                    _pval = _ic_metrics.get('p_value', 1)
                    _sig = "**" if _pval < 0.01 else "*" if _pval < 0.05 else ""
                    st.metric("p值", f"{_pval:.4f}{_sig}")
                
                # IC time series chart
                if "series" in _ic_metrics:
                    _ic_series = _ic_metrics["series"]
                    if isinstance(_ic_series, pd.Series) and len(_ic_series) > 0:
                        fig_ic = go.Figure()
                        fig_ic.add_trace(go.Bar(
                            x=_ic_series.index, y=_ic_series.values,
                            name="IC", marker_color=np.where(_ic_series > 0, "#34d399", "#f87171")
                        ))
                        fig_ic.update_layout(
                            template="plotly_dark", height=300,
                            xaxis_title="日期", yaxis_title="IC",
                            showlegend=False
                        )
                        st.plotly_chart(fig_ic, use_container_width=True)
