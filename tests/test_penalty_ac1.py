"""AC1：30 天内已推荐且未处理的候选扣 15 分（参数来自生效权重版本）。"""

import pytest

from match_penalty import assess_candidate, window_points
from support import NOW, make_params, make_record, make_requirement


def test_ac1_deferred_12_days_deducts_15() -> None:
    assessment = assess_candidate(
        make_requirement(),
        "cand-01",
        [make_record("rec-01", "cand-01", 12, "deferred")],
        make_params(),
        NOW,
    )
    assert assessment.applied is True
    assert assessment.points == -15.0
    assert assessment.coefficient == 1.0
    assert assessment.code == "RECENT_UNPROCESSED_RECOMMENDATION"
    assert assessment.reason == "12 天前已推荐，未处理"
    assert assessment.applied_record_id == "rec-01"


def test_ac1_open_record_deducts_15() -> None:
    assessment = assess_candidate(
        make_requirement(),
        "cand-01",
        [make_record("rec-01", "cand-01", 1, "open")],
        make_params(),
        NOW,
    )
    assert assessment.points == -15.0
    assert assessment.reason == "1 天前已推荐，未处理"


def test_ac1_expired_record_29_days_deducts_15() -> None:
    assessment = assess_candidate(
        make_requirement(),
        "cand-01",
        [make_record("rec-01", "cand-01", 29, "expired")],
        make_params(),
        NOW,
    )
    assert assessment.points == -15.0


def test_ac1_just_recommended_deducts_15() -> None:
    assessment = assess_candidate(
        make_requirement(),
        "cand-01",
        [make_record("rec-01", "cand-01", 0, "open")],
        make_params(),
        NOW,
    )
    assert assessment.points == -15.0
    assert assessment.reason == "今日已推荐，未处理"


def test_ac1_outside_window_deducts_nothing() -> None:
    assessment = assess_candidate(
        make_requirement(),
        "cand-01",
        [make_record("rec-01", "cand-01", 45, "deferred")],
        make_params(),
        NOW,
    )
    assert assessment.applied is False
    assert assessment.points == 0.0
    assert assessment.code is None
    assert assessment.reason is None


def test_ac1_exactly_30_days_deducts_nothing() -> None:
    assessment = assess_candidate(
        make_requirement(),
        "cand-01",
        [make_record("rec-01", "cand-01", 30, "deferred")],
        make_params(),
        NOW,
    )
    assert assessment.points == 0.0


def test_ac1_adopted_record_not_penalized() -> None:
    assessment = assess_candidate(
        make_requirement(),
        "cand-01",
        [make_record("rec-01", "cand-01", 3, "adopted")],
        make_params(),
        NOW,
    )
    assert assessment.points == 0.0
    assert assessment.deferral_count == 0


def test_ac1_adopted_after_deferral_clears_penalty() -> None:
    assessment = assess_candidate(
        make_requirement(),
        "cand-01",
        [
            make_record("rec-01", "cand-01", 10, "deferred"),
            make_record("rec-02", "cand-01", 2, "adopted"),
        ],
        make_params(),
        NOW,
    )
    assert assessment.points == 0.0


def test_ac1_two_recommendations_in_window_penalized_once() -> None:
    assessment = assess_candidate(
        make_requirement(),
        "cand-07",
        [
            make_record("rec-10", "cand-07", 10, "deferred"),
            make_record("rec-02", "cand-07", 2, "expired"),
        ],
        make_params(),
        NOW,
    )
    # 窗口内两次推荐只扣一次，不是 -30；扣分挂在最近那条记录上
    assert assessment.points == -15.0
    assert assessment.matched_record_ids == ("rec-02", "rec-10")
    assert assessment.applied_record_id == "rec-02"
    assert assessment.reason == "2 天前已推荐，未处理"


def test_ac1_records_of_other_candidates_ignored() -> None:
    assessment = assess_candidate(
        make_requirement(),
        "cand-01",
        [make_record("rec-01", "cand-02", 5, "deferred")],
        make_params(),
        NOW,
    )
    assert assessment.points == 0.0


def test_ac1_records_of_other_requirements_ignored() -> None:
    assessment = assess_candidate(
        make_requirement(),
        "cand-01",
        [make_record("rec-01", "cand-01", 5, "deferred", requirement_id="req-9999")],
        make_params(),
        NOW,
    )
    assert assessment.points == 0.0


def test_ac1_deduction_follows_weight_version_params() -> None:
    params = make_params(penalty_points=20)
    assessment = assess_candidate(
        make_requirement(),
        "cand-01",
        [make_record("rec-01", "cand-01", 12, "deferred")],
        params,
        NOW,
    )
    assert assessment.points == -20.0
    assert window_points(12, params) == 20.0