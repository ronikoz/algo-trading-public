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
            # We use 1y history for trend
            hist = self.provider.get_historical_volatility(self.ticker, days=252) # Reusing this method to get hist DF
            
            if hist.empty or len(hist) < 30:
                return None
                
            # 2. Prepare Data
            df = hist.reset_index()
            
            # Create integer time index
            df['TimeIndex'] = np.arange(len(df))
            
            X = df[['TimeIndex']]
            y = df['Close']
            
            # 3. Train Model
            self.model.fit(X, y)
            
            # 4. Predict
            last_idx = df['TimeIndex'].iloc[-1]
            future_idx = np.array([[last_idx + days_ahead]])
            
            predicted_price = self.model.predict(future_idx)[0]
            slope = self.model.coef_[0]
            r_sq = self.model.score(X, y)
            
            return {
                "current_price": y.iloc[-1],
                "predicted_price": predicted_price,
                "slope": slope,
                "r_squared": r_sq,
                "days_ahead": days_ahead
            }
            
        except Exception as e:
            # print(f"ML Error: {e}")
            return None
