"""幂等：同输入重复计算，结果逐字节一致，且不写回任何状态。"""

import json

from match_penalty import evaluate_match
from support import NOW, make_requirement, make_weight_version, scenario_candidates, scenario_records


def _run():
    return evaluate_match(
        make_requirement(),
        scenario_candidates(),
        scenario_records(),
        make_weight_version(),
        NOW,
        top_n=3,
    )


def test_repeated_scoring_is_identical() -> None:
    payloads = [
        json.dumps(_run().payload(), ensure_ascii=False, sort_keys=True)
        for _ in range(3)
    ]
    assert payloads[0] == payloads[1] == payloads[2]


def test_repeated_scoring_does_not_stack_penalty() -> None:
    for _ in range(3):
        result = _run()
        scored = {item.candidate_id: item for item in list(result.top) + list(result.excluded)}
        assert scored["cand-02"].penalty_points == -15.0
        assert sum(entry["points"] for entry in scored["cand-02"].penalties) == -15.0


def test_repeated_scoring_keeps_candidate_out_of_top_n() -> None:
    for _ in range(3):
        result = _run()
        assert "cand-03" not in [item.candidate_id for item in result.top]


def test_inputs_are_not_mutated() -> None:
    records = list(scenario_records())
    snapshot = [(item.id, item.status, item.recommended_at) for item in records]
    evaluate_match(
        make_requirement(),
        scenario_candidates(),
        records,
        make_weight_version(),
        NOW,
        top_n=3,
    )
    assert [(item.id, item.status, item.recommended_at) for item in records] == snapshot
    assert len(records) == 8


def test_penalty_entries_count_matches_expectation() -> None:
    # top_n 放大到 6，让 6 个未硬过滤的候选都进入结果集，便于核对条数
    result = evaluate_match(
        make_requirement(),
        scenario_candidates(),
        scenario_records(),
        make_weight_version(),
        NOW,
        top_n=6,
    )
    all_scored = list(result.top) + list(result.excluded)
    assert len(all_scored) == 6
    entries = [entry for item in all_scored for entry in item.penalties]
    # cand-01/02/03/07 各一条；cand-07 窗口内两次推荐也只产生一条
    assert len(entries) == 4
    assert sum(entry["points"] for entry in entries) == -60.0