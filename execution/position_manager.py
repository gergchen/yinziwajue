class PositionManager:

    def __init__(self, max_weight=0.2):
        self.max_weight = max_weight

    def enforce_limits(self, weights):
        weights = weights.copy()
        weights[weights > self.max_weight] = self.max_weight
        if weights.sum() > 0:
            weights = weights / weights.sum()
        return weights
