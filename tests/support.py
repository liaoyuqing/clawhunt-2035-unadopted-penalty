"""测试公共构造器：固定时钟与纯虚构数据。"""

from datetime import datetime, timedelta, timezone

from match_penalty import (
    Candidate,
    PenaltyParams,
    RecommendationRecord,
    Requirement,
    WeightVersion,
)

UTC = timezone.utc
NOW = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)
BASELINE = datetime(2026, 10, 1, 0, 0, tzinfo=UTC)
REQ_ID = "req-1001"


def days_ago(days: float, now: datetime = NOW) -> datetime:
    return now - timedelta(days=days)


def make_params(**overrides) -> PenaltyParams:
    values = {"penalty_points": 15.0, "window_days": 30, "deferral_limit": 2, "top_n": 3}
    values.update(overrides)
    return PenaltyParams(**values)


def make_weight_version(params: PenaltyParams | None = None, **overrides) -> WeightVersion:
    values = {
        "id": "wv-2026-11",
        "version_no": 7,
        "status": "published",
        "effective_from": datetime(2026, 11, 1, 0, 0, tzinfo=UTC),
        "effective_to": None,
        "params": params if params is not None else make_params(),
    }
    values.update(overrides)
    return WeightVersion(**values)


def make_requirement(**overrides) -> Requirement:
    values = {
        "id": REQ_ID,
        "title": "虚构的会员企业供应链对接需求",
        "content_updated_at": BASELINE,
    }
    values.update(overrides)
    return Requirement(**values)


def make_candidate(cid: str, base_score: float, rejected: bool = False) -> Candidate:
    return Candidate(id=cid, name=f"虚构企业-{cid}", base_score=base_score, is_rejected=rejected)


def make_record(
    rid: str,
    cid: str,
    age: float,
    status: str,
    requirement_id: str = REQ_ID,
    now: datetime = NOW,
) -> RecommendationRecord:
    return RecommendationRecord(
        id=rid,
        requirement_id=requirement_id,
        candidate_id=cid,
        recommended_at=days_ago(age, now),
        status=status,
    )


def scenario_candidates() -> list[Candidate]:
    """7 个候选：1 个被标记不合适（硬过滤）。"""
    return [
        make_candidate("cand-01", 86.0),
        make_candidate("cand-02", 90.0),
        make_candidate("cand-03", 84.0),
        make_candidate("cand-04", 80.0),
        make_candidate("cand-05", 78.0),
        make_candidate("cand-06", 76.0, rejected=True),
        make_candidate("cand-07", 88.0),
    ]


def scenario_records() -> list[RecommendationRecord]:
    """8 条推荐记录，覆盖已采纳、窗口外、窗口内多次推荐、累计稍后。"""
    return [
        make_record("rec-01", "cand-01", 12, "deferred"),
        make_record("rec-02", "cand-02", 1, "open"),
        make_record("rec-03", "cand-03", 46, "deferred"),
        make_record("rec-04", "cand-03", 5, "deferred"),
        make_record("rec-05", "cand-04", 3, "adopted"),
        make_record("rec-06", "cand-05", 45, "open"),
        make_record("rec-07", "cand-07", 10, "deferred"),
        make_record("rec-08", "cand-07", 2, "expired"),
    ]