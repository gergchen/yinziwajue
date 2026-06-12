import sys, json
sys.path.insert(0, r"d:\claude\yinziwajue")
sys.stdout.reconfigure(encoding='utf-8')

from auto_ths_trade import load_and_compute, score_and_rank

df, latest, regime, rule, last_date = load_and_compute()
ranked, factors, _ = score_and_rank(latest, regime, rule)

# Build signal in the same format as generate_signal.py
signal = {
    "date": str(last_date.date()),
    "generated_at": __import__('datetime').datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    "regime": regime,
    "regime_cn": rule["cn"],
    "position_ratio": rule["position"],
    "action": rule["action"],
    "top_stocks": [],
    "short_stocks": [],
    "cash_position": 1.0 - rule["position"],
}

import json as _json
nc = _json.load(open(r"d:\claude\yinziwajue\data\cache\stock_names.json", "r", encoding="utf-8"))

for i, (_, row) in enumerate(ranked.head(30).iterrows()):
    code = str(row["ts_code"]).split(".")[0]
    name = nc.get(code, code)
    signal["top_stocks"].append({
        "ts_code": str(row["ts_code"]),
        "code": code,
        "name": name,
        "close": round(float(row.get("close", 0)), 2),
        "score": round(float(row["composite_score"]), 4),
        "rank": i + 1,
    })

# Save
out = r"d:\claude\yinziwajue\reports\latest_signal.json"
with open(out, "w", encoding="utf-8") as f:
    _json.dump(signal, f, ensure_ascii=False, indent=2)

print(f"Signal saved: {out}")
print(f"Date: {signal['date']} | Regime: {signal['regime_cn']} | Position: {signal['position_ratio']:.0%}")
print(f"Top 5:")
for s in signal["top_stocks"][:5]:
    print(f"  {s['rank']}. {s['code']} {s['name']} {s['close']}元 score={s['score']}")
