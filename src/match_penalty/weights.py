"""解析在给定时刻生效的权重版本。"""

from __future__ import annotations

from datetime import datetime
from typing import Sequence

from .models import PenaltyParams, WeightVersion, ensure_utc


class NoEffectiveWeightVersion(LookupError):
    """给定时刻没有生效的权重版本。"""


def resolve_weight_version(versions: Sequence[WeightVersion], at: datetime) -> WeightVersion:
    """取 at 时刻生效的版本：published、区间覆盖 at，取生效时间最晚的（同时间取版本号大的）。"""
    at = ensure_utc(at, "at")
    usable = [v for v in versions if v.covers(at)]
    if not usable:
        raise NoEffectiveWeightVersion(f"{at.isoformat()} 没有生效的权重版本")
    return max(usable, key=lambda v: (v.effective_from, v.version_no))


def params_at(versions: Sequence[WeightVersion], at: datetime) -> PenaltyParams:
    """直接取参数，供接口展示当前扣分规则。"""
    return resolve_weight_version(versions, at).params