"""近期已推荐但未采纳的惩罚：时间窗、阶跃衰减、重复推荐只计一次。

两条硬约束：
- 时间窗判定只用整数微秒比较（30 天整算窗口外），不做浮点除法；
- 分值只用 Decimal 运算并量化到 0.1，float 不参与加减与比较。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Sequence

from .models import (
    UNPROCESSED_STATUSES,
    PenaltyParams,
    RecommendationRecord,
    RecommendationStatus,
    Requirement,
    ensure_utc,
    to_points,
)

SECONDS_PER_DAY = 86_400  # 整数秒：窗口判定不做浮点除法
MICROS_PER_SECOND = 1_000_000
MICROS_PER_DAY = SECONDS_PER_DAY * MICROS_PER_SECOND

PENALTY_CODE = "RECENT_UNPROCESSED_RECOMMENDATION"
EXCLUSION_CODE = "DEFERRED_LIMIT_REACHED"


def age_microseconds(recommended_at: datetime, now: datetime) -> int:
    """推荐距现在的整数微秒数；负数表示记录时间在 now 之后（按无效处理）。"""
    delta = ensure_utc(now) - ensure_utc(recommended_at)
    return delta.days * MICROS_PER_DAY + delta.seconds * MICROS_PER_SECOND + delta.microseconds


def age_days(recommended_at: datetime, now: datetime) -> Decimal:
    """推荐距今天数，仅供展示与日志；窗口判定一律走 age_microseconds。"""
    micros = Decimal(age_microseconds(recommended_at, now))
    return (micros / Decimal(MICROS_PER_DAY)).quantize(Decimal("0.000001"))


def _as_days(value) -> Decimal:
    """把外部传入的天数收敛成 Decimal；float 先转字符串，不做浮点比较。"""
    if isinstance(value, bool):
        raise TypeError("days 不接受布尔值")
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(str(value))
    raise TypeError(f"days 必须是数值，收到 {type(value).__name__}")


def is_within_window_micros(age_us: int, window_days: int) -> bool:
    """判定内核：整数微秒 < window_days 天的整数微秒；恰好 30 天整在窗口外。"""
    return 0 <= int(age_us) < int(window_days) * MICROS_PER_DAY


def is_within_window(days, window_days: int) -> bool:
    """按天数判定窗口：0 <= 天数 < window_days，Decimal 比较，绝不经 float。"""
    return Decimal(0) <= _as_days(days) < Decimal(int(window_days))


def window_coefficient(days, window_days: int) -> Decimal:
    """阶跃衰减系数：窗口内 1.0，窗口外 0.0（Decimal，不产生浮点误差）。"""
    return Decimal("1.0") if is_within_window(days, window_days) else Decimal("0.0")


def window_points(days, params: PenaltyParams) -> Decimal:
    """最终扣分 = 衰减系数 x 权重版本里的分值，量化到 0.1。"""
    coefficient = window_coefficient(days, params.window_days)
    return to_points(params.penalty_points * coefficient, "window_points")


def format_penalty_reason(days) -> str:
    """扣分原因文案，例如「12 天前已推荐，未处理」。"""
    whole = int(_as_days(days))
    if whole <= 0:
        return "今日已推荐，未处理"
    return f"{whole} 天前已推荐，未处理"


@dataclass(frozen=True, slots=True)
class PenaltyAssessment:
    """单个候选在单条需求下的惩罚判定结果。"""

    candidate_id: str
    points: Decimal
    coefficient: Decimal
    code: str | None
    reason: str | None
    age_days: Decimal | None
    applied_record_id: str | None
    matched_record_ids: tuple[str, ...]
    deferral_count: int
    excluded_from_top_n: bool

    @property
    def applied(self) -> bool:
        return self.points < 0

    def penalty_entries(self, weight_version_id: str) -> list[dict]:
        """转成 match.penalties 的条目；序列化边界才把 Decimal 转 float。"""
        if not self.applied:
            return []
        return [
            {
                "code": self.code,
                "points": float(self.points),
                "coefficient": float(self.coefficient),
                "age_days": float(self.age_days if self.age_days is not None else Decimal("0.0")),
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

    # 已采纳视为终态：只要采纳发生在最近一条未处理记录之后，就不再扣分
    adopted_clears = bool(adopted) and (
        not unprocessed
        or max(r.recommended_at for r in adopted) >= max(r.recommended_at for r in unprocessed)
    )

    # 窗口判定：整数微秒比较，不经过 float
    windowed = [
        (age_microseconds(r.recommended_at, now), r)
        for r in unprocessed
        if is_within_window_micros(age_microseconds(r.recommended_at, now), params.window_days)
    ]
    windowed.sort(key=lambda pair: (pair[1].recommended_at, pair[1].id))

    points = Decimal("0.0")
    coefficient = Decimal("0.0")
    code: str | None = None
    reason: str | None = None
    age: Decimal | None = None
    applied_record_id: str | None = None
    if windowed and not adopted_clears:
        age_us, newest = windowed[-1]
        # 用未截断的精确天数判定与计分：判窗口和算扣分走同一条 Decimal 路径，
        # 不会因为先量化到 6 位小数而在「30 天差 1 微秒」处翻转结论
        age_exact = Decimal(age_us) / Decimal(MICROS_PER_DAY)
        age = age_exact.quantize(Decimal("0.000001"))
        coefficient = window_coefficient(age_exact, params.window_days)
        points = -to_points(window_points(age_exact, params), "penalty_points")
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
        matched_record_ids=tuple(sorted(pair[1].id for pair in windowed)),
        deferral_count=deferral_count,
        excluded_from_top_n=deferral_count >= params.deferral_limit,
    )
