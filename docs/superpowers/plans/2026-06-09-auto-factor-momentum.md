# Auto Factor Generation + Momentum Strategy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build automatic factor generation (gplearn) and an independent momentum chasing strategy, unified by a hybrid portfolio allocator.

**Architecture:** Three independent modules. Phase 1 enhances the existing factor system with auto-generated factors. Phase 2 builds a standalone momentum strategy using AkShare data. Phase 3 connects them via a hybrid position allocator that splits capital 80-90% mean reversion / 10-20% momentum.

**Tech Stack:** gplearn, akshare, pandas, numpy, scipy (for Spearman IC)

---

## File Structure

### Phase 1: Auto Factor Generation
| File | Responsibility |
|------|----------------|
| `factors/auto_generator.py` | gplearn SymbolicTransformer + custom IC scorer |
| `factors/auto_factors.py` | Expression string → Factor subclass wrapper |
| `tests/test_auto_generator.py` | Unit tests for generator + wrapper |

### Phase 2: Momentum Strategy
| File | Responsibility |
|------|----------------|
| `momentum/__init__.py` | Module init, exports |
| `momentum/capital_flow.py` | AkShare capital flow data fetch + factor compute |
| `momentum/dragon_tiger.py` | AkShare dragon-tiger list data + factor compute |
| `momentum/sector_rotation.py` | AkShare sector fund flow + rotation scoring |
| `momentum/momentum_scorer.py` | Three-signal weighted scoring (40/35/25) |
| `momentum/risk_control.py` | Stop-loss, take-profit, ST filter, position limits |
| `tests/test_momentum.py` | Unit tests for all momentum modules |

### Phase 3: Hybrid Allocator
| File | Responsibility |
|------|----------------|
| `portfolio/hybrid_allocator.py` | Regime-based capital split + dynamic adjustment |
| `tests/test_hybrid_allocator.py` | Unit tests for allocator |

---

## Phase 1: Auto Factor Generation

### Task 1: Install gplearn + custom function set

**Files:**
- Create: `factors/auto_generator.py`
- Test: `tests/test_auto_generator.py`

- [ ] **Step 1: Install gplearn**

Run: `pip install gplearn`
Expected: Successfully installed

- [ ] **Step 2: Write failing test for custom function set**

```python
# tests/test_auto_generator.py
def test_custom_function_set_has_required_ops():
    from factors.auto_generator import get_function_set
    fs = get_function_set()
    op_names = [f.name for f in fs]
    assert 'add' in op_names
    assert 'sub' in op_names
    assert 'mul' in op_names
    assert 'div' in op_names
    assert 'ts_mean' in op_names
    assert 'ts_std' in op_names
```

- [ ] **Step 3: Run test to verify it fails**

Run: `python -m pytest tests/test_auto_generator.py::test_custom_function_set_has_required_ops -v`
Expected: FAIL (module not found)

- [ ] **Step 4: Implement custom function set**

Create `factors/auto_generator.py` with:
- `get_function_set()` returning gplearn FunctionSet with: add, sub, mul, div, ts_mean(5/10/20), ts_std(5/10/20), ts_delay(1/5/10), ts_delta(5/10), ts_rank(10/20), ts_corr(10/20), ts_max(10), ts_min(10)
- Custom functions implemented as gplearn-compatible wrappers

- [ ] **Step 5: Run test to verify it passes**

Run: `python -m pytest tests/test_auto_generator.py::test_custom_function_set_has_required_ops -v`
Expected: PASS

---

### Task 2: IC Scorer for gplearn

**Files:**
- Modify: `factors/auto_generator.py`
- Test: `tests/test_auto_generator.py`

- [ ] **Step 1: Write failing test for IC scorer**

```python
def test_ic_scorer_returns_float():
    import pandas as pd
    import numpy as np
    from factors.auto_generator import ic_scorer
    np.random.seed(42)
    y = pd.Series(np.random.randn(100))
    y_pred = pd.Series(np.random.randn(100))
    score = ic_scorer(y, y_pred)
    assert isinstance(score, float)
    assert -1 <= score <= 1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_auto_generator.py::test_ic_scorer_returns_float -v`
Expected: FAIL

- [ ] **Step 3: Implement IC scorer**

