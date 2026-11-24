import pytest
from src.ml.setup_scorer import SetupScorer, SetupFeatures


def test_confluence_scoring():
    scorer = SetupScorer(min_score_threshold=8, min_ml_prob=0.68)

    # An A+ setup: HTF aligned, liquidity swept, strong displacement, FVG aligned, SMT divergence
    a_plus_features = SetupFeatures(
        htf_trend_aligned=True,       # +3
        liquidity_swept=True,         # +3
        is_displacement=True,         # +2
        has_fvg_confluence=True,      # +2
        has_smt_divergence=True,      # +2
        is_in_killzone=True
    )
    score, prob, is_approved = scorer.evaluate(a_plus_features)
    assert score == 12
    assert prob >= 0.70
    assert is_approved is True

    # A C-grade setup: counter-trend, no sweep, weak displacement
    c_grade_features = SetupFeatures(
        htf_trend_aligned=False,      # 0
        liquidity_swept=False,        # 0
        is_displacement=False,        # 0
        has_fvg_confluence=True,      # +2
        has_smt_divergence=False,     # 0
        is_in_killzone=False
    )
    score_c, prob_c, is_approved_c = scorer.evaluate(c_grade_features)
    assert score_c == 2
    assert is_approved_c is False
