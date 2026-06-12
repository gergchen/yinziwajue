# 因子生命周期管理方案

## 问题诊断

### 案例分析：300831 和 301528

**300831（评分36.04，实际亏损-17.93%）**
- 根因：amihud_5 因子值异常大（93336400038750938724494558404361467098824704.0000）
- 问题：因子未归一化，极端值主导评分
- 结果：误选为第一名，实际是数据错误

**301528（评分8.41，实际亏损-7.12%）**
- 因子分布：close_position 85.8%，intraday_mom 92.8%，overnight_ret 96.8%
- 问题：因子排名靠前但仍亏损
- 可能原因：因子失效或不适合当前市场阶段

## 方案设计

### 1. 因子归一化（必须）

**当前问题：**
- 原始因子值直接加权求和
- 极端值（如 amihud_5）会主导评分
- 不同因子量纲不同，无法直接比较

**解决方案：分位数归一化**

```python
def normalize_factor(df, factor_name):
    """将因子值归一化到 [0, 1] 区间"""
    # 按日期分组计算分位数
    df[f'{factor_name}_rank'] = df.groupby('trade_date')[factor_name].rank(pct=True)
    return df
```

**优点：**
- 消除极端值影响
- 所有因子在同一量纲
- 保留相对排名信息

### 2. 异常值检测（必须）

**当前问题：**
- amihud_5 出现天文数字（10^43 级别）
- 没有任何检测机制

**解决方案：基于分位数的异常值过滤**

```python
def detect_outliers(df, factor_name, lower=0.01, upper=0.99):
    """检测并标记异常值"""
    q_low = df.groupby('trade_date')[factor_name].quantile(lower)
    q_high = df.groupby('trade_date')[factor_name].quantile(upper)
    
    # 标记异常值
    df[f'{factor_name}_outlier'] = (
        (df[factor_name] < q_low) | 
        (df[factor_name] > q_high)
    )
    
    # 将异常值设为 NaN（不参与评分）
    df.loc[df[f'{factor_name}_outlier'], factor_name] = np.nan
    
    return df
```

**参数：**
- lower=0.01：过滤最低1%的异常值
- upper=0.99：过滤最高1%的异常值
- 可根据因子特性调整

### 3. 因子IC监控（核心）

**当前问题：**
- 不知道因子是否有效
- 不知道因子是否失效
- 没有因子淘汰机制

**解决方案：每日计算因子IC（信息系数）**

```python
def calculate_factor_ic(df, factor_name, forward_days=1):
    """计算因子IC"""
    # 计算未来N日收益
    df['forward_return'] = df.groupby('ts_code')['close'].pct_change(forward_days).shift(-forward_days)
    
    # 按日期计算IC
    ic_series = []
    for date, group in df.groupby('trade_date'):
        factor_values = group[factor_name].dropna()
        returns = group['forward_return'].dropna()
        
        # 对齐索引
        common_idx = factor_values.index.intersection(returns.index)
        if len(common_idx) < 50:
            continue
        
        corr = factor_values.loc[common_idx].corr(returns.loc[common_idx])
        ic_series.append({'date': date, 'ic': corr})
    
    return pd.DataFrame(ic_series)
```

**IC解读：**
- IC > 0.03：因子有效
- 0.01 < IC < 0.03：因子弱有效
- IC < 0.01：因子无效
- IC < 0：因子反向（可能需要反转使用）

### 4. 因子时效性检测（核心）

**当前问题：**
- 不知道因子是否在衰减
- 不知道因子适合什么市场阶段

**解决方案：滚动IC + 市场阶段分析**

```python
def analyze_factor_timeliness(df, factor_name, window=20):
    """分析因子时效性"""
    ic_df = calculate_factor_ic(df, factor_name)
    
    # 滚动IC均值
    ic_df['ic_ma'] = ic_df['ic'].rolling(window).mean()
    
    # IC衰减检测
    ic_df['ic_declining'] = ic_df['ic_ma'] < ic_df['ic_ma'].shift(1)
    
    # 连续衰减天数
    ic_df['declining_days'] = ic_df['ic_declining'].astype(int).groupby(
        (~ic_df['ic_declining']).cumsum()
    ).cumsum()
    
    return ic_df
```

**判断标准：**
- IC连续衰减 > 5天：因子可能失效
- IC在特定市场阶段表现差：因子不适合当前阶段

### 5. 因子-市场阶段匹配（核心）

**当前问题：**
- 不知道因子适合什么市场阶段
- 牛市因子在熊市可能失效

