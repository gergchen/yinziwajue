"""
qmt_broker.py - QMT/券商 API 对接模块
============================================================
支持的券商接口:
  1. QMT (迅投) - 通过 xtquant 库
  2. 通用接口 - 预留扩展

使用前提:
  - 已安装 QMT 客户端并登录
  - 已开通量化交易权限
  - pip install xtquant  (QMT专用)

用法:
  from execution.qmt_broker import QMTBroker

  broker = QMTBroker(account="your_account", account_type="STOCK")
  broker.connect()

  # 查余额
  balance = broker.get_balance()

  # 查持仓
  positions = broker.get_positions()

  # 下单
  broker.buy("600519.SH", amount=100)     # 买100股茅台
  broker.sell("000001.SZ", amount=200)    # 卖200股平安

  # 按权重调仓
  broker.rebalance(target_weights={"600519.SH": 0.15, "000858.SZ": 0.10}, total_assets=1000000)
============================================================
"""
import logging
import time
from typing import Dict, Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class QMTBroker:
    """
    QMT (迅投) 券商接口封装。

    参数
    ----------
    account : str
        资金账号
    account_type : str
        账户类型: "STOCK" (股票), "CREDIT" (信用)
    qmt_path : str
        QMT 安装路径 (用于本地连接)
    """

    def __init__(self, account: str, account_type: str = "STOCK", qmt_path: str = ""):
        self.account = account
        self.account_type = account_type
        self.qmt_path = qmt_path
        self.connected = False
        self._xt_trader = None
        self._session_id = None

    def connect(self) -> bool:
        """连接 QMT 客户端。"""
        try:
            from xtquant import xttrader, xtdata
            from xtquant.xttrader import XtQuantTrader, XtQuantTraderCallback

            # 创建交易对象
            self._xt_trader = XtQuantTrader(self.qmt_path, self._session_id)
            self._xt_trader.start()
            connect_result = self._xt_trader.connect()

            if connect_result == 0:
                self.connected = True
                logger.info("QMT 连接成功")
                return True
            else:
                logger.error("QMT 连接失败: %s", connect_result)
                return False

        except ImportError:
            logger.warning(
                "xtquant 未安装。请执行: pip install xtquant\n"
                "并确保 QMT 客户端已启动。"
            )
            return False
        except Exception as e:
            logger.error("QMT 连接异常: %s", e)
            return False

    def get_balance(self) -> Dict:
        """
        查询账户资金。

        返回
        -------
        dict: {total_asset, cash, market_value, frozen}
        """
        if not self.connected:
            logger.error("未连接 QMT")
            return {}

        try:
            from xtquant.xttype import StockAccount
            account_obj = StockAccount(self.account, self.account_type)
            asset = self._xt_trader.query_stock_asset(account_obj)

            return {
                "total_asset": asset.total_asset,
                "cash": asset.cash,
                "market_value": asset.market_value,
                "frozen": asset.frozen_cash,
            }
        except Exception as e:
            logger.error("查询余额失败: %s", e)
            return {}

    def get_positions(self) -> list:
        """
        查询当前持仓。

        返回
        -------
        list[dict]: [{code, name, amount, cost_price, market_value, profit}]
        """
        if not self.connected:
            logger.error("未连接 QMT")
            return []

        try:
            from xtquant.xttype import StockAccount
            account_obj = StockAccount(self.account, self.account_type)
            positions = self._xt_trader.query_stock_positions(account_obj)

            result = []
            for pos in positions:
                if pos.volume > 0:
                    result.append({
                        "code": pos.stock_code,
                        "amount": pos.volume,
                        "cost_price": pos.avg_price,
                        "market_value": pos.market_value,
                        "profit": pos.market_value - pos.volume * pos.avg_price,
                    })
            return result
        except Exception as e:
            logger.error("查询持仓失败: %s", e)
            return []

    def buy(self, code: str, amount: int = 0, price: float = 0, order_type: str = "market") -> Dict:
        """
        买入股票。

        参数
        ----------
        code : str
            股票代码 (如 "600519.SH")
        amount : int
            买入股数 (必须为100的整数倍)
        price : float
            限价单价格 (市价单填0)
        order_type : str
            "market" = 市价单, "limit" = 限价单

        返回
        -------
        dict: {success, order_id, message}
        """
        if not self.connected:
            return {"success": False, "message": "未连接 QMT"}

        try:
            from xtquant.xttype import StockAccount
            from xtquant import xtconstant

            account_obj = StockAccount(self.account, self.account_type)

            if order_type == "market":
                xt_price = 0
                xt_type = xtconstant.LATEST_PRICE
            else:
                xt_price = price
                xt_type = xtconstant.FIX_PRICE

            order_id = self._xt_trader.order_stock(
                account_obj, code, xtconstant.STOCK_BUY, amount, xt_type, xt_price
            )

            logger.info("买入下单: %s x %d @ %.2f -> order_id=%s", code, amount, price, order_id)
            return {"success": True, "order_id": order_id, "message": "下单成功"}

        except Exception as e:
            logger.error("买入失败: %s %s", code, e)
            return {"success": False, "message": str(e)}

    def sell(self, code: str, amount: int = 0, price: float = 0, order_type: str = "market") -> Dict:
        """
        卖出股票。
        参数同 buy。
        """
        if not self.connected:
            return {"success": False, "message": "未连接 QMT"}

        try:
            from xtquant.xttype import StockAccount
            from xtquant import xtconstant

            account_obj = StockAccount(self.account, self.account_type)

            if order_type == "market":
                xt_price = 0
                xt_type = xtconstant.LATEST_PRICE
            else:
                xt_price = price
                xt_type = xtconstant.FIX_PRICE
            order_id = self._xt_trader.order_stock(
                account_obj, code, xtconstant.STOCK_SELL, amount, xt_type, xt_price
            )

            logger.info("卖出下单: %s x %d @ %.2f -> order_id=%s", code, amount, price, order_id)
            return {"success": True, "order_id": order_id, "message": "下单成功"}

        except Exception as e:
            logger.error("卖出失败: %s %s", code, e)
            return {"success": False, "message": str(e)}

    def rebalance(self, target_weights: Dict[str, float], total_assets: float = 0) -> Dict:
        """
        按目标权重调仓。

        参数
        ----------
        target_weights : dict
            {股票代码: 目标权重}  例如 {"600519.SH": 0.15, "000858.SZ": 0.10}
        total_assets : float
            总资产 (不填则自动查询)

        返回
        -------
        dict: {trades: [{code, action, amount, reason}], summary}
        """
        if not self.connected:
            return {"trades": [], "summary": "未连接 QMT"}

        # 查询总资产
        if total_assets <= 0:
            balance = self.get_balance()
            total_assets = balance.get("total_asset", 0)

        if total_assets <= 0:
            return {"trades": [], "summary": "无法获取总资产"}

        # 查询当前持仓
        positions = self.get_positions()
        current_holdings = {p["code"]: p for p in positions}

        trades = []

        # 1. 卖出: 持仓中有但目标中没有的，或权重降低的
        for code, pos in current_holdings.items():
            current_weight = pos["market_value"] / total_assets if total_assets > 0 else 0
            target_weight = target_weights.get(code, 0)

            if target_weight < current_weight - 0.01:
                # 需要减仓或清仓
                if target_weight < 0.01:
                    # 清仓
                    amount = pos["amount"]
                    reason = "清仓"
                else:
                    # 减仓
                    target_value = total_assets * target_weight
                    current_value = pos["market_value"]
                    reduce_value = current_value - target_value
                    amount = int(reduce_value / pos["cost_price"] / 100) * 100
                    reason = f"减仓 {current_weight:.1%} -> {target_weight:.1%}"

                if amount > 0:
                    result = self.sell(code, amount)
                    trades.append({
                        "code": code,
                        "action": "SELL",
                        "amount": amount,
                        "reason": reason,
                        "result": result,
                    })

        # 2. 买入: 目标中有但持仓中没有的，或权重升高的
        for code, target_weight in target_weights.items():
            if target_weight < 0.01:
                continue

            current_pos = current_holdings.get(code)
            current_value = current_pos["market_value"] if current_pos else 0
            current_weight = current_value / total_assets if total_assets > 0 else 0

            if target_weight > current_weight + 0.01:
                # 需要加仓
                target_value = total_assets * target_weight
                add_value = target_value - current_value

                # 用最新价估算股数 (实际应查询实时行情)
                if current_pos and current_pos["cost_price"] > 0:
                    est_price = current_pos["cost_price"]
                else:
                    est_price = 100  # 粗略估算, 实际应查行情

                amount = int(add_value / est_price / 100) * 100
                if amount >= 100:
                    reason = f"加仓 {current_weight:.1%} -> {target_weight:.1%}"
                    result = self.buy(code, amount)
                    trades.append({
                        "code": code,
                        "action": "BUY",
                        "amount": amount,
                        "reason": reason,
                        "result": result,
                    })

        summary = f"调仓完成: {len(trades)} 笔交易"
        logger.info(summary)

        return {"trades": trades, "summary": summary}


