"""pages/factors.py — Factor Research page (v2 Editorial + Analysis Tools)."""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import subprocess
import re
import numpy as np
from datetime import datetime
from pathlib import Path
from dashboard.components.kpi import render_metric_row, render_card, render_footer
from dashboard.data.loader import (
    load_factor_scan, cn_factor, load_factor_attribution,
    get_latest_attribution_date,
)
from dashboard.theme import COLORS, get_plotly_layout


def load_correlation_data():
    """Load cached correlation matrix."""
    corr_file = Path("reports/factor_correlation.csv")
    if corr_file.exists():
        return pd.read_csv(corr_file, index_col=0)
    return None


def _parse_scan_output(stdout: str) -> dict:
    """Parse factor_scanner.py stdout into structured metrics."""
    info = {
        "data_rows": "", "date_range": "", "total_factors": "",
        "strong": 0, "weak": 0, "negative": 0,
        "strong_details": [], "negative_details": [],
    }
    # Data info
    m = re.search(r"数据量:\s*([\d,]+)\s*行", stdout)
    if m:
        info["data_rows"] = m.group(1)
    m = re.search(r"日期范围:\s*(.+?)$", stdout, re.M)
    if m:
        info["date_range"] = m.group(1).strip()
    m = re.search(r"因子总数:\s*(\d+)", stdout)
    if m:
        info["total_factors"] = m.group(1)

    # Category counts
    m = re.search(r"强因子.*?:\s*(\d+)", stdout)
    if m:
        info["strong"] = int(m.group(1))
    m = re.search(r"弱因子.*?:\s*(\d+)", stdout)
    if m:
        info["weak"] = int(m.group(1))
    m = re.search(r"负因子.*?:\s*(\d+)", stdout)
    if m:
        info["negative"] = int(m.group(1))

    # Strong factor details
    for m in re.finditer(
        r"(\w+)\s+IC=([+\-][\d.]+)\s+权重=([\d.]+)\s+趋势=(\w+)", stdout
    ):
        info["strong_details"].append({
            "name": m.group(1), "ic": float(m.group(2)),
            "weight": float(m.group(3)), "trend": m.group(4),
        })

    # Negative factor details
    for m in re.finditer(
        r"(\w+)\s+IC=([+\-][\d.]+)\s+建议=(\S+)", stdout
    ):
        info["negative_details"].append({
            "name": m.group(1), "ic": float(m.group(2)),
            "action": m.group(3),
        })
    return info


