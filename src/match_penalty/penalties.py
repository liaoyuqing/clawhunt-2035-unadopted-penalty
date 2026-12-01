"""近期已推荐但未采纳的惩罚：时间窗、阶跃衰减、重复推荐只计一次。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Sequence

from .models import (
    UNPROCESSED_STATUSES,
    PenaltyParams,
    RecommendationRecord,
    RecommendationStatus,
    Requirement,
    ensure_utc,
)

SECONDS_PER_DAY = 86_400.0

PENALTY_CODE = "RECENT_UNPROCESSED_RECOMMENDATION"
EXCLUSION_CODE = "DEFERRED_LIMIT_REACHED"


def age_days(recommended_at: datetime, now: datetime) -> float:
    """推荐距今天数；负数表示记录时间在 now 之后（调用方按无效处理）。"""
    return (ensure_utc(now) - ensure_utc(recommended_at)).total_seconds() / SECONDS_PER_DAY


def is_within_window(days: float, window_days: int) -> bool:
    """窗口判定：0 <= 天数 < window_days；恰好 30 天整已在窗口外。"""
    return 0.0 <= days < float(window_days)


def window_coefficient(days: float, window_days: int) -> float:
    """阶跃衰减系数：窗口内 1.0，窗口外归零。"""
    return 1.0 if is_within_window(days, window_days) else 0.0


def window_points(days: float, params: PenaltyParams) -> float:
    """最终扣分 = 衰减系数 x 权重版本里的分值。"""
    return round(params.penalty_points * window_coefficient(days, params.window_days), 6)


def format_penalty_reason(days: float) -> str:
    """扣分原因文案，例如「12 天前已推荐，未处理」。"""
    whole = int(days)
    if whole <= 0:
        return "今日已推荐，未处理"
    return f"{whole} 天前已推荐，未处理"


@dataclass(frozen=True, slots=True)
class PenaltyAssessment:
    """单个候选在单条需求下的惩罚判定结果。"""

    candidate_id: str
    points: float
    coefficient: float
    code: str | None
    reason: str | None
    age_days: float | None
    applied_record_id: str | None
    matched_record_ids: tuple[str, ...]
    deferral_count: int
    excluded_from_top_n: bool

    @property
    def applied(self) -> bool:
        return self.points < 0

    def penalty_entries(self, weight_version_id: str) -> list[dict]:
        """转成 match.penalties 的条目；未触发时为空列表。"""
        if not self.applied:
            return []
        return [
            {
                "code": self.code,
                "points": self.points,
                "coefficient": self.coefficient,
                "age_days": round(self.age_days or 0.0, 6),
                "reason": self.reason,
                "applied_record_id": self.applied_record_id,
                "matched_record_ids": list(self.matched_record_ids),
                "weight_version_id": weight_version_id,
            }
        ]


def assess_candidate(
    requirement: Requirement,
    candidate_id: str,
    records: Sequence[RecommendationRecord],
    params: PenaltyParams,
    now: datetime,
) -> PenaltyAssessment:
    """判定候选在本需求下的扣分与「稍后」累计，纯函数，不写库。"""
    now = ensure_utc(now)
    baseline = requirement.content_updated_at
    own = [
        r
        for r in records
        if r.requirement_id == requirement.id and r.candidate_id == candidate_id
    ]
    # 需求内容被编辑后，编辑之前的推荐记录不再参与本单的任何限制（AC3）
    live = [r for r in own if r.recommended_at >= baseline]
    adopted = [r for r in live if r.status is RecommendationStatus.ADOPTED]
    unprocessed = [r for r in live if r.status in UNPROCESSED_STATUSES]
    deferral_count = sum(1 for r in live if r.status is RecommendationStatus.DEFERRED)

    # 已采纳视为终态：只要采纳发生在最近一条未处理记录之后，就不再扣分（已采纳不计罚）
    adopted_clears = bool(adopted) and (
        not unprocessed
        or max(r.recommended_at for r in adopted) >= max(r.recommended_at for r in unprocessed)
    )

    windowed = [
        r
        for r in unprocessed
        if is_within_window(age_days(r.recommended_at, now), params.window_days)
    ]
    windowed.sort(key=lambda r: (r.recommended_at, r.id))

    points = 0.0
    coefficient = 0.0
    code: str | None = None
    reason: str | None = None
    age: float | None = None
    applied_record_id: str | None = None
    if windowed and not adopted_clears:
        newest = windowed[-1]
        age = age_days(newest.recommended_at, now)
        coefficient = window_coefficient(age, params.window_days)
        points = -window_points(age, params)
        if points < 0:
            code = PENALTY_CODE
            reason = format_penalty_reason(age)
            applied_record_id = newest.id

    return PenaltyAssessment(
        candidate_id=candidate_id,
        points=points,
        coefficient=coefficient,
        code=code,
        reason=reason,
        age_days=age,
        applied_record_id=applied_record_id,
        matched_record_ids=tuple(sorted(r.id for r in windowed)),
        deferral_count=deferral_count,
        excluded_from_top_n=deferral_count >= params.deferral_limit,
    )