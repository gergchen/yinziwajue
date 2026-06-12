import sys
sys.stdout.reconfigure(encoding="utf-8")

# 1. 修改 generate_signal.py - 在选股结果输出前加入黑名单过滤
signal_path = r"d:\claude\yinziwajue\tests\gen_signal.py"
with open(signal_path, "r", encoding="utf-8") as f:
    content = f.read()

# Check if blacklist already integrated
if "blacklist" in content.lower() or "AnnouncementFilter" in content:
    print("generate_signal already has blacklist filter")
else:
    # Add blacklist filter before the final signal output
    # Find the point where top_stocks are selected and add filter
    print("Need to add blacklist filter to gen_signal.py")
    # The gen_signal.py is a test script, the real integration is in auto_ths_trade.py
    print("Skipping gen_signal.py (test script)")

# 2. 修改 auto_ths_trade.py
ths_path = r"d:\claude\yinziwajue\auto_ths_trade.py"
with open(ths_path, "r", encoding="utf-8") as f:
    content = f.read()

if "AnnouncementFilter" in content:
    print("auto_ths_trade.py already has blacklist filter")
else:
    # Add import at top
    import_line = "from factors.factory import list_factors, get_factor\n"
    new_import = import_line + "from factors.news_sentiment import AnnouncementFilter\n"
    content = content.replace(import_line, new_import)
    
    # Add blacklist filter after ranking
    # Find the line where ranked is returned
    filter_code = """
    # Blacklist filter (news sentiment)
    try:
        import pandas as _pd
        ann_file = PROJECT_ROOT / "data" / "announcements.parquet"
        if ann_file.exists():
            announcements = _pd.read_parquet(ann_file)
            af = AnnouncementFilter()
            codes_to_check = [str(r["ts_code"]).split(".")[0] for _, r in ranked.head(50).iterrows()]
            safe, blocked = af.filter_stocks(codes_to_check, announcements)
            if blocked:
                print("  Blacklist filter: excluded %d" % len(blocked))
                for code, reason in blocked:
                    print("    - %s: %s" % (code, reason))
                ranked = ranked[~ranked["ts_code"].apply(lambda x: str(x).split(".")[0]).isin([b[0] for b in blocked])]
    except Exception as e:
        print("  Blacklist filter skipped: %s" % e)
"""
    # Insert before the return statement in score_and_rank
    content = content.replace(
        "    return ranked, available, contributions",
        filter_code + "\n    return ranked, available, contributions"
    )
    
    with open(ths_path, "w", encoding="utf-8") as f:
        f.write(content)
    print("auto_ths_trade.py updated with blacklist filter")

# 3. Also add to paper_execute.py for consistency
paper_path = r"d:\claude\yinziwajue\paper_execute.py"
with open(paper_path, "r", encoding="utf-8") as f:
    content = f.read()

if "AnnouncementFilter" in content:
    print("paper_execute.py already has blacklist filter")
else:
    print("paper_execute.py: no direct factor selection, skip")
