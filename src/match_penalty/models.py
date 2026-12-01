"""领域模型：需求、候选、推荐记录与权重版本。

模型全部为不可变数据类（frozen + slots），惩罚计算只读取这些输入，
因此重复计算的结果恒等，天然幂等。

分值（base_score / penalty_points）在内部一律是量化到 0.1 的 Decimal，
float 只允许出现在外部入边界（转成字符串再进 Decimal）和序列化出边界。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum

UTC = timezone.utc

#: 分值统一量化到 0.1；内核一律用 Decimal，float 只在入边界/序列化边界出现
POINTS_QUANTUM = Decimal("0.1")


def to_points(value, field_name: str = "score") -> Decimal:
    """把外部数值收敛成量化到 0.1 的 Decimal，拒绝 NaN/Infinity 与布尔值。"""
    if isinstance(value, bool):
        raise TypeError(f"{field_name} 不接受布尔值")
    if isinstance(value, Decimal):
        number = value
    elif isinstance(value, int):
        number = Decimal(value)
    elif isinstance(value, float):
        # float 先转字符串再进 Decimal，避免二进制尾数被带进内核
        number = Decimal(str(value))
    elif isinstance(value, str):
        number = Decimal(value)
    else:
        raise TypeError(f"{field_name} 必须是数值，收到 {type(value).__name__}")
    if not number.is_finite():
        raise ValueError(f"{field_name} 必须是有限数值")
    return number.quantize(POINTS_QUANTUM, rounding=ROUND_HALF_UP)


def ensure_utc(value: datetime, field_name: str = "datetime") -> datetime:
    """统一成 UTC；naive datetime 直接报错，避免跨时区把窗口边界算错。"""
    if not isinstance(value, datetime):
        raise TypeError(f"{field_name} 必须是 datetime，收到 {type(value).__name__}")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} 必须带时区，建议使用 UTC")
    return value.astimezone(UTC)


class RecommendationStatus(str, Enum):
    """推荐记录状态。"""

    OPEN = "open"          # 已推荐，尚无处理动作
    DEFERRED = "deferred"  # 稍后
    EXPIRED = "expired"    # 已过期
    ADOPTED = "adopted"    # 已采纳
    REJECTED = "rejected"  # 不合适，由硬过滤处理，不在本单范围


#: 既未采纳也未标记不合适 = 未处理
UNPROCESSED_STATUSES = frozenset(
    {RecommendationStatus.OPEN, RecommendationStatus.DEFERRED, RecommendationStatus.EXPIRED}
)


@dataclass(frozen=True, slots=True)
class Requirement:
    """需求；content_updated_at 是需求内容最后一次编辑的时间。"""

    id: str
    title: str
    content_updated_at: datetime

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("Requirement.id 不能为空")
        object.__setattr__(
            self,
            "content_updated_at",
            ensure_utc(self.content_updated_at, "Requirement.content_updated_at"),
        )


@dataclass(frozen=True, slots=True)
class Candidate:
    """候选企业；base_score 是匹配分（Decimal），本单不重算。"""

    id: str
    name: str
    base_score: Decimal
    is_rejected: bool = False

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("Candidate.id 不能为空")
        object.__setattr__(
            self,
            "base_score",
            to_points(self.base_score, "Candidate.base_score"),
        )


@dataclass(frozen=True, slots=True)
class RecommendationRecord:
    """一条推荐记录；事件日志只追加，不在打分时改写。"""

    id: str
    requirement_id: str
    candidate_id: str
    recommended_at: datetime
    status: RecommendationStatus

    def __post_init__(self) -> None:
        for name in ("id", "requirement_id", "candidate_id"):
            if not getattr(self, name):
                raise ValueError(f"RecommendationRecord.{name} 不能为空")
        object.__setattr__(
            self,
            "recommended_at",
            ensure_utc(self.recommended_at, "RecommendationRecord.recommended_at"),
        )
        if not isinstance(self.status, RecommendationStatus):
            object.__setattr__(self, "status", RecommendationStatus(self.status))


@dataclass(frozen=True, slots=True)
class PenaltyParams:
    """惩罚参数；生产环境由生效的权重版本给出，代码里不写死。"""

    penalty_points: Decimal = Decimal("15.0")
    window_days: int = 30
    deferral_limit: int = 2
    top_n: int = 5

    def __post_init__(self) -> None:
        points = to_points(self.penalty_points, "PenaltyParams.penalty_points")
        if points <= 0:
            raise ValueError("PenaltyParams.penalty_points 必须是正数")
        if int(self.window_days) < 1:
            raise ValueError("PenaltyParams.window_days 必须 >= 1")
        if int(self.deferral_limit) < 1:
            raise ValueError("PenaltyParams.deferral_limit 必须 >= 1")
        if int(self.top_n) < 1:
            raise ValueError("PenaltyParams.top_n 必须 >= 1")
        object.__setattr__(self, "penalty_points", points)
        object.__setattr__(self, "window_days", int(self.window_days))
        object.__setattr__(self, "deferral_limit", int(self.deferral_limit))
        object.__setattr__(self, "top_n", int(self.top_n))

    def as_dict(self) -> dict:
        """序列化边界：分值转回可读的 float，内部计算不经过 float。"""
        return {
            "penalty_points": float(self.penalty_points),
            "window_days": self.window_days,
            "deferral_limit": self.deferral_limit,
            "top_n": self.top_n,
        }


@dataclass(frozen=True, slots=True)
class WeightVersion:
    """权重版本；只有 status=published 且落在生效区间内的版本可用。"""

    id: str
    version_no: int
    status: str
    effective_from: datetime
    effective_to: datetime | None
    params: PenaltyParams

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("WeightVersion.id 不能为空")
        if self.status not in {"draft", "published", "archived"}:
            raise ValueError("WeightVersion.status 只能是 draft/published/archived")
        object.__setattr__(
            self, "effective_from", ensure_utc(self.effective_from, "WeightVersion.effective_from")
        )
        if self.effective_to is not None:
            end = ensure_utc(self.effective_to, "WeightVersion.effective_to")
            if end <= self.effective_from:
                raise ValueError("WeightVersion.effective_to 必须晚于 effective_from")
            object.__setattr__(self, "effective_to", end)

    def covers(self, at: datetime) -> bool:
        at = ensure_utc(at, "at")
        if self.status != "published":
            return False
        if at < self.effective_from:
            return False
        return self.effective_to is None or at < self.effective_to
