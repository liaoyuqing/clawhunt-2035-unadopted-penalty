"""把惩罚评估与基础分合成最终排序结果（前 N 名、排除集合、扣分原因）。

分值与扣分全部用 Decimal（量化到 0.1）计算，只有 payload() 这个序列化边界
才转成 float，因此同分排序不会因为二进制误差而抖动。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Sequence

from .models import Candidate, RecommendationRecord, Requirement, WeightVersion, to_points
from .penalties import EXCLUSION_CODE, assess_candidate


@dataclass(frozen=True, slots=True)
class ScoredCandidate:
    """单个候选的最终分数与扣分明细（Decimal 内核）。"""

    candidate_id: str
    candidate_name: str
    base_score: Decimal
    penalty_points: Decimal
    final_score: Decimal
    penalties: tuple[dict, ...]
    deferral_count: int
    excluded: bool
    exclusion: dict | None

    def payload(self) -> dict:
        """序列化边界：Decimal -> float，避免 JSON 里出现不可读的字符串数字。"""
        return {
            "candidate_id": self.candidate_id,
            "candidate_name": self.candidate_name,
            "base_score": float(self.base_score),
            "penalty_points": float(self.penalty_points),
            "final_score": float(self.final_score),
            "penalties": list(self.penalties),
            "deferral_count": self.deferral_count,
            "excluded_from_top_n": self.excluded,
            "exclusion": self.exclusion,
        }


@dataclass(frozen=True, slots=True)
class MatchResult:
    """一次匹配打分的结果快照；同输入重算结果恒等（幂等）。"""

    requirement_id: str
    computed_at: datetime
    weight_version_id: str
    weight_version_no: int
    params: dict
    top_n: int
    top: tuple[ScoredCandidate, ...]
    excluded: tuple[ScoredCandidate, ...]
    filtered: tuple[dict, ...]

    def payload(self) -> dict:
        return {
            "requirement_id": self.requirement_id,
            "computed_at": self.computed_at.isoformat(),
            "weight_version": {
                "id": self.weight_version_id,
                "version_no": self.weight_version_no,
                "params": dict(self.params),
            },
            "top_n": self.top_n,
            "top": [c.payload() for c in self.top],
            "excluded": [c.payload() for c in self.excluded],
            "filtered": [dict(item) for item in self.filtered],
        }


def _sort_key(item: ScoredCandidate) -> tuple[Decimal, str]:
    # 分数降序，同分按 candidate_id 升序；Decimal 比较不会出现 71.0 与 70.99999999999999 抖动
    return (-item.final_score, item.candidate_id)


def evaluate_match(
    requirement: Requirement,
    candidates: Sequence[Candidate],
    records: Sequence[RecommendationRecord],
    weight_version: WeightVersion,
    now: datetime,
    top_n: int | None = None,
) -> MatchResult:
    """计算本轮匹配：扣分、累计稍后排除、排序并截取前 N 名。"""
    params = weight_version.params
    n = params.top_n if top_n is None else int(top_n)
    if n < 1:
        raise ValueError("top_n 必须 >= 1")

    scored: list[ScoredCandidate] = []
    filtered: list[dict] = []
    for candidate in candidates:
        if candidate.is_rejected:
            # 不合适走硬过滤，本单范围外，仅保留桩位
            filtered.append(
                {
                    "candidate_id": candidate.id,
                    "reason": "REJECTED_HARD_FILTER",
                    "note": "标记不合适的候选由硬过滤处理，不在本单惩罚范围",
                }
            )
            continue
        assessment = assess_candidate(requirement, candidate.id, records, params, now)
        final_score = to_points(candidate.base_score + assessment.points, "final_score")
        exclusion = None
        if assessment.excluded_from_top_n:
            exclusion = {
                "code": EXCLUSION_CODE,
                "deferral_count": assessment.deferral_count,
                "limit": params.deferral_limit,
                "reason": f"已累计 {assessment.deferral_count} 次「稍后」，本轮不进入前 {n} 名",
            }
        scored.append(
            ScoredCandidate(
                candidate_id=candidate.id,
                candidate_name=candidate.name,
                base_score=candidate.base_score,
                penalty_points=assessment.points,
                final_score=final_score,
                penalties=tuple(assessment.penalty_entries(weight_version.id)),
                deferral_count=assessment.deferral_count,
                excluded=assessment.excluded_from_top_n,
                exclusion=exclusion,
            )
        )

    eligible = sorted([s for s in scored if not s.excluded], key=_sort_key)
    blocked = sorted([s for s in scored if s.excluded], key=_sort_key)
    return MatchResult(
        requirement_id=requirement.id,
        computed_at=now,
        weight_version_id=weight_version.id,
        weight_version_no=weight_version.version_no,
        params=params.as_dict(),
        top_n=n,
        top=tuple(eligible[:n]),
        excluded=tuple(blocked),
        filtered=tuple(filtered),
    )
