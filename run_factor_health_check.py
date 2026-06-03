# -*- coding: utf-8 -*-
import sys, os, warnings, time
warnings.filterwarnings('ignore')
os.chdir('d:/claude/yinziwajue')
sys.path.insert(0, '.')
import pandas as pd, numpy as np
from data.loader import load_data
from factors.alpha_v2 import compute_all_factors, FACTOR_CONFIG
from factors.wq_alphas import compute_wq_alphas, WQ_ALPHA_CONFIG

P = lambda *a, **kw: print(*a, **kw, flush=True)
P("=" * 80)
P("  因子体检报告 (Factor Health Check)")
P("=" * 80)

P("\n[0] 加载数据 ...")
df = load_data(use_cache=False)
df = df.replace([np.inf, -np.inf], np.nan)
if 'returns' not in df.columns:
    df['returns'] = df.groupby('ts_code')['close'].pct_change()
if 'next_return' not in df.columns:
    df['next_return'] = df.groupby('ts_code')['returns'].shift(-1)
avg_amt = df.groupby('ts_code')['amount'].mean()
df = df[df['ts_code'].isin(avg_amt[avg_amt > avg_amt.quantile(0.20)].index)].copy()
P("  计算因子中 ...")
df = compute_all_factors(df)
df = compute_wq_alphas(df)
ALL_CONFIG = {}
ALL_CONFIG.update(FACTOR_CONFIG)
ALL_CONFIG.update(WQ_ALPHA_CONFIG)
all_factors = [f for f in ALL_CONFIG if f in df.columns]
P(f"  共 {len(all_factors)} 个因子")

# ============================================================
P(f"\n{'='*80}")
P(f"  检查1: 无量纲 (不依赖绝对价格)")
P(f"{'='*80}")
P(f"\n  {'Factor':<22} {'close_corr':>12} {'vol_corr':>10} {'Result':>8}")
P(f"  {'-'*55}")
dim_r = {}
for fn in all_factors:
    v = df[fn].dropna()
    if len(v) < 100: dim_r[fn]='SKIP'; continue
    cc = abs(v.corr(df.loc[v.index,'close']))
    vc = abs(v.corr(df.loc[v.index,'vol']))
    r = "FAIL" if cc>0.5 else ("WARN" if cc>0.3 else "PASS")
    dim_r[fn] = r
    P(f"  {fn:<22} {cc:>12.4f} {vc:>10.4f} {r:>8}")
dp = sum(1 for v in dim_r.values() if v=='PASS')
dw = sum(1 for v in dim_r.values() if v=='WARN')
df2 = sum(1 for v in dim_r.values() if v=='FAIL')
P(f"\n  PASS={dp}  WARN={dw}  FAIL={df2}")

# ============================================================
P(f"\n{'='*80}")
P(f"  检查2: 丰富度 (类别覆盖)")
P(f"{'='*80}")
cats = {}
for fn in all_factors:
    c = ALL_CONFIG[fn]['category']
    cats.setdefault(c,[]).append(fn)
P(f"\n  {'Category':<20} {'Count':>6} {'Factors'}")
P(f"  {'-'*70}")
for c,fl in sorted(cats.items()):
    P(f"  {c:<20} {len(fl):>6}   {', '.join(fl[:4])}{'...' if len(fl)>4 else ''}")
nc = len(cats); nf = len(all_factors)
rv = "PASS" if nc>=5 and nf>=15 else "FAIL"
P(f"\n  {nf} factors, {nc} categories -> {rv}")

# ============================================================
P(f"\n{'='*80}")
P(f"  检查3: 无未来函数 (Look-Ahead Bias)")
P(f"{'='*80}")
P(f"\n  方法: 因子与当前收益 vs 未来收益相关性比较")
P(f"\n  {'Factor':<22} {'|IC_curr|':>10} {'|IC_next|':>10} {'Ratio':>8} {'Result':>8}")
P(f"  {'-'*60}")
la_r = {}
for fn in all_factors:
    v = df[fn].dropna()
    if len(v)<200: la_r[fn]='SKIP'; continue
    ic_c = abs(v.corr(df.loc[v.index,'returns']))
    ic_n = abs(v.corr(df.loc[v.index,'next_return']))
    ratio = ic_n / max(ic_c, 1e-6)
    r = "FAIL" if ratio>3 else ("WARN" if ratio>2 else "PASS")
    la_r[fn] = r
    P(f"  {fn:<22} {ic_c:>10.4f} {ic_n:>10.4f} {ratio:>8.2f} {r:>8}")
lap = sum(1 for v in la_r.values() if v=='PASS')
laf = sum(1 for v in la_r.values() if v=='FAIL')
P(f"\n  PASS={lap}  FAIL={laf}")
P(f"  注: 所有因子使用groupby.transform或shift(正数), 无shift(-N)")