class PaperBroker(QMTBroker):
    """
    模拟券商 (Paper Trading)。
    不需要真实 QMT，用于测试策略。
    """

    def __init__(self, initial_cash: float = 1_000_000):
        super().__init__(account="PAPER", account_type="STOCK")
        self.initial_cash = initial_cash
        self.cash = initial_cash
        self.positions: Dict[str, Dict] = {}  # {code: {amount, cost_price, market_value}}
        self.connected = True
        self.trade_log = []

    def get_balance(self) -> Dict:
        market_value = sum(p["market_value"] for p in self.positions.values())
        return {
            "total_asset": self.cash + market_value,
            "cash": self.cash,
            "market_value": market_value,
            "frozen": 0,
        }

    def get_positions(self) -> list:
        return [
            {"code": code, "amount": p["amount"], "cost_price": p["cost_price"],
             "market_value": p["market_value"], "profit": p["market_value"] - p["amount"] * p["cost_price"]}
            for code, p in self.positions.items()
            if p["amount"] > 0
        ]

    def buy(self, code: str, amount: int = 0, price: float = 10, order_type: str = "market") -> Dict:
        cost = amount * price * (1 + 0.0003)  # 含手续费
        if cost > self.cash:
            return {"success": False, "message": f"资金不足: 需要 {cost:.2f}, 可用 {self.cash:.2f}"}

        self.cash -= cost
        if code in self.positions:
            old = self.positions[code]
            total_amount = old["amount"] + amount
            avg_price = (old["amount"] * old["cost_price"] + amount * price) / total_amount if total_amount > 0 else price
            self.positions[code] = {"amount": total_amount, "cost_price": avg_price, "market_value": total_amount * price}
        else:
            self.positions[code] = {"amount": amount, "cost_price": price, "market_value": amount * price}

        self.trade_log.append({"time": datetime.now().isoformat(), "action": "BUY", "code": code, "amount": amount, "price": price})
        logger.info("[Paper] BUY %s x %d @ %.2f", code, amount, price)
        return {"success": True, "order_id": len(self.trade_log), "message": "模拟买入成功"}

    def sell(self, code: str, amount: int = 0, price: float = 10, order_type: str = "market") -> Dict:
        pos = self.positions.get(code)
        if not pos or pos["amount"] < amount:
            return {"success": False, "message": f"持仓不足: {code}"}

        revenue = amount * price * (1 - 0.0013)  # 含印花税+手续费
        self.cash += revenue
        pos["amount"] -= amount
        pos["market_value"] = pos["amount"] * price

        if pos["amount"] == 0:
            del self.positions[code]

        self.trade_log.append({"time": datetime.now().isoformat(), "action": "SELL", "code": code, "amount": amount, "price": price})
        logger.info("[Paper] SELL %s x %d @ %.2f", code, amount, price)
        return {"success": True, "order_id": len(self.trade_log), "message": "模拟卖出成功"}

    def summary(self) -> str:
        bal = self.get_balance()
        lines = [
            f"\n{'='*40}",
            f"  Paper Trading Summary",
            f"{'='*40}",
            f"  Initial Cash:  {self.initial_cash:>12,.0f}",
            f"  Total Asset:   {bal['total_asset']:>12,.0f}",
            f"  Cash:          {bal['cash']:>12,.0f}",
            f"  Market Value:  {bal['market_value']:>12,.0f}",
            f"  P&L:           {bal['total_asset'] - self.initial_cash:>12,.0f}",
            f"  Return:        {(bal['total_asset'] / self.initial_cash - 1) * 100:>11.2f}%",
            f"  Total Trades:  {len(self.trade_log):>12d}",
            f"{'='*40}",
        ]
        return "\n".join(lines)