Add `ic_scorer(y, y_pred)` that computes Spearman rank correlation between factor values and next-period returns.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_auto_generator.py::test_ic_scorer_returns_float -v`
Expected: PASS

---

### Task 3: SymbolicTransformer integration

**Files:**
- Modify: `factors/auto_generator.py`
- Test: `tests/test_auto_generator.py`

- [ ] **Step 1: Write failing test for generator**

```python
def test_generate_factors_returns_expressions():
    import pandas as pd
    import numpy as np
    from factors.auto_generator import generate_factors
    np.random.seed(42)
    n = 200
    df = pd.DataFrame({
        'open': np.random.randn(n) + 10,
        'high': np.random.randn(n) + 11,
        'low': np.random.randn(n) + 9,
        'close': np.random.randn(n) + 10,
        'vol': np.random.randint(1000, 10000, n).astype(float),
        'amount': np.random.randint(100000, 1000000, n).astype(float),
        'returns': np.random.randn(n) * 0.02,
    })
    results = generate_factors(df, n_factors=3, generations=2)
    assert len(results) > 0
    assert 'expression' in results[0]
    assert 'ic' in results[0]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_auto_generator.py::test_generate_factors_returns_expressions -v`
Expected: FAIL

- [ ] **Step 3: Implement generate_factors()**

Add `generate_factors(df, n_factors=10, generations=20)` that:
1. Prepares feature matrix from OHLCV columns
2. Creates target = next-day returns
3. Runs gplearn SymbolicTransformer with custom function set and IC scorer
4. Extracts top N unique expressions
5. Returns list of {expression, ic, depth}

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_auto_generator.py::test_generate_factors_returns_expressions -v`
Expected: PASS

---

### Task 4: Factor wrapper (expression → Factor class)

**Files:**
- Create: `factors/auto_factors.py`
- Modify: `factors/auto_generator.py`
- Test: `tests/test_auto_generator.py`

- [ ] **Step 1: Write failing test for factor wrapper**

```python
def test_wrap_expression_creates_factor():
    from factors.auto_factors import wrap_expression
    expr = "add(X0, X1)"
    factor = wrap_expression("auto_test_1", expr)
    assert factor.name == "auto_test_1"
    assert hasattr(factor, 'compute')
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_auto_generator.py::test_wrap_expression_creates_factor -v`
Expected: FAIL

- [ ] **Step 3: Implement wrap_expression()**

Create `factors/auto_factors.py` with:
- `wrap_expression(name, expr_str)` that creates a dynamic Factor subclass whose `compute()` evaluates the gplearn expression on the dataframe
- Uses gplearn's `export_graphviz` or direct program execution
- Returns a Factor instance registered in the global registry

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_auto_generator.py::test_wrap_expression_creates_factor -v`
Expected: PASS

---

### Task 5: Dedup + ranking + persistence

**Files:**
- Modify: `factors/auto_generator.py`
- Modify: `factors/auto_factors.py`
- Test: `tests/test_auto_generator.py`

- [ ] **Step 1: Write failing test for dedup**

```python
def test_dedup_removes_correlated_factors():
    import pandas as pd
    import numpy as np
    from factors.auto_generator import deduplicate_factors
    np.random.seed(42)
    data = np.random.randn(100)
    factors = [
        {'name': 'f1', 'values': pd.Series(data), 'ic': 0.05},
        {'name': 'f2', 'values': pd.Series(data * 1.001), 'ic': 0.04},  # ~correlated
        {'name': 'f3', 'values': pd.Series(np.random.randn(100)), 'ic': 0.06},
    ]
    result = deduplicate_factors(factors, threshold=0.9)
    assert len(result) == 2  # f2 removed
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_auto_generator.py::test_dedup_removes_correlated_factors -v`
Expected: FAIL

- [ ] **Step 3: Implement dedup + save**

Add to `auto_generator.py`:
- `deduplicate_factors(factors, threshold=0.9)` — pairwise correlation check, keep highest IC
- `save_auto_factors(factors, path)` — save to `reports/auto_factor_ranking.json`
- `run_pipeline(df)` — end-to-end: generate → dedup → filter (|IC|>0.03) → wrap → register → save

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_auto_generator.py::test_dedup_removes_correlated_factors -v`
Expected: PASS

