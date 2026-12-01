"""模型校验：时间必须带时区，参数必须为正。"""

from datetime import datetime

import pytest

from match_penalty import Candidate, PenaltyParams, RecommendationRecord, Requirement, WeightVersion
from support import BASELINE


def test_naive_datetime_is_rejected() -> None:
    with pytest.raises(ValueError):
        Requirement(id="req-1", title="x", content_updated_at=datetime(2026, 11, 1))


def test_record_coerces_status_string() -> None:
    record = RecommendationRecord(
        id="rec-1",
        requirement_id="req-1",
        candidate_id="cand-1",
        recommended_at=BASELINE,
        status="deferred",
    )
    assert record.status.value == "deferred"


def test_penalty_params_reject_non_positive_points() -> None:
    with pytest.raises(ValueError):
        PenaltyParams(penalty_points=0)


def test_penalty_params_reject_zero_window() -> None:
    with pytest.raises(ValueError):
        PenaltyParams(window_days=0)


def test_candidate_rejects_non_finite_score() -> None:
    with pytest.raises(ValueError):
        Candidate(id="cand-1", name="x", base_score=float("nan"))


def test_weight_version_rejects_inverted_interval() -> None:
    with pytest.raises(ValueError):
        WeightVersion(
            id="wv-1",
            version_no=1,
            status="published",
            effective_from=BASELINE,
            effective_to=BASELINE,
            params=PenaltyParams(),
        )