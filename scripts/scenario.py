"""证据脚本与反向对照共用的固定场景：纯虚构数据，固定时钟。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from match_penalty import Candidate, PenaltyParams, RecommendationRecord, Requirement, WeightVersion

UTC = timezone.utc
NOW = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)
BASELINE = datetime(2026, 10, 1, 0, 0, tzinfo=UTC)
EDIT_AT = datetime(2026, 11, 19, 12, 0, tzinfo=UTC)
REQ_ID = "req-1001"


def days_ago(days: float) -> datetime:
    return NOW - timedelta(days=days)


def params(**overrides) -> PenaltyParams:
    values = {"penalty_points": 15.0, "window_days": 30, "deferral_limit": 2, "top_n": 3}
    values.update(overrides)
    return PenaltyParams(**values)


def requirement(updated_at: datetime = BASELINE) -> Requirement:
    return Requirement(
        id=REQ_ID,
        title="虚构的会员企业供应链对接需求",
        content_updated_at=updated_at,
    )


def version(**overrides) -> WeightVersion:
    values = {
        "id": "wv-2026-11",
        "version_no": 7,
        "status": "published",
        "effective_from": datetime(2026, 11, 1, tzinfo=UTC),
        "effective_to": None,
        "params": params(),
    }
    values.update(overrides)
    return WeightVersion(**values)


def record(
    rid: str,
    cid: str,
    age: float,
    status: str,
    requirement_id: str = REQ_ID,
) -> RecommendationRecord:
    return RecommendationRecord(
        id=rid,
        requirement_id=requirement_id,
        candidate_id=cid,
        recommended_at=days_ago(age),
        status=status,
    )


def candidates() -> list[Candidate]:
    return [
        Candidate(id="cand-01", name="虚构企业-01", base_score=86.0),
        Candidate(id="cand-02", name="虚构企业-02", base_score=90.0),
        Candidate(id="cand-03", name="虚构企业-03", base_score=84.0),
        Candidate(id="cand-04", name="虚构企业-04", base_score=80.0),
        Candidate(id="cand-05", name="虚构企业-05", base_score=78.0),
        Candidate(id="cand-06", name="虚构企业-06", base_score=76.0, is_rejected=True),
        Candidate(id="cand-07", name="虚构企业-07", base_score=88.0),
    ]


def records() -> list[RecommendationRecord]:
    return [
        record("rec-01", "cand-01", 12, "deferred"),
        record("rec-02", "cand-02", 1, "open"),
        record("rec-03", "cand-03", 46, "deferred"),
        record("rec-04", "cand-03", 5, "deferred"),
        record("rec-05", "cand-04", 3, "adopted"),
        record("rec-06", "cand-05", 45, "open"),
        record("rec-07", "cand-07", 10, "deferred"),
        record("rec-08", "cand-07", 2, "expired"),
    ]