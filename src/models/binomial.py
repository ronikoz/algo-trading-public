import numpy as np

class BinomialTreePricer:
    """
    Cox-Ross-Rubinstein (CRR) Binomial Tree Model for American Options.
    """
    def __init__(self, S, K, T, r, sigma, N=100, is_call=True, is_american=True):
        """
        :param S: Spot Price
        :param K: Strike Price
        :param T: Time to Expiry (in years)
        :param r: Risk-Free Rate (annualized, e.g. 0.05)
        :param sigma: Volatility (annualized, e.g. 0.2)
        :param N: Number of time steps (height of tree)
        :param is_call: True for Call, False for Put
        :param is_american: True for American (Early Exercise), False for European
        """
        self.S = S
        self.K = K
        self.T = T
        self.r = r
        self.sigma = sigma
        self.N = N
        self.is_call = is_call
        self.is_american = is_american
        
        # Derived parameters
        self.dt = T / N
        self.u = np.exp(sigma * np.sqrt(self.dt))  # Up factor
        self.d = 1 / self.u                        # Down factor
        self.p = (np.exp(r * self.dt) - self.d) / (self.u - self.d)  # Risk-neutral prob
        self.discount = np.exp(-r * self.dt)

    def price(self):
        """
        Calculates Fair Value using backward induction.
        """
        # 1. Initialize Asset Price Tree at expiration (Leaf nodes)
        # We only need the final layer of asset prices to start backward induction
        asset_prices = self.S * (self.u ** np.arange(self.N, -1, -1)) * (self.d ** np.arange(0, self.N + 1, 1))
        
        # 2. Initialize Option Values at expiration (Intrinsic Value)
        if self.is_call:
            values = np.maximum(0, asset_prices - self.K)
        else:
            values = np.maximum(0, self.K - asset_prices)
            
        # 3. Backward Recursion
        # Iterate backwards from time step N-1 to 0
        for i in range(self.N - 1, -1, -1):
            # Recalculate asset prices for this time step 'i'
            # Asset prices at step i are needed for checking Early Exercise
            # We can optimize: Asset Price at node j = S * u^(i-j) * d^j
            # But simpler here: Just slice the previous layer's underlying asset calc or recompute.
            # Recomputing layer i asset prices:
            current_asset_prices = self.S * (self.u ** np.arange(i, -1, -1)) * (self.d ** np.arange(0, i + 1, 1))
            
            # Calculate Continuation Value (Risk-Neutral Expectation)
            # stored in 'values' array which shrinks by 1 size each step
            # values[j] becomes (p*values[j] + (1-p)*values[j+1]) * discount
            
            continuation_values = self.discount * (self.p * values[:-1] + (1 - self.p) * values[1:])
            
            if self.is_american:
                # Check for Early Exercise
                if self.is_call:
                    intrinsic_values = np.maximum(0, current_asset_prices - self.K)
                else:
                    intrinsic_values = np.maximum(0, self.K - current_asset_prices)
                
                # Value is max of holding vs exercising
                values = np.maximum(intrinsic_values, continuation_values)
            else:
                values = continuation_values

        return values[0]

# Verification Helper (similar to Implementation Plan example)
if __name__ == "__main__":
    # Test with AAPL-like numbers
    # S=230, K=230, T=30/365, r=0.05, sigma=0.225
    pricer = BinomialTreePricer(S=230, K=230, T=30/365, r=0.05, sigma=0.225, N=50, is_call=True, is_american=True)
    print(f"BOPM Price: {pricer.price():.4f}")