---

## Phase 2: Momentum Strategy

### Task 6: Capital flow factor (AkShare)

**Files:**
- Create: `momentum/__init__.py`
- Create: `momentum/capital_flow.py`
- Test: `tests/test_momentum.py`

- [ ] **Step 1: Write failing test for capital flow fetch**

```python
def test_fetch_capital_flow_returns_dataframe():
    from momentum.capital_flow import fetch_capital_flow_rank
    df = fetch_capital_flow_rank()
    assert len(df) > 0
    assert '代码' in df.columns or 'code' in df.columns
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_momentum.py::test_fetch_capital_flow_returns_dataframe -v`
Expected: FAIL

- [ ] **Step 3: Implement capital_flow.py**

- `fetch_capital_flow_rank()` — calls `ak.stock_individual_fund_flow_rank()`, returns cleaned DataFrame
- `fetch_capital_flow_detail(code)` — calls `ak.stock_individual_fund_flow(symbol=code)`, returns daily flow
- `compute_capital_score(code)` — 0-100 score based on: consecutive net inflow days, amount rank, main force ratio

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_momentum.py::test_fetch_capital_flow_returns_dataframe -v`
Expected: PASS (requires network)

---

### Task 7: Dragon-tiger factor (AkShare)

**Files:**
- Create: `momentum/dragon_tiger.py`
- Test: `tests/test_momentum.py`

- [ ] **Step 1: Write failing test**

```python
def test_fetch_dragon_tiger_returns_dataframe():
    from momentum.dragon_tiger import fetch_lhb_detail
    df = fetch_lhb_detail()
    # df may be empty if no LHB today, that's OK
    assert isinstance(df, pd.DataFrame)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_momentum.py::test_fetch_dragon_tiger_returns_dataframe -v`
Expected: FAIL

- [ ] **Step 3: Implement dragon_tiger.py**

- `fetch_lhb_detail(date=None)` — calls `ak.stock_lhb_detail_em()`, returns DataFrame
- `fetch_lhb_stats(code)` — calls `ak.stock_lhb_stock_statistic_em()`, returns stats
- `compute_dragon_score(code)` — 0-100 score based on: recent LHB count, net buy amount, institutional participation

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_momentum.py::test_fetch_dragon_tiger_returns_dataframe -v`
Expected: PASS

---

### Task 8: Sector rotation factor (AkShare)

**Files:**
- Create: `momentum/sector_rotation.py`
- Test: `tests/test_momentum.py`

- [ ] **Step 1: Write failing test**

```python
def test_fetch_sector_flow_returns_dataframe():
    from momentum.sector_rotation import fetch_sector_flow_rank
    df = fetch_sector_flow_rank()
    assert len(df) > 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_momentum.py::test_fetch_sector_flow_returns_dataframe -v`
Expected: FAIL

- [ ] **Step 3: Implement sector_rotation.py**

- `fetch_sector_flow_rank()` — calls `ak.stock_sector_fund_flow_rank()`, returns DataFrame
- `fetch_sector_stocks(sector_name)` — calls `ak.stock_board_industry_cons_em()`, returns constituent stocks
- `compute_sector_score(code)` — 0-100 score based on: sector flow rank, sector momentum, stock's position in sector

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_momentum.py::test_fetch_sector_flow_returns_dataframe -v`
Expected: PASS

---

### Task 9: Momentum scorer (weighted combination)

**Files:**
- Create: `momentum/momentum_scorer.py`
- Test: `tests/test_momentum.py`

- [ ] **Step 1: Write failing test**

```python
def test_momentum_scorer_returns_scored_list():
    from momentum.momentum_scorer import score_stocks
    # Mock the three signal sources
    # Should return list of {code, score, breakdown}
    result = score_stocks(top_n=10)
    assert isinstance(result, list)
    if len(result) > 0:
        assert 'code' in result[0]
        assert 'score' in result[0]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_momentum.py::test_momentum_scorer_returns_scored_list -v`
Expected: FAIL

- [ ] **Step 3: Implement momentum_scorer.py**

- `score_stocks(top_n=10)` that:
  1. Fetches capital flow rank → top 100 by flow
  2. For each, computes: capital_score (40%), tech_score (35%), sector_score (25%)
  3. `tech_score` = price breakout above N-day high + volume confirmation
  4. Returns sorted list of {code, name, score, breakdown: {capital, tech, sector}}
- `save_momentum_signal(results)` — save to `reports/momentum_signal.json`

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_momentum.py::test_momentum_scorer_returns_scored_list -v`
Expected: PASS