def _run_factor_scan(C):
    """Run factor scanner with progress indicators and structured results."""
    progress = st.progress(0, text="正在初始化因子扫描...")
    try:
        progress.progress(10, text="正在加载因子数据...")
        result = subprocess.run(
            ["python", "factor_scanner.py"],
            capture_output=True, text=True,
            cwd=r"D:\claude\yinziwajue",
            timeout=180, encoding="utf-8", errors="replace",
        )
        progress.progress(80, text="正在解析结果...")
        if result.returncode != 0:
            progress.empty()
            st.error(f"扫描失败: {result.stderr[:500]}")
            return

        info = _parse_scan_output(result.stdout)
        progress.progress(100, text="扫描完成！")
        progress.empty()

        st.markdown(f"""
<div style="background:{C['layer_1']};border-radius:8px;padding:14px 16px;margin-bottom:12px;border-left:3px solid {C['accent_up']}">
    <div style="font-weight:600;color:{C['text_primary']};margin-bottom:10px">✅ 因子扫描完成</div>
    <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-bottom:10px">
        <div style="text-align:center;padding:8px;background:{C['layer_2']};border-radius:6px">
            <div style="font-size:0.72em;color:{C['text_muted']}">扫描因子</div>
            <div style="font-family:JetBrains Mono,monospace;font-size:1.2em;font-weight:700;color:{C['text_primary']}">{info['strong'] + info['weak'] + info['negative']}</div>
        </div>
        <div style="text-align:center;padding:8px;background:{C['layer_2']};border-radius:6px">
            <div style="font-size:0.72em;color:{C['text_muted']}">强因子</div>
            <div style="font-family:JetBrains Mono,monospace;font-size:1.2em;font-weight:700;color:{C['accent_up']}">{info['strong']}</div>
        </div>
        <div style="text-align:center;padding:8px;background:{C['layer_2']};border-radius:6px">
            <div style="font-size:0.72em;color:{C['text_muted']}">数据量</div>
            <div style="font-family:JetBrains Mono,monospace;font-size:1.2em;font-weight:700;color:{C['text_primary']}">{info['data_rows']}</div>
        </div>
    </div>
""", unsafe_allow_html=True)

        if info["strong_details"]:
            body = ""
            for item in info["strong_details"]:
                trend_icon = "▲" if item["trend"] == "up" else "▼"
                trend_color = C["accent_up"] if item["trend"] == "up" else C["accent_dn"]
                body += (
                    f'<div style="display:flex;align-items:center;gap:8px;padding:4px 0;'
                    f'border-bottom:1px solid {C["border_light"]}">'
                    f'<span style="flex:1;font-weight:500;color:{C["text_primary"]}">{cn_factor(item["name"])}</span>'
                    f'<span style="font-family:JetBrains Mono,monospace;color:{C["accent_up"]};font-weight:600">'
                    f'IC={item["ic"]:+.4f}</span>'
                    f'<span style="font-family:JetBrains Mono,monospace;color:{C["text_body"]};width:55px;text-align:right">'
                    f'{item["weight"]:.2%}</span>'
                    f'<span style="color:{trend_color};width:16px;text-align:center">{trend_icon}</span>'
                    f'</div>'
                )
            st.markdown(f"""
<div style="margin-bottom:8px">
    <div style="font-size:0.82em;font-weight:600;color:{C['text_primary']};margin-bottom:6px">  强因子一览</div>
    {body}
</div></div>
""", unsafe_allow_html=True)
        else:
            st.markdown("</div>", unsafe_allow_html=True)

        st.rerun()

    except subprocess.TimeoutExpired:
        progress.empty()
        st.error("扫描超时（180秒），请稍后重试")
    except Exception as e:
        progress.empty()
        st.error(f"扫描失败: {str(e)}")


def _show_attribution(C):
    """Show factor attribution with fallback and run button."""
    attr = load_factor_attribution()
    if attr:
        attr_date = attr.get("date", attr.get("generated_at", "未知"))
        factor_ics = attr.get("factor_ics", {})
        top_factors = attr.get("top_factors", [])

        st.markdown(f"""
<div style="background:{C['layer_1']};border-radius:8px;padding:14px 16px;border-left:3px solid {C['accent_gold']}">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
        <span style="font-weight:600;color:{C['text_primary']}">  因子归因分析</span>
        <span style="font-size:0.72em;color:{C['text_muted']}">数据日期: {attr_date}</span>
    </div>
""", unsafe_allow_html=True)

        if factor_ics:
            sorted_factors = sorted(
                factor_ics.items(), key=lambda x: abs(x[1].get("ic_mean", 0)),
                reverse=True,
            )
            body = ""
            for name, data in sorted_factors[:8]:
                ic_val = data.get("ic_mean", 0)
                ic_color = C["accent_up"] if ic_val > 0 else C["accent_dn"]
                body += (
                    f'<div style="display:flex;align-items:center;gap:8px;padding:4px 0;'
                    f'border-bottom:1px solid {C["border_light"]}">'
                    f'<span style="flex:1;font-weight:500;color:{C["text_primary"]}">{cn_factor(name)}</span>'
                    f'<span style="font-family:JetBrains Mono,monospace;color:{ic_color};font-weight:600">'
                    f'IC={ic_val:+.4f}</span>'
                    f'<span style="font-family:JetBrains Mono,monospace;color:{C["text_body"]};width:45px;text-align:right">'
                    f'{data.get("ic_positive_rate", 0):.1f}%</span>'
                    f'</div>'
                )
            st.markdown(body, unsafe_allow_html=True)

        st.markdown("</div>", unsafe_allow_html=True)
    else:
        latest_date = get_latest_attribution_date()
        if latest_date:
            date_display = f"{latest_date[:4]}-{latest_date[4:6]}-{latest_date[6:]}"
            st.warning(
                f"今日归因数据尚未生成（最新数据: {date_display}）。"
                f"请等待每日计划任务执行，或手动运行。"
            )
        else:
            st.warning("归因数据未生成，请先运行因子归因分析")

        if st.button("▶ 运行因子归因", key="run_attr_script"):
            with st.spinner("正在运行因子归因分析..."):
                try:
                    result = subprocess.run(
                        ["python", "factor_attribution.py"],
                        capture_output=True, text=True,
                        cwd=r"D:\claude\yinziwajue",
                        timeout=120, encoding="utf-8", errors="replace",
                    )
                    if result.returncode == 0:
                        st.success("归因分析完成！")
                        load_factor_attribution.clear()
                        st.rerun()
                    else:
                        st.error(f"归因失败: {result.stderr[:500]}")
                except subprocess.TimeoutExpired:
                    st.error("归因超时（120秒），请稍后重试")
                except Exception as e:
                    st.error(f"运行失败: {str(e)}")


