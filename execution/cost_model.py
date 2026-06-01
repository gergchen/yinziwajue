class CostModel:

    def __init__(self, fee_rate=0.001, slippage_pct=0.001):
        self.fee_rate = fee_rate
        self.slippage_pct = slippage_pct

    def adjust_price(self, price, side="buy"):
        if side == "buy":
            return price * (1 + self.slippage_pct)
        else:
            return price * (1 - self.slippage_pct)

    def cost(self, price, amount):
        return price * amount * self.fee_rate
