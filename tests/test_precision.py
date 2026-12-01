"""十进制精确性：扣分、累加、排序比较、窗口边界都不允许二进制浮点误差。

这些用例锁的是 precheck 的 safety 缺陷：86.0-15.0 这类运算若走 float，
批量累加与同分排序会在 71.0 / 70.99999999999999 之间抖动。
"""

from decimal import Decimal

from match_penalty import (
    MICROS_PER_DAY,
    Candidate,
    age_microseconds,
    assess_candidate,
    evaluate_match,
    is_within_window,
    is_within_window_micros,
    to_points,
    window_points,
)
from support import NOW, days_ago, make_params, make_record, make_requirement, make_weight_version


def test_points_quantised_to_one_tenth() -> None:
    assert to_points(86.0) == Decimal("86.0")
    assert to_points(Decimal("15.04")) == Decimal("15.0")
    assert to_points("15.05") == Decimal("15.1")  # ROUND_HALF_UP
    assert isinstance(to_points(15), Decimal)


def test_penalty_subtraction_exact_and_float_control_drifts() -> None:
    # 86.0 - 15.0 在 Decimal 下精确等于 71.0，仍落在 0.1 网格上
    points = window_points(12, make_params())
    assert isinstance(points, Decimal)
    assert to_points(86.0) - points == Decimal("71.0")
    # 反向对照：同类累加用 float 会漂到 70.99999999999999（101 次 0.7 加 0.3）
    float_total = 0.7 * 101 + 0.3
    assert repr(float_total) == "70.99999999999999"
    decimal_total = sum((Decimal("0.7") for _ in range(101)), Decimal("0")) + Decimal("0.3")
    assert decimal_total == Decimal("71.0")


def test_hundred_penalties_accumulate_exactly() -> None:
    params = make_params()
    total = sum((-window_points(12, params) for _ in range(100)), Decimal("0"))
    assert total == Decimal("-1500.0")
    assert str(total) == "-1500.0"


def test_final_scores_stay_on_tenth_grid() -> None:
    candidates = [
        Candidate(id="cand-01", name="虚构企业-01", base_score=Decimal("70.9")),
        Candidate(id="cand-02", name="虚构企业-02", base_score=Decimal("70.8")),
    ]
    records = [make_record("rec-01", "cand-01", 12, "deferred")]
    result = evaluate_match(make_requirement(), candidates, records, make_weight_version(), NOW, top_n=2)
    scores = {item.candidate_id: item.final_score for item in result.top}
    assert scores["cand-01"] == Decimal("55.9")
    assert str(scores["cand-01"]) == "55.9"
    assert isinstance(scores["cand-02"], Decimal)
    for item in result.top:
        assert item.final_score == item.final_score.quantize(Decimal("0.1"))


def test_tie_order_is_stable_across_runs() -> None:
    candidates = [
        Candidate(id="cand-b", name="虚构企业-b", base_score=95.0),
        Candidate(id="cand-a", name="虚构企业-a", base_score=95.0),
        Candidate(id="cand-c", name="虚构企业-c", base_score=95.0),
    ]
    records = [
        make_record("rec-a", "cand-a", 12, "deferred"),
        make_record("rec-b", "cand-b", 12, "deferred"),
        make_record("rec-c", "cand-c", 12, "deferred"),
    ]
    seen = set()
    for _ in range(20):
        result = evaluate_match(make_requirement(), candidates, records, make_weight_version(), NOW, top_n=3)
        seen.add(tuple(item.candidate_id for item in result.top))
        assert [item.final_score for item in result.top] == [Decimal("80.0")] * 3
    assert seen == {("cand-a", "cand-b", "cand-c")}


def test_window_boundary_is_integer_microseconds() -> None:
    assert age_microseconds(days_ago(30), NOW) == 30 * MICROS_PER_DAY
    assert is_within_window_micros(0, 30) is True
    assert is_within_window_micros(30 * MICROS_PER_DAY - 1, 30) is True
    assert is_within_window_micros(30 * MICROS_PER_DAY, 30) is False
    inside = assess_candidate(
        make_requirement(),
        "cand-01",
        [make_record("rec-in", "cand-01", 30 - 12 / 86400, "open")],
        make_params(),
        NOW,
    )
    outside = assess_candidate(
        make_requirement(),
        "cand-01",
        [make_record("rec-out", "cand-01", 30, "open")],
        make_params(),
        NOW,
    )
    assert inside.points == Decimal("-15.0")
    assert outside.points == Decimal("0.0")
    assert is_within_window(Decimal("29.999988"), 30) is True
    assert is_within_window(Decimal("30.000000"), 30) is False