def render():
    scan = load_factor_scan()
    C = COLORS
    
    # ── Metrics ───────────────────────────────────────────────
    strong = scan.get("strong_factors", 0) if scan else 0
    total = scan.get("scanned_factors", 0) if scan else 0
    factor_ics = scan.get("factor_ics", {}) if scan else {}
    scan_date = scan.get("scan_date", "") if scan else ""
    
    if factor_ics:
        ic_values = [v.get("ic_mean", 0) for v in factor_ics.values()]
        avg_ic = sum(ic_values) / len(ic_values) if ic_values else 0
        best_ic = max(ic_values) if ic_values else 0
    else:
        avg_ic = best_ic = 0
    
    render_metric_row([
        {"label": "有效因子", "value": f"{strong}/{total}", "delta": "IC > 0.02"},
        {"label": "平均IC", "value": f"{avg_ic:.4f}"},
        {"label": "最佳IC", "value": f"{best_ic:.4f}", "color_key": "accent_up"},
        {"label": "覆盖率", "value": f"{(strong/total*100) if total > 0 else 0:.1f}%"},
    ])
    
    # Scan timestamp
    if scan_date:
        st.markdown(
            f'<div style="text-align:right;font-size:0.7em;color:{C["text_muted"]};margin:-4px 0 8px">'
            f'扫描时间: {scan_date}</div>',
            unsafe_allow_html=True,
        )
    
    st.markdown("")
    
    # ── Analysis Tools ────────────────────────────────────────
    st.markdown(f"""
<div class="card-l2" style="margin-bottom:16px">
    <div style="margin-bottom:14px">
        <span style="font-size:0.95em;font-weight:600;color:{C["text_primary"]}">  分析工具</span>
    </div>
""", unsafe_allow_html=True)
    
    col1, col2, col3 = st.columns(3)
    with col1:
        if st.button("  运行因子扫描", key="run_factor_scan"):
            _run_factor_scan(C)
    
    with col2:
        if st.button("  因子相关性", key="run_correlation"):
            with st.spinner("正在计算相关性..."):
                try:
                    result = subprocess.run(
                        ["python", "factor_correlation_fast.py"],
                        capture_output=True, text=True,
                        cwd=r"D:\claude\yinziwajue",
                        timeout=30, encoding="utf-8", errors="replace"
                    )
                    if result.returncode == 0:
                        st.success("计算完成！")
                        st.rerun()
                    else:
                        st.error(result.stderr[:500])
                except Exception as e:
                    st.error(f"分析失败: {str(e)}")
    
    with col3:
        if st.button("  因子归因", key="run_attribution"):
            _show_attribution(C)
    
    st.markdown("</div>", unsafe_allow_html=True)
    
    # ── Correlation Heatmap ───────────────────────────────────
    corr_df = load_correlation_data()
    if corr_df is not None:
        corr_mtime = datetime.fromtimestamp(
            Path("reports/factor_correlation.csv").stat().st_mtime
        ).strftime("%Y-%m-%d %H:%M")
        st.markdown(f"""
<div class="card-l2" style="margin-bottom:16px">
    <div style="margin-bottom:14px">
        <span style="font-size:0.95em;font-weight:600;color:{C["text_primary"]}">  因子相关性热力图</span>
        <span style="font-size:0.72em;color:{C["text_muted"]};margin-left:8px">Spearman相关系数</span>
        <span style="font-size:0.7em;color:{C["text_muted"]};float:right">更新: {corr_mtime}</span>
    </div>
""", unsafe_allow_html=True)
        
        top_n = min(20, len(corr_df))
        # Use factors with highest average absolute correlation
        avg_abs_corr = corr_df.abs().mean().sort_values(ascending=False)
        top_cols = avg_abs_corr.head(top_n).index.tolist()
        corr_subset = corr_df.loc[top_cols, top_cols]
        
        # Chinese labels
        labels = [cn_factor(c) for c in top_cols]
        
        fig = px.imshow(
            corr_subset.values,
            x=labels, y=labels,
            color_continuous_scale="RdBu_r",
            zmin=-1, zmax=1,
            aspect="auto",
        )
        fig.update_layout(**get_plotly_layout(height=420, margin=dict(l=10, r=10, t=10, b=10)))
        st.plotly_chart(fig, use_container_width=True)
        st.markdown("</div>", unsafe_allow_html=True)
    
    # ── Factor Table ──────────────────────────────────────────
    st.markdown("")
    
    if factor_ics:
        rows = []
        for name, data in factor_ics.items():
            rows.append({
                "factor": cn_factor(name),
                "factor_id": name,
                "IC": data.get("ic_mean", 0),
                "ic_ir": data.get("ic_ir", 0),
                "ic_positive_rate": data.get("ic_positive_rate", 0),
                "trend": data.get("trend", ""),
                "abs_ic": abs(data.get("ic_mean", 0)),
            })
        df = pd.DataFrame(rows).sort_values("abs_ic", ascending=False)
        
        st.markdown(f"""
<div class="card-l2" style="margin-bottom:16px">
    <div style="margin-bottom:14px">
        <span style="font-size:0.95em;font-weight:600;color:{C["text_primary"]}">  因子IC明细</span>
        <span style="font-size:0.72em;color:{C["text_muted"]};margin-left:8px">按|IC|降序排列</span>
        <span style="font-size:0.7em;color:{C['text_muted']};float:right">更新: {scan_date}</span>
    </div>
""", unsafe_allow_html=True)
        
        show_count = st.slider("显示因子数", 5, min(50, len(df)), 15, key="factor_count")
        
        st.markdown(f"""
<div style="display:grid;grid-template-columns:2fr 1fr 1fr 1fr 1fr;gap:8px;padding:8px 0;border-bottom:2px solid {C["border_strong"]};margin-bottom:8px">
    <span style="font-size:0.72em;font-weight:600;color:{C["text_muted"]}">因子</span>
    <span style="font-size:0.72em;font-weight:600;color:{C["text_muted"]};text-align:right">IC均值</span>
    <span style="font-size:0.72em;font-weight:600;color:{C["text_muted"]};text-align:right">IC IR</span>
    <span style="font-size:0.72em;font-weight:600;color:{C["text_muted"]};text-align:right">正IC率</span>
    <span style="font-size:0.72em;font-weight:600;color:{C["text_muted"]};text-align:center">趋势</span>
</div>
""", unsafe_allow_html=True)
        
        for _, row in df.head(show_count).iterrows():
            ic_val = row["IC"]
            ic_ir = row["ic_ir"]
            pos_rate = row["ic_positive_rate"]
            trend = row["trend"]
            
            trend_icon = "▲" if trend == "up" else "▼" if trend == "down" else "─"
            trend_color = C["accent_up"] if trend == "up" else C["accent_dn"] if trend == "down" else C["text_muted"]
            
            st.markdown(f"""
<div style="display:grid;grid-template-columns:2fr 1fr 1fr 1fr 1fr;gap:8px;padding:6px 0;border-bottom:1px solid {C["border_light"]}">
    <span style="font-weight:500;color:{C["text_primary"]}">{row["factor"]}</span>
    <span style="font-family:JetBrains Mono,monospace;font-weight:600;color:{C["accent_up"] if ic_val > 0 else C["accent_dn"]};text-align:right">{ic_val:.4f}</span>
    <span style="font-family:JetBrains Mono,monospace;color:{C["text_body"]};text-align:right">{ic_ir:.3f}</span>
    <span style="font-family:JetBrains Mono,monospace;color:{C["text_body"]};text-align:right">{pos_rate:.1f}%</span>
    <span style="color:{trend_color};text-align:center">{trend_icon}</span>
</div>
""", unsafe_allow_html=True)
        
        st.markdown("</div>", unsafe_allow_html=True)
    else:
        st.info("暂无因子数据，请运行因子扫描")
    
    # ── Top 5 Factors ─────────────────────────────────────────
    st.markdown("")
    
    top5 = scan.get("top5_factors", []) if scan else []
    if top5:
        top_body = ""
        for i, (name, data) in enumerate(top5):
            ic_val = data.get("ic_mean", 0)
            trend = data.get("trend", "")
            trend_icon = "▲" if trend == "up" else "▼" if trend == "down" else "─"
            trend_color = C["accent_up"] if trend == "up" else C["accent_dn"] if trend == "down" else C["text_muted"]
            top_body += f'<div class="card-l3" style="display:flex;align-items:center;gap:10px;margin-bottom:6px">'
            top_body += f'<span style="font-size:0.72em;font-weight:700;color:{C["accent_gold"]};width:24px">#{i+1}</span>'
            top_body += f'<span style="flex:1;font-weight:600;color:{C["text_primary"]}">{cn_factor(name)}</span>'
            top_body += f'<span style="font-size:0.78em;color:{trend_color}">{trend_icon}</span>'
            top_body += f'<span style="font-family:JetBrains Mono,monospace;font-weight:600;color:{C["accent_up"]}">{ic_val:.4f}</span></div>'
        
        render_card("  TOP 5 因子", top_body)
    
    # ── Dynamic Weights ───────────────────────────────────────
    st.markdown("")
    
    weights = scan.get("dynamic_weights", {}) if scan else {}
    if weights:
        weight_list = []
        for name, data in weights.items():
            if isinstance(data, dict):
                weight_list.append((name, data.get("weight", 0)))
            else:
                weight_list.append((name, data))
        
        weight_list.sort(key=lambda x: x[1], reverse=True)
        
        weight_body = ""
        max_weight = max(w for _, w in weight_list) if weight_list else 1
        
        for name, weight in weight_list[:10]:
            bar_width = weight / max_weight * 100 if max_weight > 0 else 0
            weight_body += f'<div style="display:flex;align-items:center;gap:10px;margin-bottom:6px">'
            weight_body += f'<span style="flex:1;font-size:0.85em;color:{C["text_body"]}">{cn_factor(name)}</span>'
            weight_body += f'<span style="font-family:JetBrains Mono,monospace;font-weight:600;color:{C["text_primary"]};width:60px;text-align:right">{weight:.2%}</span>'
            weight_body += f'<div style="flex:2;height:6px;background:{C["layer_2"]};border-radius:3px;overflow:hidden">'
            weight_body += f'<div style="width:{bar_width}%;height:100%;background:{C["accent_up"]};border-radius:3px"></div></div></div>'
        
        render_card("  动态权重", weight_body)
    
    footer_ts = scan_date if scan_date else datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    render_footer(f'更新: {footer_ts} | 因子研究')

