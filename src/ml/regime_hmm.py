from enum import Enum
from typing import Tuple
import numpy as np
import polars as pl
from hmmlearn.hmm import GaussianHMM


class MarketRegime(str, Enum):
    RANGE = "RANGE"       # 0: Low volatility consolidation (Sweep models active)
    TREND = "TREND"       # 1: Expansion / Directional flow (BOS/FVG continuation)
    SHOCK = "SHOCK"       # 2: Volatility Shock / Chaos (New order entry frozen)


class MarketRegimeHMM:
    """
    3-State Gaussian Hidden Markov Model for detecting market regime.
    Sorts hidden states by their estimated volatility variance:
    - State with lowest variance = RANGE
    - State with medium variance = TREND
    - State with highest variance = SHOCK
    """

    def __init__(self, n_regimes: int = 3, random_state: int = 42):
        self.n_regimes = n_regimes
        self.model = GaussianHMM(
            n_components=n_regimes,
            covariance_type="diag",
            n_iter=100,
            random_state=random_state
        )
        self.is_fitted = False
        self.state_map = {}

    def _extract_features(self, df: pl.DataFrame) -> np.ndarray:
        closes = df["close"].to_numpy()
        highs = df["high"].to_numpy()
        lows = df["low"].to_numpy()

        # Log returns
        log_ret = np.diff(np.log(closes), prepend=np.log(closes[0]))
        # Normalized range (High - Low) / Close
        norm_range = (highs - lows) / closes

        features = np.column_stack([log_ret, norm_range])
        return np.nan_to_num(features, nan=0.0)

    def fit(self, df: pl.DataFrame):
        X = self._extract_features(df)
        if len(X) < 10:
            return
        self.model.fit(X)
        self.is_fitted = True

        # Map hidden components by their variance (volatility)
        # Covariances shape: (n_components, n_features)
        covars = getattr(self.model, "covars_", None)
        if covars is not None:
            variances = covars[:, 0, 0] if covars.ndim == 3 else covars[:, 0]
            sorted_indices = np.argsort(variances)

            # 0 -> Lowest variance (RANGE), 1 -> Medium (TREND), 2 -> Highest (SHOCK)
            self.state_map = {
                int(sorted_indices[0]): MarketRegime.RANGE,
                int(sorted_indices[1]): MarketRegime.TREND,
                int(sorted_indices[2]): MarketRegime.SHOCK
            }

    def predict_current_regime(self, df: pl.DataFrame) -> Tuple[MarketRegime, bool]:
        """
        Returns (MarketRegime, is_trade_allowed).
        If SHOCK regime is detected, is_trade_allowed is False!
        """
        if not self.is_fitted:
            # Default to TREND if not yet fitted
            return MarketRegime.TREND, True

        X = self._extract_features(df)
        hidden_states = self.model.predict(X)
        latest_hidden = hidden_states[-1]
        regime = self.state_map.get(latest_hidden, MarketRegime.TREND)

        is_trade_allowed = (regime != MarketRegime.SHOCK)
        return regime, is_trade_allowed
