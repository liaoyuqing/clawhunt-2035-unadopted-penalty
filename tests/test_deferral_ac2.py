"""AC2：同一候选累计 2 次「稍后」后不再进入前 N 名。"""

from match_penalty import assess_candidate, evaluate_match
from support import NOW, make_params, make_record, make_requirement, make_weight_version, scenario_candidates, scenario_records


def test_ac2_single_deferral_not_excluded() -> None:
    assessment = assess_candidate(
        make_requirement(),
        "cand-01",
        [make_record("rec-01", "cand-01", 3, "deferred")],
        make_params(),
        NOW,
    )
    assert assessment.deferral_count == 1
    assert assessment.excluded_from_top_n is False


def test_ac2_two_deferrals_excluded() -> None:
    assessment = assess_candidate(
        make_requirement(),
        "cand-03",
        [
            make_record("rec-01", "cand-03", 20, "deferred"),
            make_record("rec-02", "cand-03", 3, "deferred"),
        ],
        make_params(),
        NOW,
    )
    assert assessment.deferral_count == 2
    assert assessment.excluded_from_top_n is True


def test_ac2_three_deferrals_excluded() -> None:
    assessment = assess_candidate(
        make_requirement(),
        "cand-03",
        [
            make_record("rec-01", "cand-03", 20, "deferred"),
            make_record("rec-02", "cand-03", 9, "deferred"),
            make_record("rec-03", "cand-03", 2, "deferred"),
        ],
        make_params(),
        NOW,
    )
    assert assessment.deferral_count == 3
    assert assessment.excluded_from_top_n is True


def test_ac2_deferrals_accumulate_beyond_window() -> None:
    assessment = assess_candidate(
        make_requirement(),
        "cand-03",
        [
            make_record("rec-01", "cand-03", 40, "deferred"),
            make_record("rec-02", "cand-03", 5, "deferred"),
        ],
        make_params(),
        NOW,
    )
    # 累计稍后不看 30 天窗口：窗口外那次同样计入
    assert assessment.deferral_count == 2
    assert assessment.excluded_from_top_n is True
    # 扣分只认窗口内那一次
    assert assessment.points == -15.0
    assert assessment.applied_record_id == "rec-02"


def test_ac2_adopted_record_not_counted_as_deferral() -> None:
    assessment = assess_candidate(
        make_requirement(),
        "cand-01",
        [
            make_record("rec-01", "cand-01", 10, "deferred"),
            make_record("rec-02", "cand-01", 5, "adopted"),
        ],
        make_params(),
        NOW,
    )
    assert assessment.deferral_count == 1
    assert assessment.excluded_from_top_n is False


def test_ac2_excluded_candidate_kept_out_of_top_n() -> None:
    result = evaluate_match(
        make_requirement(),
        scenario_candidates(),
        scenario_records(),
        make_weight_version(),
        NOW,
        top_n=3,
    )
    top_ids = [item.candidate_id for item in result.top]
    assert "cand-03" not in top_ids
    assert [item.candidate_id for item in result.excluded] == ["cand-03"]
    assert result.excluded[0].exclusion is not None
    assert result.excluded[0].exclusion["deferral_count"] == 2
    assert result.excluded[0].exclusion["limit"] == 2
    assert "不进入前 3 名" in result.excluded[0].exclusion["reason"]


def test_ac2_excluded_candidate_still_reports_penalty() -> None:
    result = evaluate_match(
        make_requirement(),
        scenario_candidates(),
        scenario_records(),
        make_weight_version(),
        NOW,
        top_n=3,
    )
    excluded = result.excluded[0]
    assert excluded.penalty_points == -15.0
    assert excluded.final_score == 69.0