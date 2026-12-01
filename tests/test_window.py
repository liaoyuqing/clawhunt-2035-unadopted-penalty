"""AC1 的时间窗与阶跃衰减：边界值逐个钉死。"""

from datetime import timedelta

from match_penalty import age_days, format_penalty_reason, is_within_window, window_coefficient, window_points
from support import NOW, make_params, days_ago


def test_age_days_exact() -> None:
    assert age_days(days_ago(12), NOW) == 12.0


def test_age_days_zero_for_just_recommended() -> None:
    assert age_days(NOW, NOW) == 0.0


def test_age_days_negative_for_future_record() -> None:
    assert age_days(NOW + timedelta(days=1), NOW) == -1.0


def test_window_inside_at_29_days() -> None:
    assert is_within_window(29.0, 30) is True


def test_window_inside_just_before_30_days() -> None:
    assert is_within_window(30 - 1 / 86400, 30) is True


def test_window_outside_at_exactly_30_days() -> None:
    assert is_within_window(30.0, 30) is False


def test_window_outside_at_31_days() -> None:
    assert is_within_window(31.0, 30) is False


def test_window_outside_for_future_record() -> None:
    assert is_within_window(-0.5, 30) is False


def test_coefficient_is_step_decay() -> None:
    assert window_coefficient(0.0, 30) == 1.0
    assert window_coefficient(29.9, 30) == 1.0
    assert window_coefficient(30.0, 30) == 0.0
    assert window_coefficient(45.0, 30) == 0.0


def test_window_points_follow_params() -> None:
    assert window_points(12, make_params()) == 15.0
    assert window_points(12, make_params(penalty_points=20)) == 20.0
    assert window_points(31, make_params()) == 0.0


def test_reason_text_for_whole_days() -> None:
    assert format_penalty_reason(12.0) == "12 天前已推荐，未处理"
    assert format_penalty_reason(12.9) == "12 天前已推荐，未处理"
    assert format_penalty_reason(0.5) == "今日已推荐，未处理"