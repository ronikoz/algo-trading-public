DEFAULT_PROFILE = "balanced"

PROFILES = {
    "balanced": {
        "weights": {
            "momentum": 0.3,
            "trend": 0.25,
            "mean_reversion": 0.2,
            "volatility": 0.15,
            "liquidity": 0.1,
        },
        "settings": {
            "min_history_days": 120,
            "min_avg_volume": 500_000,
        },
    },
    "trend": {
        "weights": {
            "momentum": 0.35,
            "trend": 0.4,
            "mean_reversion": 0.1,
            "volatility": 0.1,
            "liquidity": 0.05,
        },
        "settings": {
            "min_history_days": 120,
            "min_avg_volume": 500_000,
        },
    },
    "mean_reversion": {
        "weights": {
            "momentum": 0.15,
            "trend": 0.2,
            "mean_reversion": 0.45,
            "volatility": 0.1,
            "liquidity": 0.1,
        },
        "settings": {
            "min_history_days": 120,
            "min_avg_volume": 300_000,
        },
    },
    "volatility": {
        "weights": {
            "momentum": 0.1,
            "trend": 0.15,
            "mean_reversion": 0.15,
            "volatility": 0.5,
            "liquidity": 0.1,
        },
        "settings": {
            "min_history_days": 120,
            "min_avg_volume": 300_000,
        },
    },
}
