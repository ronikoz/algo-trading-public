import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from datetime import datetime
import warnings

# Suppress sklearn warnings if any
warnings.filterwarnings("ignore")


class PricePredictor:
    def __init__(self, ticker, provider):
        self.ticker = ticker
        self.provider = provider
        self.model = LinearRegression()

    def predict_trend(self, days_ahead=30):
        """
        Trains a Linear Regression model on 1-year history to predict future price.
        Returns:
            - predicted_price (float)
            - trend_slope (float)
            - r_squared (float)
        """
        try:
            # 1. Fetch History
            hist = self.provider.get_price_history(self.ticker, days=365)

            if hist.empty or len(hist) < 60:
                return None

            df = hist.reset_index(drop=True)
            df["TimeIndex"] = np.arange(len(df))

            X = df[["TimeIndex"]]
            y = df["Close"]

            split_idx = int(len(df) * 0.8)
            X_train = X.iloc[:split_idx]
            y_train = y.iloc[:split_idx]
            X_val = X.iloc[split_idx:]
            y_val = y.iloc[split_idx:]

            self.model.fit(X_train, y_train)

            last_idx = df["TimeIndex"].iloc[-1]
            future_idx = np.array([[last_idx + days_ahead]])

            predicted_price = float(self.model.predict(future_idx)[0])
            slope = float(self.model.coef_[0])
            r2_train = float(self.model.score(X_train, y_train))
            r2_val = float(self.model.score(X_val, y_val)) if len(X_val) > 5 else None

            return {
                "current_price": float(y.iloc[-1]),
                "predicted_price": predicted_price,
                "slope": slope,
                "r_squared_train": r2_train,
                "r_squared_val": r2_val,
                "days_ahead": days_ahead,
            }

        except Exception as e:
            # print(f"ML Error: {e}")
            return None
