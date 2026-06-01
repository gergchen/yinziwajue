from .cost_model import CostModel
from .position_manager import PositionManager


class Executor:

    def __init__(self, cost_model=None, position_manager=None):
        self.cost_model = cost_model or CostModel()
        self.position_manager = position_manager or PositionManager()

    def execute(self, weights, last_prices, side="buy"):
        # Enforce position limits
        weights = self.position_manager.enforce_limits(weights)

        # Simulate execution prices
        exec_prices = {}
        for symbol in weights.index:
            price = last_prices.get(symbol)
            if price:
                exec_prices[symbol] = self.cost_model.adjust_price(price, side)
            else:
                exec_prices[symbol] = 0

        # Calculate costs
        costs = {}
        for symbol in weights.index:
            if symbol in exec_prices:
                costs[symbol] = self.cost_model.cost(exec_prices[symbol], weights[symbol])
            else:
                costs[symbol] = 0

        return {
            "weights": weights,
            "exec_prices": exec_prices,
            "costs": costs,
            "total_cost": sum(costs.values())
        }
