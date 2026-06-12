import json, sys
sys.path.insert(0, r"d:\claude\yinziwajue")
sys.stdout.reconfigure(encoding='utf-8')

import tdxrs

cache_file = r"d:\claude\yinziwajue\data\cache\stock_names.json"
with open(cache_file, "r", encoding="utf-8") as f:
    cache = json.load(f)

missing = ['605358','300907','000725','600516','603065','603311','688045','603888','301072','003036','603070','688179','002645','301528','600714','002421','601137','300469','002254','688519','300903','300136','300029','000056']

try:
    client = tdxrs.TdxHqClient()
    for code in missing:
        market = 1 if code.startswith('6') else 0
        try:
            info = client.get_security_quotes([(market, code)])
            if info and len(info) > 0:
                name = info[0].get('name', '')
                if name:
                    cache[code] = name
                    print(f"  {code} -> {name}")
        except Exception as e:
            print(f"  {code} -> ERROR: {e}")

    with open(cache_file, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)
    print(f"\nCache: {len(cache)} entries")
except Exception as e:
    print(f"TDX error: {e}")
