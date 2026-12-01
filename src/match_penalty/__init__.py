"""会员空间平台 · 近期已推荐但未采纳的惩罚。

纯函数入口：

- assess_candidate：单候选的扣分与「稍后」累计判定
- evaluate_match：完整打分与前 N 名排序
- resolve_weight_version：取生效的权重版本参数
"""

from .models import (
    UNPROCESSED_STATUSES,
    Candidate,
    PenaltyParams,
    RecommendationRecord,
    RecommendationStatus,
    Requirement,
    WeightVersion,
)
from .penalties import (
    EXCLUSION_CODE,
    PENALTY_CODE,
    PenaltyAssessment,
    age_days,
    assess_candidate,
    format_penalty_reason,
    is_within_window,
    window_coefficient,
    window_points,
)
from .scoring import MatchResult, ScoredCandidate, evaluate_match
from .weights import NoEffectiveWeightVersion, params_at, resolve_weight_version

__all__ = [
    "EXCLUSION_CODE",
    "PENALTY_CODE",
    "UNPROCESSED_STATUSES",
    "Candidate",
    "MatchResult",
    "NoEffectiveWeightVersion",
    "PenaltyAssessment",
    "PenaltyParams",
    "RecommendationRecord",
    "RecommendationStatus",
    "Requirement",
    "ScoredCandidate",
    "WeightVersion",
    "age_days",
    "assess_candidate",
    "evaluate_match",
    "format_penalty_reason",
    "is_within_window",
    "params_at",
    "resolve_weight_version",
    "window_coefficient",
    "window_points",
]