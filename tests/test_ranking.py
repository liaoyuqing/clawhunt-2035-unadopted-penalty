"""排序、前 N 名截取与 match.penalties 输出。"""

from match_penalty import evaluate_match
from support import NOW, make_candidate, make_requirement, make_weight_version, scenario_candidates, scenario_records


def test_penalty_changes_ranking_order() -> None:
    result = evaluate_match(
        make_requirement(),
        scenario_candidates(),
        scenario_records(),
        make_weight_version(),
        NOW,
        top_n=3,
    )
    assert [item.candidate_id for item in result.top] == ["cand-04", "cand-05", "cand-02"]
    # 无惩罚时 cand-02（90 分）本应排第一，扣 15 分后跌到第三
    best_by_base = max(
        (item for item in scenario_candidates() if not item.is_rejected),
        key=lambda item: item.base_score,
    )
    assert best_by_base.id == "cand-02"
    assert result.top[2].final_score == 75.0


def test_top_n_cut_matches_requested_size() -> None:
    result = evaluate_match(
        make_requirement(),
        scenario_candidates(),
        scenario_records(),
        make_weight_version(),
        NOW,
        top_n=2,
    )
    assert result.top_n == 2
    assert len(result.top) == 2
    assert [item.candidate_id for item in result.top] == ["cand-04", "cand-05"]


def test_tie_break_is_deterministic_by_candidate_id() -> None:
    candidates = [make_candidate("cand-b", 70.0), make_candidate("cand-a", 70.0)]
    result = evaluate_match(
        make_requirement(),
        candidates,
        [],
        make_weight_version(),
        NOW,
    )
    assert [item.candidate_id for item in result.top] == ["cand-a", "cand-b"]


def test_rejected_candidate_is_hard_filtered() -> None:
    result = evaluate_match(
        make_requirement(),
        scenario_candidates(),
        scenario_records(),
        make_weight_version(),
        NOW,
    )
    assert [item["candidate_id"] for item in result.filtered] == ["cand-06"]
    assert result.filtered[0]["reason"] == "REJECTED_HARD_FILTER"
    assert "cand-06" not in [item.candidate_id for item in result.top]


def test_payload_carries_match_penalties() -> None:
    payload = evaluate_match(
        make_requirement(),
        scenario_candidates(),
        scenario_records(),
        make_weight_version(),
        NOW,
        top_n=3,
    ).payload()
    top = {item["candidate_id"]: item for item in payload["top"]}
    entry = top["cand-02"]["penalties"][0]
    assert entry["code"] == "RECENT_UNPROCESSED_RECOMMENDATION"
    assert entry["points"] == -15.0
    assert entry["coefficient"] == 1.0
    assert entry["reason"] == "1 天前已推荐，未处理"
    assert entry["applied_record_id"] == "rec-02"
    assert entry["weight_version_id"] == "wv-2026-11"
    assert payload["weight_version"]["params"]["penalty_points"] == 15.0
    assert payload["weight_version"]["params"]["window_days"] == 30


def test_candidate_without_penalty_has_empty_penalties() -> None:
    payload = evaluate_match(
        make_requirement(),
        scenario_candidates(),
        scenario_records(),
        make_weight_version(),
        NOW,
        top_n=3,
    ).payload()
    top = {item["candidate_id"]: item for item in payload["top"]}
    assert top["cand-04"]["penalties"] == []
    assert top["cand-04"]["penalty_points"] == 0.0
    assert top["cand-04"]["final_score"] == 80.0