**解决方案：分阶段IC分析**

```python
def analyze_factor_by_regime(df, factor_name):
    """分析因子在不同市场阶段的表现"""
    from regime.regime_detector import RegimeDetector
    
    # 检测市场阶段
    detector = RegimeDetector()
    df = detector.classify(df)
    
    # 按阶段计算IC
    regime_ic = {}
    for regime in ['bull', 'bear', 'sideways', 'high_vol']:
        regime_data = df[df['regime'] == regime]
        if len(regime_data) > 100:
            ic = calculate_factor_ic(regime_data, factor_name)
            regime_ic[regime] = ic['ic'].mean()
    
    return regime_ic
```

**应用：**
- 牛市因子（overnight_ret, momentum）：在牛市加权
- 熊市因子（volatility, reversal）：在熊市加权
- 震荡因子（mean_reversion）：在震荡市加权

### 6. 因子淘汰机制（核心）

**当前问题：**
- 58个因子全部平等参与
- 没有淘汰失效因子

**解决方案：基于IC的动态权重调整**

```python
def adjust_factor_weights(factor_ics, current_regime):
    """根据IC和市场阶段调整因子权重"""
    weights = {}
    
    for factor, ic_data in factor_ics.items():
        # 基础权重 = IC均值
        base_weight = ic_data['ic_mean']
        
        # 阶段调整 = 当前阶段IC / 总体IC
        regime_ic = ic_data.get('regime_ic', {}).get(current_regime, 0)
        total_ic = ic_data['ic_mean']
        regime_factor = regime_ic / total_ic if total_ic > 0 else 0
        
        # 最终权重
        final_weight = base_weight * regime_factor
        
        # 淘汰阈值
        if final_weight < 0.01:
            weights[factor] = 0  # 淘汰
        else:
            weights[factor] = final_weight
    
    return weights
```

**淘汰规则：**
- IC < 0.01 连续10天：降权50%
- IC < 0.01 连续20天：降权至0（淘汰）
- IC < 0 连续5天：立即反转因子方向

### 7. 归因分析系统（核心）

**当前问题：**
- 不知道亏损是因子问题还是市场问题
- 无法区分因子失效和市场下跌

**解决方案：Brinson归因 + 因子归因**

```python
def attribute_performance(portfolio_return, benchmark_return, factor_exposures):
    """Brinson归因 + 因子归因"""
    # 1. Brinson归因
    allocation_effect = sum(
        (portfolio_weight - benchmark_weight) * (benchmark_sector_return - benchmark_return)
        for portfolio_weight, benchmark_weight, benchmark_sector_return in zip(...)
    )
    
    selection_effect = sum(
        benchmark_weight * (portfolio_sector_return - benchmark_sector_return)
        for benchmark_weight, portfolio_sector_return, benchmark_sector_return in zip(...)
    )
    
    interaction_effect = sum(
        (portfolio_weight - benchmark_weight) * (portfolio_sector_return - benchmark_sector_return)
        for portfolio_weight, benchmark_weight, portfolio_sector_return, benchmark_sector_return in zip(...)
    )
    
    # 2. 因子归因
    factor_contribution = {}
    for factor, exposure in factor_exposures.items():
        factor_return = calculate_factor_return(factor)
        factor_contribution[factor] = exposure * factor_return
    
    return {
        'allocation_effect': allocation_effect,
        'selection_effect': selection_effect,
        'interaction_effect': interaction_effect,
        'factor_contribution': factor_contribution
    }
```

**归因结果：**
- 如果 factor_contribution 为负：因子本身失效
- 如果 allocation_effect 为负：市场下跌导致
- 如果 selection_effect 为负：选股能力问题

## 实施计划

### 阶段1：因子归一化 + 异常值检测（立即）
- 修改因子计算代码
- 添加分位数归一化
- 添加异常值检测和过滤

### 阶段2：因子IC监控（1周）
- 每日计算因子IC
- 保存IC历史
- 添加IC衰减告警

### 阶段3：因子时效性分析（2周）
- 分析因子在不同市场阶段的表现
- 建立因子-市场阶段匹配模型
- 动态调整因子权重

### 阶段4：归因分析系统（1个月）
- 实现Brinson归因
- 实现因子归因
- 区分因子失效和市场下跌

## 验证标准

1. 因子归一化后，极端值不再主导评分
2. 异常值被正确检测和过滤
3. IC监控能及时发现因子失效
4. 因子时效性分析能识别不适合当前阶段的因子
5. 归因分析能区分因子问题和市场问题
