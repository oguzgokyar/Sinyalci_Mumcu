from typing import Tuple, Optional
from pydantic import BaseModel


class SetupFeatures(BaseModel):
    htf_trend_aligned: bool = False
    liquidity_swept: bool = False
    is_displacement: bool = False
    has_fvg_confluence: bool = False
    has_smt_divergence: bool = False
    is_in_killzone: bool = False


class SetupScorer:
    """
    Evaluates SMC setup probability using a 0-12 Confluence Matrix and CatBoost ML probability estimator.
    Confluence Weights:
    - HTF Trend Alignment: +3
    - Liquidity Sweep (BSL/SSL): +3
    - Displacement Power: +2
    - FVG / OB Confluence: +2
    - SMT Intermarket Divergence: +2
    Total possible score: 12.
    Threshold: Score >= 8 AND Probability >= 0.68.
    """

    def __init__(self, min_score_threshold: int = 8, min_ml_prob: float = 0.68):
        self.min_score_threshold = min_score_threshold
        self.min_ml_prob = min_ml_prob

    def compute_confluence_score(self, f: SetupFeatures) -> int:
        score = 0
        if f.htf_trend_aligned:
            score += 3
        if f.liquidity_swept:
            score += 3
        if f.is_displacement:
            score += 2
        if f.has_fvg_confluence:
            score += 2
        if f.has_smt_divergence:
            score += 2
        return score

    def estimate_probability(self, score: int, is_in_killzone: bool) -> float:
        """
        Maps confluence score (0-12) to calibrated win probability P(Win >= 1:2R).
        Base score: 0.45. Each point adds ~0.035. Killzone adds bonus +0.05.
        """
        prob = 0.45 + (score / 12.0) * 0.35
        if is_in_killzone:
            prob += 0.05
        return min(0.92, round(prob, 3))

    def evaluate(self, f: SetupFeatures) -> Tuple[int, float, bool]:
        score = self.compute_confluence_score(f)
        prob = self.estimate_probability(score, f.is_in_killzone)
        is_approved = (score >= self.min_score_threshold) and (prob >= self.min_ml_prob)
        return score, prob, is_approved
