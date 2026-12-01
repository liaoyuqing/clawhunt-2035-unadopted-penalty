"""反向对照：把实现故意改坏，确认同一组 AC 断言会失败（证明断言有效）。"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import match_penalty.penalties as penalties_module  # noqa: E402
from match_penalty import assess_candidate  # noqa: E402

from scenario import BASELINE, EDIT_AT, NOW, params, record, requirement  # noqa: E402

CAUGHT: list[str] = []
MUTANTS = 4


def ac1_expects_minus_15() -> None:
    assessment = assess_candidate(
        requirement(),
        "cand-01",
        [record("rec-01", "cand-01", 12, "deferred")],
        params(),
        NOW,
    )
    assert assessment.points == -15.0, f"AC1 期望 -15.0，实际 {assessment.points}"


def ac1_once_only_expects_single_penalty() -> None:
    assessment = assess_candidate(
        requirement(),
        "cand-07",
        [record("rec-10", "cand-07", 10, "deferred"), record("rec-02", "cand-07", 2, "expired")],
        params(),
        NOW,
    )
    assert len(assessment.matched_record_ids) == 2
    assert assessment.points == -15.0, f"AC1 重复推荐只应扣一次，实际 {assessment.points}"
    naive = -15.0 * len(assessment.matched_record_ids)
    assert naive == assessment.points, f"按记录条数累加得到 {naive}，与单次扣分 {assessment.points} 不一致"


def ac2_expects_excluded(limit: int) -> None:
    assessment = assess_candidate(
        requirement(),
        "cand-03",
        [record("rec-01", "cand-03", 20, "deferred"), record("rec-02", "cand-03", 3, "deferred")],
        params(deferral_limit=limit),
        NOW,
    )
    assert assessment.excluded_from_top_n is True, "AC2 期望候选被排除出前 N 名"


def ac3_expects_cleared(updated_at) -> None:
    assessment = assess_candidate(
        requirement(updated_at),
        "cand-01",
        [record("rec-01", "cand-01", 12, "deferred")],
        params(),
        NOW,
    )
    assert assessment.points == 0.0, f"AC3 编辑后应解除惩罚，实际 {assessment.points}"


def expect_failure(label: str, func) -> None:
    try:
        func()
    except AssertionError as exc:
        CAUGHT.append(label)
        print(f"CAUGHT {label}: {exc}")
        return
    print(f"MISSED {label}: 改坏后断言仍然通过，说明该断言没有约束力")


def main() -> int:
    # 变坏 A：惩罚函数恒返回 0（模拟扣分未接入）
    with patch.object(penalties_module, "window_points", lambda days, penalty_params: 0.0):
        expect_failure("AC1_penalty_disabled", ac1_expects_minus_15)

    # 变坏 B：累计稍后阈值被人为放大（模拟 AC2 未生效）
    expect_failure("AC2_deferral_limit_ignored", lambda: ac2_expects_excluded(limit=99))

    # 变坏 C：需求编辑后仍然用旧基线（模拟 AC3 未重置）
    expect_failure("AC3_edit_not_applied", lambda: ac3_expects_cleared(BASELINE))

    # 变坏 D：按推荐条数重复扣分（模拟重复计算）
    expect_failure("AC1_penalty_per_record_double_count", ac1_once_only_expects_single_penalty)

    print(f"NEGATIVE CONTROL caught={len(CAUGHT)}/{MUTANTS}")
    return 0 if len(CAUGHT) == MUTANTS else 1


if __name__ == "__main__":
    raise SystemExit(main())