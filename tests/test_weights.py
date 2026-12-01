"""权重版本解析：只认生效、已发布的那一版。"""

from datetime import datetime, timedelta

import pytest

from match_penalty import NoEffectiveWeightVersion, evaluate_match, params_at, resolve_weight_version
from support import NOW, UTC, make_candidate, make_params, make_record, make_requirement, make_weight_version


def _version(
    vid: str,
    no: int,
    start: datetime,
    end: datetime | None = None,
    params=None,
    status: str = "published",
):
    return make_weight_version(
        id=vid,
        version_no=no,
        status=status,
        effective_from=start,
        effective_to=end,
        params=params if params is not None else make_params(),
    )


def test_resolve_picks_latest_effective() -> None:
    old = _version("wv-old", 3, datetime(2026, 8, 1, tzinfo=UTC), datetime(2026, 11, 1, tzinfo=UTC))
    new = _version("wv-new", 4, datetime(2026, 11, 1, tzinfo=UTC), params=make_params(penalty_points=15))
    assert resolve_weight_version([old, new], NOW).id == "wv-new"


def test_resolve_ignores_draft_and_archived() -> None:
    draft = _version("wv-draft", 9, datetime(2026, 8, 1, tzinfo=UTC), params=make_params(penalty_points=99), status="draft")
    archived = _version("wv-arch", 9, datetime(2026, 8, 1, tzinfo=UTC), params=make_params(penalty_points=88), status="archived")
    published = _version("wv-pub", 2, datetime(2026, 8, 1, tzinfo=UTC))
    assert resolve_weight_version([draft, archived, published], NOW).id == "wv-pub"


def test_resolve_ignores_expired_version() -> None:
    expired = _version("wv-exp", 1, datetime(2026, 8, 1, tzinfo=UTC), datetime(2026, 11, 1, tzinfo=UTC))
    with pytest.raises(NoEffectiveWeightVersion):
        resolve_weight_version([expired], NOW)


def test_effective_to_boundary_is_exclusive() -> None:
    boundary = datetime(2026, 11, 1, tzinfo=UTC)
    version = _version("wv-b", 1, datetime(2026, 10, 1, tzinfo=UTC), boundary)
    with pytest.raises(NoEffectiveWeightVersion):
        resolve_weight_version([version], boundary)


def test_no_effective_version_raises() -> None:
    with pytest.raises(NoEffectiveWeightVersion):
        resolve_weight_version([], NOW)


def test_params_at_returns_effective_params() -> None:
    version = _version("wv-x", 5, datetime(2026, 8, 1, tzinfo=UTC), params=make_params(window_days=14))
    assert params_at([version], NOW).window_days == 14


def test_deduction_follows_effective_weight_version() -> None:
    standard = make_params(penalty_points=15.0)
    strict = make_params(penalty_points=20.0)
    candidates = [make_candidate("cand-01", 86.0)]
    records = [make_record("rec-01", "cand-01", 12, "deferred")]
    normal = evaluate_match(
        make_requirement(), candidates, records, make_weight_version(params=standard), NOW
    )
    heavier = evaluate_match(
        make_requirement(),
        candidates,
        records,
        make_weight_version(id="wv-2026-12", version_no=8, params=strict),
        NOW,
    )
    assert normal.top[0].final_score == 71.0
    assert heavier.top[0].final_score == 66.0
    assert heavier.top[0].penalty_points == -20.0