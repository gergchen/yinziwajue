"""pages/system.py — System Operations page (v3 Detail)."""

import streamlit as st
from datetime import datetime
from dashboard.components.kpi import render_card, render_footer
from dashboard.data.loader import load_task_status, load_data_freshness, cn_task
from dashboard.theme import COLORS
import subprocess


def render():
    C = COLORS

    st.markdown(f"""
<style>
    .sys-table {{ width:100%; border-collapse:collapse; font-size:0.82em; }}
    .sys-table th {{ text-align:left; padding:6px 8px; font-size:0.72em; font-weight:600;
        color:{C["text_muted"]}; text-transform:uppercase; letter-spacing:0.04em;
        border-bottom:1px solid {C["border_light"]}; }}
    .sys-table td {{ padding:5px 8px; border-bottom:1px solid {C["border_light"]}; color:{C["text_body"]}; }}
    .sys-table tr:last-child td {{ border-bottom:none; }}
    .sys-table .mono {{ font-family:"JetBrains Mono",monospace; font-weight:500; }}
</style>
""", unsafe_allow_html=True)

    # DEBUG: Show raw task data
    import json as _dbg_json
    _dbg_data = load_task_status()
    _dbg_tasks = _dbg_data.get("tasks", []) if _dbg_data else []
    _dbg_lines = []
    for _t in _dbg_tasks[:3]:
        _dbg_lines.append(f"name={_t.get('name','')} status={_t.get('status','')} status_bytes={_t.get('status','').encode('utf-8').hex()}")
    st.code('\n'.join(_dbg_lines))
        # ── 定时任务 ──────────────────────────────────────────────
    task_data = load_task_status()
    task_body = ""
    if task_data and task_data.get("tasks"):
        task_body = '<table class="sys-table">'
        task_body += '<tr><th>\u4efb\u52a1\u540d\u79f0</th><th>\u4e0a\u6b21\u8fd0\u884c</th><th style="text-align:center">\u72b6\u6001</th></tr>'
        for t in task_data["tasks"]:
            status = t.get("status", "")
            if status == "Ready":
                dot_c, badge_c, text = "up", "up", "\u5c31\u7eea"
            elif status == "Running":
                dot_c, badge_c, text = "gold", "gold", "\u8fd0\u884c\u4e2d"
            elif status == "Error":
                dot_c, badge_c, text = "dn", "dn", "\u9519\u8bef"
            elif status == "Disabled":
                dot_c, badge_c, text = "neutral", "neutral", "\u5df2\u7981\u7528"
            else:
                dot_c, badge_c, text = "neutral", "neutral", status

            raw_name = t.get("name", "")
            display_name = cn_task(raw_name)
            if display_name == raw_name and raw_name.startswith("Stock"):
                display_name = raw_name.replace("Stock", "").replace("_", " ")

            last_run = t.get("last_run", "")
            if "/" in last_run:
                try:
                    parts = last_run.split(" ")
                    date_parts = parts[0].split("/")
                    last_run = f"{date_parts[0]}-{date_parts[1]} {parts[1][:5]}" if len(date_parts) >= 3 and len(parts) >= 2 else last_run
                except Exception:
                    pass
            if "1999" in last_run or last_run == "N/A":
                last_run = "\u4ece\u672a\u8fd0\u884c"

            task_body += f'<tr>'
            task_body += f'<td><span class="status-dot status-dot-{dot_c}" style="margin-right:6px"></span>{display_name}</td>'
            task_body += f'<td class="mono" style="font-size:0.78em;color:{C["text_muted"]}">{last_run}</td>'
            task_body += f'<td style="text-align:center"><span class="badge badge-{badge_c}">{text}</span></td>'
            task_body += f'</tr>'
        task_body += '</table>'
    else:
        task_body = f'<div style="text-align:center;padding:20px;color:{C["text_muted"]}">\u6682\u65e0\u5b9a\u65f6\u4efb\u52a1</div>'

    render_card(f'  \u5b9a\u65f6\u4efb\u52a1 <span style="font-size:0.72em;color:{C["text_muted"]}">{len(task_data.get("tasks",[])) if task_data else 0}\u4e2a</span>', task_body)
    st.markdown("")

    # ── 数据状态 ──────────────────────────────────────────────
    freshness = load_data_freshness()
    data_body = '<table class="sys-table">'
    data_body += f'<tr><th>\u6570\u636e\u96c6</th><th>\u6587\u4ef6\u8def\u5f84</th><th style="text-align:right">\u5927\u5c0f</th><th style="text-align:right">\u6700\u65b0\u6570\u636e</th><th style="text-align:right">\u5e74\u9f84</th><th style="text-align:center">\u72b6\u6001</th></tr>'
    for f in freshness:
        fstatus = f.get("status", "")
        if fstatus == "fresh":
            dot_c, badge_c, text = "up", "up", "\u6b63\u5e38"
        elif fstatus == "stale":
            dot_c, badge_c, text = "gold", "gold", "\u8fc7\u671f"
        elif fstatus == "missing":
            dot_c, badge_c, text = "dn", "dn", "\u7f3a\u5931"
        else:
            dot_c, badge_c, text = "neutral", "neutral", fstatus

        desc = f.get("desc", "")
        file_path = f.get("file", "")
        size_mb = f.get("size_mb", 0)
        latest = f.get("latest", "\u2014")
        age_h = f.get("age_hours")

        if size_mb and size_mb > 0:
            size_str = f"{size_mb/1024:.1f} GB" if size_mb >= 1024 else f"{size_mb:.1f} MB"
        else:
            size_str = "\u2014"

        if age_h is not None:
            if age_h < 1:
                age_str = f"{age_h*60:.0f}\u5206\u949f"
            elif age_h < 24:
                age_str = f"{age_h:.1f}\u5c0f\u65f6"
            else:
                age_str = f"{age_h/24:.1f}\u5929"
        else:
            age_str = "\u2014"

        data_body += f'<tr>'
        data_body += f'<td><span class="status-dot status-dot-{dot_c}" style="margin-right:6px"></span><b>{desc}</b></td>'
        data_body += f'<td class="mono" style="font-size:0.72em;color:{C["text_muted"]}">{file_path}</td>'
        data_body += f'<td class="mono" style="text-align:right">{size_str}</td>'
        data_body += f'<td class="mono" style="text-align:right">{latest}</td>'
        data_body += f'<td class="mono" style="text-align:right">{age_str}</td>'
        data_body += f'<td style="text-align:center"><span class="badge badge-{badge_c}">{text}</span></td>'
        data_body += f'</tr>'
    data_body += '</table>'

    render_card(f'  \u6570\u636e\u72b6\u6001 <span style="font-size:0.72em;color:{C["text_muted"]}">{len(freshness)}\u4e2a\u6570\u636e\u96c6</span>', data_body)
    st.markdown("")

    # ── 系统信息 ──────────────────────────────────────────────
    uptime_str = "\u672a\u77e5"
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_OperatingSystem).LastBootUpTime.ToString('yyyy-MM-dd HH:mm:ss')"],
            capture_output=True, text=True, timeout=10,
            encoding="utf-8", errors="replace",
        )
        boot_str = r.stdout.strip()
        if boot_str:
            boot_time = datetime.strptime(boot_str[:19], "%Y-%m-%d %H:%M:%S")
            delta = datetime.now() - boot_time
            total_seconds = int(delta.total_seconds())
            days = total_seconds // 86400
            hours = (total_seconds % 86400) // 3600
            minutes = (total_seconds % 3600) // 60
            uptime_str = f"{days}d {hours}h {minutes}m" if days > 0 else f"{hours}h {minutes}m"
    except Exception:
        pass

    total_size = sum(f.get("size_mb", 0) for f in freshness if f.get("size_mb"))
    total_size_str = f"{total_size:.0f} MB" if total_size < 1024 else f"{total_size/1024:.1f} GB"
    fresh_count = sum(1 for f in freshness if f.get("status") == "fresh")
    stale_count = sum(1 for f in freshness if f.get("status") == "stale")
    missing_count = sum(1 for f in freshness if f.get("status") == "missing")

    info_body = '<div style="display:grid;grid-template-columns:repeat(2,1fr);gap:12px">'
    info_items = [
        ("\u7cfb\u7edf\u7248\u672c", "v3.0"),
        ("\u8fd0\u884c\u65f6\u95f4", uptime_str),
        ("\u6570\u636e\u603b\u91cf", total_size_str),
        ("\u6570\u636e\u5065\u5eb7", f"{fresh_count}\u6b63\u5e38 / {stale_count}\u8fc7\u671f / {missing_count}\u7f3a\u5931"),
        ("\u6700\u540e\u66f4\u65b0", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    ]
    for label, value in info_items:
        info_body += f'<div style="padding:10px 12px;background:{C["layer_2"]};border-radius:8px">'
        info_body += f'<div style="font-size:0.68em;color:{C["text_muted"]};margin-bottom:4px">{label}</div>'
        info_body += f'<div style="font-family:JetBrains Mono,monospace;font-weight:600;color:{C["text_primary"]};font-size:0.88em">{value}</div></div>'
    info_body += '</div>'
    render_card("  \u7cfb\u7edf\u4fe1\u606f", info_body)

    render_footer(f'\u66f4\u65b0: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")} | \u7cfb\u7edf\u8fd0\u7ef4 v3')