---

### Task 10: Risk control

**Files:**
- Create: `momentum/risk_control.py`
- Test: `tests/test_momentum.py`

- [ ] **Step 1: Write failing test**

```python
def test_risk_filter_excludes_st():
    import pandas as pd
    from momentum.risk_control import filter_candidates
    candidates = [
        {'code': '600519', 'name': '贵州茅台', 'score': 90},
        {'code': '000001', 'name': 'ST某某', 'score': 95},
        {'code': '000858', 'name': '五粮液', 'score': 85},
    ]
    result = filter_candidates(candidates)
    names = [r['name'] for r in result]
    assert 'ST某某' not in names
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_momentum.py::test_risk_filter_excludes_st -v`
Expected: FAIL

- [ ] **Step 3: Implement risk_control.py**

- `filter_candidates(candidates)` — filters out: ST, *ST, 连续2+涨停, 停牌股
- `check_stop_loss(code, cost, current)` — returns True if below -5%
- `check_take_profit(code, cost, current, days_held)` — returns True if above +15% or 3 days no new high
- `max_position_size(total_capital)` — returns 20% of momentum allocation

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_momentum.py::test_risk_filter_excludes_st -v`
Expected: PASS

---

## Phase 3: Hybrid Allocator

### Task 11: Regime-based capital split

**Files:**
- Create: `portfolio/hybrid_allocator.py`
- Test: `tests/test_hybrid_allocator.py`

- [ ] **Step 1: Write failing test**

```python
def test_hybrid_allocator_returns_split():
    from portfolio.hybrid_allocator import allocate
    result = allocate(regime='bull', total_capital=170000)
    assert result['mean_reversion'] > 0
    assert result['momentum'] > 0
    assert result['mean_reversion'] + result['momentum'] == 170000
    assert result['momentum_pct'] >= 0.10
    assert result['momentum_pct'] <= 0.30
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_hybrid_allocator.py::test_hybrid_allocator_returns_split -v`
Expected: FAIL

- [ ] **Step 3: Implement hybrid_allocator.py**

- `allocate(regime, total_capital)` — returns {mean_reversion, momentum, momentum_pct}
- Base split: bull=30%, neutral=15%, bear=5% momentum
- `adjust_for_performance(history, current_split)` — reduce momentum if 3 consecutive losing days, increase if 3 winning days
- `generate_orders(allocator_result, momentum_stocks, reversion_stocks)` — generates buy/sell orders

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_hybrid_allocator.py::test_hybrid_allocator_returns_split -v`
Expected: PASS

---

### Task 12: End-to-end integration test

**Files:**
- Test: `tests/test_hybrid_allocator.py`

- [ ] **Step 1: Write integration test**

```python
def test_full_pipeline_smoke():
    """Smoke test: all modules import and basic calls work."""
    from factors.auto_generator import get_function_set, ic_scorer
    from factors.auto_factors import wrap_expression
    from momentum.capital_flow import compute_capital_score
    from momentum.dragon_tiger import compute_dragon_score
    from momentum.sector_rotation import compute_sector_score
    from momentum.momentum_scorer import score_stocks
    from momentum.risk_control import filter_candidates
    from portfolio.hybrid_allocator import allocate
    # Just verify imports work
    assert callable(get_function_set)
    assert callable(ic_scorer)
    assert callable(allocate)
```

- [ ] **Step 2: Run test to verify it passes**

Run: `python -m pytest tests/test_hybrid_allocator.py::test_full_pipeline_smoke -v`
Expected: PASS

- [ ] **Step 3: Run full test suite**

Run: `python -m pytest tests/test_auto_generator.py tests/test_momentum.py tests/test_hybrid_allocator.py -v`
Expected: All PASS

- [ ] **Step 4: Commit**

Stage all new files and commit with message: "feat: auto factor generation + momentum strategy + hybrid allocator"
