import json, sys
sys.path.insert(0, r"d:\claude\yinziwajue")
sys.stdout.reconfigure(encoding='utf-8')

cache_file = r"d:\claude\yinziwajue\data\cache\stock_names.json"
with open(cache_file, "r", encoding="utf-8") as f:
    cache = json.load(f)

# Top30 codes that need names
codes = ['605358','300907','000725','600516','603065','603311','688045','603888','301072','003036','603070','688179','002645','301528','600714','002421','601137','300469','002254','688519','300903','300136','300029','000056']
missing = [c for c in codes if c not in cache or cache[c] == c or not cache[c]]
print(f"Missing names: {len(missing)}")

try:
    import akshare as ak
    for code in missing:
        try:
            df = ak.stock_individual_info_em(symbol=code)
            if df is not None and len(df) > 0:
                name = str(df.iloc[0, 1]) if len(df.columns) > 1 else ""
                if name and name != "nan":
                    cache[code] = name
                    print(f"  {code} -> {name}")
        except Exception as e:
            print(f"  {code} -> ERROR: {e}")

    with open(cache_file, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)
    print(f"\nCache updated: {len(cache)} entries")
except Exception as e:
    print(f"akshare not available: {e}")
