"""AC3：需求内容被编辑后，扣分与「稍后」累计限制解除。"""

from datetime import datetime

from match_penalty import assess_candidate, evaluate_match
from match_penalty.models import UTC
from support import NOW, make_params, make_record, make_requirement, make_weight_version, scenario_candidates, scenario_records

EDIT_AT = datetime(2026, 11, 19, 12, 0, tzinfo=UTC)


def test_ac3_edit_clears_window_penalty() -> None:
    requirement = make_requirement(content_updated_at=EDIT_AT)
    assessment = assess_candidate(
        requirement,
        "cand-01",
        [make_record("rec-01", "cand-01", 12, "deferred")],
        make_params(),
        NOW,
    )
    assert assessment.points == 0.0
    assert assessment.matched_record_ids == ()
    assert assessment.reason is None


def test_ac3_edit_clears_deferral_count() -> None:
    requirement = make_requirement(content_updated_at=EDIT_AT)
    assessment = assess_candidate(
        requirement,
        "cand-03",
        [
            make_record("rec-01", "cand-03", 20, "deferred"),
            make_record("rec-02", "cand-03", 5, "deferred"),
        ],
        make_params(),
        NOW,
    )
    assert assessment.deferral_count == 0
    assert assessment.excluded_from_top_n is False


def test_ac3_record_after_edit_counts_again() -> None:
    requirement = make_requirement(content_updated_at=EDIT_AT)
    assessment = assess_candidate(
        requirement,
        "cand-01",
        [make_record("rec-01", "cand-01", 0.5, "deferred")],
        make_params(),
        NOW,
    )
    assert assessment.points == -15.0
    assert assessment.applied_record_id == "rec-01"


def test_ac3_edit_resets_full_scenario() -> None:
    before = evaluate_match(
        make_requirement(),
        scenario_candidates(),
        scenario_records(),
        make_weight_version(),
        NOW,
        top_n=6,
    )
    after = evaluate_match(
        make_requirement(content_updated_at=EDIT_AT),
        scenario_candidates(),
        scenario_records(),
        make_weight_version(),
        NOW,
        top_n=6,
    )
    # 编辑前：cand-03 被排除，其余按扣分后排序
    assert [item.candidate_id for item in before.excluded] == ["cand-03"]
    assert [item.candidate_id for item in before.top] == ["cand-04", "cand-05", "cand-02", "cand-07", "cand-01"]
    # 编辑后：所有限制解除，按基础分排序
    assert after.excluded == ()
    assert [item.candidate_id for item in after.top] == [
        "cand-02",
        "cand-07",
        "cand-01",
        "cand-03",
        "cand-04",
        "cand-05",
    ]
    assert all(item.penalty_points == 0.0 for item in after.top)
    assert after.top[0].final_score == 90.0