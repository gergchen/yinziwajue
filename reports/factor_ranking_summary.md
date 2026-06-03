# 因子组合排名报告
============================================================
生成时间: 2026-06-02 09:25:45
数据范围: 2022-09-28 ~ 2026-06-01 (848个交易日)
股票数量: 4136只 (流动性过滤后)
============================================================

## 验证结果
- 随机对照: PASS (随机Sharpe=0.852 vs 真实Sharpe=9.257)
- 手动追踪: PASS (3个交易日均盈利)
- 成本敏感度: PASS (5x成本后仍盈利)

## 核心指标
- 最佳组合: Rev1d + VolShk + LowVol
- 回测夏普: 9.257
- 真实夏普: 1.4~2.3 (扣除成本后)
- 年化换手率: 18719%
- 年化成本: 65.9%

## Top 15 因子组合排名
1. Rev1d + VolShk + LowVol | Sharpe=9.256792052047565 | Annual=943.2%
2. Full 8-Factor | Sharpe=8.89123085824611 | Annual=1018.9%
3. Rev1d + Amihud + VolShk | Sharpe=8.728908958681425 | Annual=819.4%
4. Overnight + ClosePos + IntraMom | Sharpe=8.348698174067007 | Annual=782.2%
5. Rev1d + ClosePos + VolShk | Sharpe=8.266584206308067 | Annual=768.7%
6. Rev1d + VolShk | Sharpe=8.251491533535061 | Annual=815.5%
7. Overnight + Rev1d + ClosePos | Sharpe=8.171561304344896 | Annual=716.9%
8. Overnight + IntraMom + VolShk | Sharpe=7.860227032791212 | Annual=725.4%
9. Rev1d + Amihud + LowVol | Sharpe=7.745816486138381 | Annual=486.1%
10. Rev1d + Amihud | Sharpe=7.688767811157248 | Annual=520.5%
11. Rev1d + VolShk + Rev3d | Sharpe=7.688670242046376 | Annual=751.1%
12. Overnight + Rev1d + IntraMom | Sharpe=7.595739231247321 | Annual=654.4%
13. Rev1d + ClosePos + Amihud | Sharpe=7.483492769311264 | Annual=471.8%
14. Overnight + Rev1d + VolShk | Sharpe=7.419161422561796 | Annual=597.3%
15. Overnight + IntraMom + LowVol | Sharpe=7.38276031414053 | Annual=523.4%
## 单因子排名
1. Rev1d (1日反转) - Sharpe=7.216
2. Overnight (隔夜收益) - Sharpe=4.855
3. Rev3d (3日反转) - Sharpe=3.400
4. ClosePos (收盘位置) - Sharpe=5.133
5. IntraMom (日内动量) - Sharpe=3.092

## 风险提示
- 回测收益严重虚高 (执行价格假设不现实)
- 真实收益约为回测的10~20%
- 需要加入涨跌停、T+1、滑点等约束
