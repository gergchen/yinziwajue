import json, sys, signal, time
sys.path.insert(0, r"d:\claude\yinziwajue")
sys.stdout.reconfigure(encoding='utf-8')

cache_file = r"d:\claude\yinziwajue\data\cache\stock_names.json"
with open(cache_file, "r", encoding="utf-8") as f:
    cache = json.load(f)

missing = ['605358','300907','000725','600516','603065','603311','688045','603888','301072','003036','603070','688179','002645','301528','600714','002421','601137','300469','002254','688519','300903','300136','300029','000056']

from utils.name_resolver import get_stock_name
updated = 0
for code in missing:
    try:
        name = get_stock_name(code)
        if name and name != code:
            cache[code] = name
            print(f"  {code} -> {name}")
            updated += 1
        else:
            print(f"  {code} -> (unresolved)")
    except Exception as e:
        print(f"  {code} -> ERROR: {e}")

with open(cache_file, "w", encoding="utf-8") as f:
    json.dump(cache, f, ensure_ascii=False, indent=2)
print(f"\nUpdated: {updated}/{len(missing)}, Cache: {len(cache)} entries")
