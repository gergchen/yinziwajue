import json, sys
sys.path.insert(0, r"d:\claude\yinziwajue")
sys.stdout.reconfigure(encoding='utf-8')

cache_file = r"d:\claude\yinziwajue\data\cache\stock_names.json"
with open(cache_file, "r", encoding="utf-8") as f:
    cache = json.load(f)

missing = ['605358','300907','000725','600516','603065','603311','688045','603888','301072','003036','603070','688179','002645','301528','600714','002421','601137','300469','002254','688519','300903','300136','300029','000056']

from data_pipeline import TdxDataSource
tds = TdxDataSource()
if tds.connect():
    quotes = tds.get_quotes(missing)
    for q in quotes:
        code = q.get('code','')
        name = q.get('name','')
        if name:
            cache[code] = name
            print(f"  {code} -> {name}")
    tds.disconnect()
    with open(cache_file, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)
    print(f"\nCache: {len(cache)} entries")
else:
    print("TDX connect failed")
