import pandas as pd
import numpy as np


class WalkForwardEngine:

    def __init__(self, train_size=120, test_size=20):
        self.train_size = train_size
        self.test_size = test_size

    def run(self, df, factor_name):
        df = df.copy()
        date_col = "trade_date" if "trade_date" in df.columns else "date"
        df = df.sort_values(date_col)

        results = []
        dates = sorted(df[date_col].unique())

        idx = 0
        while idx + self.train_size + self.test_size < len(dates):
            train_dates = dates[idx : idx + self.train_size]
            test_dates = dates[idx + self.train_size : idx + self.train_size + self.test_size]

            train = df[df[date_col].isin(train_dates)]
            test = df[df[date_col].isin(test_dates)].copy()

            ic_train = train[factor_name].corr(train["next_return"])
            ic_test = test[factor_name].corr(test["next_return"])

            test["rank"] = test.groupby(date_col)[factor_name].rank(ascending=False)
            long = test[test["rank"] <= 30]
            ret = long.groupby(date_col)["next_return"].mean().mean()

            results.append({
                "train_start": train_dates[0],
                "test_start": test_dates[0],
                "ic_train": ic_train,
                "ic_test": ic_test,
                "return": ret
            })

            idx += self.test_size

        return pd.DataFrame(results)