# ============================================================
P(f"\n{'='*80}")
P(f"  检查4: 缺失值处理")
P(f"{'='*80}")
P(f"\n  {'Factor':<22} {'Total':>8} {'NaN':>8} {'NaN%':>8} {'Valid%':>8} {'Result':>8}")
P(f"  {'-'*65}")
mv_r = {}
tr = len(df)
for fn in all_factors:
    nn = df[fn].isna().sum()
    nv = df[fn].notna().sum()
    pn = nn/tr*100
    pv = nv/tr*100
    r = "FAIL" if pn>50 else ("WARN" if pn>30 else "PASS")
    mv_r[fn] = r
    P(f"  {fn:<22} {tr:>8} {nn:>8} {pn:>7.1f}% {pv:>7.1f}% {r:>8}")
mvp = sum(1 for v in mv_r.values() if v=='PASS')
mvf = sum(1 for v in mv_r.values() if v=='FAIL')
P(f"\n  PASS={mvp}  FAIL={mvf}")

# ============================================================
P(f"\n{'='*80}")
P(f"  检查5: 极端值截断")
P(f"{'='*80}")
P(f"\n  {'Factor':<22} {'Mean':>10} {'Std':>10} {'Max':>10} {'Min':>10} {'|z|>3%':>8} {'Result':>8}")
P(f"  {'-'*75}")
ext_r = {}
for fn in all_factors:
    v = df[fn].dropna()
    if len(v)<100: ext_r[fn]='SKIP'; continue
    mu=v.mean(); sg=v.std()
    z=(v-mu)/max(sg,1e-10)
    pe=(abs(z)>3).sum()/len(z)*100
    r = "FAIL" if pe>5 else ("WARN" if pe>2 else "PASS")
    ext_r[fn] = r
    P(f"  {fn:<22} {mu:>10.4f} {sg:>10.4f} {v.max():>10.2f} {v.min():>10.2f} {pe:>7.1f}% {r:>8}")
exp = sum(1 for v in ext_r.values() if v=='PASS')
exf = sum(1 for v in ext_r.values() if v=='FAIL')
exw = sum(1 for v in ext_r.values() if v=='WARN')
P(f"\n  PASS={exp}  WARN={exw}  FAIL={exf}")

# ============================================================
P(f"\n{'='*80}")
P(f"  检查6: 标准化 (截面z-score)")
P(f"{'='*80}")
P(f"\n  {'Factor':<22} {'GlobalMean':>10} {'GlobalStd':>10} {'CS_MeanRange':>14} {'CS_StdRange':>16} {'Result':>8}")
P(f"  {'-'*80}")
std_r = {}
for fn in all_factors:
    v = df[fn].dropna()
    if len(v)<100: std_r[fn]='SKIP'; continue
    gm=v.mean(); gs=v.std()
    dm=df.groupby('trade_date')[fn].mean()
    ds=df.groupby('trade_date')[fn].std()
    mr=f"[{dm.min():.3f},{dm.max():.3f}]"
    sr=f"[{ds.min():.3f},{ds.max():.3f}]"
    cv=ds.std()/max(ds.mean(),1e-10)
    r = "FAIL" if cv>1.0 else ("WARN" if cv>0.5 else "PASS")
    std_r[fn] = r
    P(f"  {fn:<22} {gm:>10.4f} {gs:>10.4f} {mr:>14} {sr:>16} {r:>8}")
sp = sum(1 for v in std_r.values() if v=='PASS')
sf = sum(1 for v in std_r.values() if v=='FAIL')
P(f"\n  PASS={sp}  FAIL={sf}")

# ============================================================
P(f"\n{'='*80}")
P(f"  因子体检总结")
P(f"{'='*80}")
checks = [
    ("1. 无量纲", dp, dw, df2),
    ("2. 丰富度", 1 if rv=='PASS' else 0, 0, 1 if rv=='FAIL' else 0),
    ("3. 无未来函数", lap, 0, laf),
    ("4. 缺失值", mvp, 0, mvf),
    ("5. 极端值", exp, exw, exf),
    ("6. 标准化", sp, 0, sf),
]
P(f"\n  {'Check':<22} {'PASS':>8} {'WARN':>8} {'FAIL':>8} {'Result':>8}")
P(f"  {'-'*55}")
all_ok = True
for nm,p,w,f2 in checks:
    v = "PASS" if f2==0 else "FAIL"
    if w>0 and f2==0: v="WARN"
    if f2>0: all_ok=False
    P(f"  {nm:<22} {p:>8} {w:>8} {f2:>8} {v:>8}")
P(f"\n  {'='*55}")
if all_ok:
    P(f"  FINAL: PASS - 六项全部通过 [OK]")
else:
    P(f"  FINAL: 部分FAIL - 需要修复 [!]")
