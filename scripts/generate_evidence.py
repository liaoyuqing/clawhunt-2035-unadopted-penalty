"""生成可复算的惩罚数值表与逐条 AC 机读证据。

产物（全部落在 docs/checks/）：
- penalty-table.csv        候选 -> 命中记录 -> 衰减系数 -> 最终扣分 -> 最终分
- record-table.csv         每条推荐记录 -> 天数 -> 是否窗口内 -> 是否计稍后
- boundary-table.csv       时间窗边界（0 / 29.999988 / 30 / 31 / 45 天）
- weight-version-table.csv 权重版本解析过程
- scenario-before-edit.json / scenario-after-edit.json  完整打分快照
- ac-evidence.log          AC编号|状态项|期望值|实测值|证据文件

任何一行期望值与实测值不一致即退出码 1。
"""

from __future__ import annotations

import csv
import json
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from match_penalty import (  # noqa: E402
    RecommendationStatus,
    age_days,
    assess_candidate,
    evaluate_match,
    is_within_window,
    resolve_weight_version,
    window_coefficient,
    window_points,
)

from scenario import (  # noqa: E402
    BASELINE,
    EDIT_AT,
    NOW,
    candidates,
    params,
    record,
    records,
    requirement,
    version,
)

CHECKS = ROOT / "docs" / "checks"
CHECKS.mkdir(parents=True, exist_ok=True)

lines: list[str] = []


def check(ac: str, item: str, expected, actual, evidence: str) -> None:
    expected_text = str(expected)
    actual_text = str(actual)
    verdict = "PASS" if expected_text == actual_text else "FAIL"
    lines.append(f"{ac}|{item}|{expected_text}|{actual_text}|{evidence}")
    print(f"{verdict} {ac} {item}: expected={expected_text} actual={actual_text}")


def write_csv(name: str, header: list[str], rows: list[list]) -> str:
    path = CHECKS / name
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)
    return f"docs/checks/{name}"


VERSIONS = [
    version(
        id="wv-2026-08",
        version_no=5,
        effective_from=BASELINE.replace(day=1),
        effective_to=None,
    ),
    version(
        id="wv-2026-10",
        version_no=6,
        effective_from=BASELINE.replace(month=9, day=1),
        effective_to=BASELINE.replace(month=11, day=1),
    ),
    version(version_no=7),
    version(
        id="wv-2026-12",
        version_no=8,
        status="draft",
        effective_from=BASELINE.replace(month=12, day=1),
        params=params(penalty_points=20.0),
    ),
]
SELECTED = resolve_weight_version(VERSIONS, NOW)


def main() -> int:
    before = evaluate_match(requirement(), candidates(), records(), SELECTED, NOW, top_n=3)
    after = evaluate_match(requirement(EDIT_AT), candidates(), records(), SELECTED, NOW, top_n=3)
    full = evaluate_match(requirement(), candidates(), records(), SELECTED, NOW, top_n=6)

    (CHECKS / "scenario-before-edit.json").write_text(
        json.dumps(before.payload(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (CHECKS / "scenario-after-edit.json").write_text(
        json.dumps(after.payload(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # 1. 候选惩罚表
    penalty_rows = []
    all_scored = {item.candidate_id: item for item in list(full.top) + list(full.excluded)}
    for item in sorted(all_scored.values(), key=lambda value: value.candidate_id):
        applied = item.penalties[0] if item.penalties else None
        penalty_rows.append(
            [
                item.candidate_id,
                f"{item.base_score:.1f}",
                "" if applied is None else applied["applied_record_id"],
                "" if applied is None else applied["reason"],
                "" if applied is None else ",".join(applied["matched_record_ids"]),
                "" if applied is None else f"{applied['coefficient']:.1f}",
                f"{item.penalty_points:.1f}",
                f"{item.final_score:.1f}",
                item.deferral_count,
                str(item.excluded),
            ]
        )
    penalty_table = write_csv(
        "penalty-table.csv",
        [
            "candidate_id",
            "base_score",
            "applied_record_id",
            "reason",
            "matched_records",
            "coefficient",
            "deducted_points",
            "final_score",
            "deferral_count",
            "excluded_from_top_n",
        ],
        penalty_rows,
    )

    # 2. 推荐记录表
    record_rows = []
    for item in records():
        days = age_days(item.recommended_at, NOW)
        live = item.recommended_at >= BASELINE
        in_window = (
            live
            and item.status in {RecommendationStatus.OPEN, RecommendationStatus.DEFERRED, RecommendationStatus.EXPIRED}
            and is_within_window(days, SELECTED.params.window_days)
        )
        record_rows.append(
            [
                item.id,
                item.candidate_id,
                item.status.value,
                f"{days:.4f}",
                str(in_window),
                str(item.status is RecommendationStatus.DEFERRED and live),
                "" if not in_window else f"{window_coefficient(days, SELECTED.params.window_days):.1f}",
                "" if not in_window else f"{-window_points(days, SELECTED.params):.1f}",
            ]
        )
    record_table = write_csv(
        "record-table.csv",
        [
            "record_id",
            "candidate_id",
            "status",
            "age_days",
            "eligible_for_penalty",
            "counts_as_deferral",
            "coefficient",
            "record_points",
        ],
        record_rows,
    )

    # 3. 时间窗边界表
    boundary_rows = []
    for label, age in [
        ("0 天（刚推荐）", 0.0),
        ("1 天", 1.0),
        ("12 天", 12.0),
        ("29 天", 29.0),
        ("30 天差 1 秒", 30.0 - 1 / 86400),
        ("30 天整", 30.0),
        ("31 天", 31.0),
        ("45 天", 45.0),
    ]:
        boundary_rows.append(
            [
                label,
                f"{age:.6f}",
                str(is_within_window(age, SELECTED.params.window_days)),
                f"{window_coefficient(age, SELECTED.params.window_days):.1f}",
                f"{-window_points(age, SELECTED.params):.1f}",
            ]
        )
    boundary_table = write_csv(
        "boundary-table.csv",
        ["case", "age_days", "in_window", "coefficient", "deducted_points"],
        boundary_rows,
    )

    # 4. 权重版本解析表
    version_rows = []
    for item in VERSIONS:
        version_rows.append(
            [
                item.id,
                item.version_no,
                item.status,
                item.effective_from.isoformat(),
                "" if item.effective_to is None else item.effective_to.isoformat(),
                str(item.covers(NOW)),
                str(item.id == SELECTED.id),
            ]
        )
    version_table = write_csv(
        "weight-version-table.csv",
        ["version_id", "version_no", "status", "effective_from", "effective_to", "covers_now", "selected"],
        version_rows,
    )

    def assess(cid: str, recs, updated_at=BASELINE, penalty_params=None):
        return assess_candidate(
            requirement(updated_at),
            cid,
            recs,
            penalty_params if penalty_params is not None else SELECTED.params,
            NOW,
        )

    # 5. AC1：30 天内已推荐未处理扣 15 分
    twelve = assess("cand-01", [record("rec-01", "cand-01", 12, "deferred")])
    check("AC1", "penalty_points_12_days", "-15.0", twelve.points, penalty_table)
    check("AC1", "penalty_reason_12_days", "12 天前已推荐，未处理", twelve.reason, penalty_table)
    check(
        "AC1",
        "penalty_points_just_recommended",
        "-15.0",
        assess("cand-01", [record("rec-x", "cand-01", 0, "open")]).points,
        boundary_table,
    )
    check(
        "AC1",
        "penalty_points_exactly_30_days",
        "0.0",
        assess("cand-01", [record("rec-x", "cand-01", 30, "deferred")]).points,
        boundary_table,
    )
    check(
        "AC1",
        "penalty_points_outside_45_days",
        "0.0",
        assess("cand-01", [record("rec-x", "cand-01", 45, "deferred")]).points,
        boundary_table,
    )
    check(
        "AC1",
        "penalty_points_adopted",
        "0.0",
        assess("cand-01", [record("rec-x", "cand-01", 3, "adopted")]).points,
        record_table,
    )
    check(
        "AC1",
        "penalty_points_two_records_in_window",
        "-15.0",
        assess("cand-07", [record("rec-10", "cand-07", 10, "deferred"), record("rec-02", "cand-07", 2, "expired")]).points,
        record_table,
    )
    check(
        "AC1",
        "final_score_cand_02",
        "75.0",
        f"{all_scored['cand-02'].final_score:.1f}",
        penalty_table,
    )
    check(
        "AC1",
        "effective_penalty_points",
        "15.0",
        f"{SELECTED.params.penalty_points:.1f}",
        version_table,
    )

    # 6. AC2：累计 2 次稍后不再进入前 N 名
    check("AC2", "deferral_count_cand_03", "2", all_scored["cand-03"].deferral_count, penalty_table)
    check("AC2", "cand_03_excluded_from_top_n", "True", all_scored["cand-03"].excluded, penalty_table)
    check("AC2", "excluded_candidate_count", "1", len(before.excluded), "docs/checks/scenario-before-edit.json")
    check(
        "AC2",
        "cand_03_in_top_3",
        "False",
        any(item.candidate_id == "cand-03" for item in before.top),
        "docs/checks/scenario-before-edit.json",
    )
    check(
        "AC2",
        "single_deferral_excluded",
        "False",
        assess("cand-01", [record("rec-x", "cand-01", 3, "deferred")]).excluded_from_top_n,
        record_table,
    )

    # 7. AC3：需求内容编辑后限制解除
    edited = assess("cand-03", [record("rec-20", "cand-03", 20, "deferred"), record("rec-21", "cand-03", 5, "deferred")], EDIT_AT)
    check("AC3", "penalty_points_after_edit", "0.0", edited.points, "docs/checks/scenario-after-edit.json")
    check("AC3", "deferral_count_after_edit", "0", edited.deferral_count, "docs/checks/scenario-after-edit.json")
    check("AC3", "excluded_after_edit", "0", len(after.excluded), "docs/checks/scenario-after-edit.json")
    check(
        "AC3",
        "top1_after_edit",
        "cand-02",
        after.top[0].candidate_id,
        "docs/checks/scenario-after-edit.json",
    )
    check(
        "AC3",
        "top1_final_score_after_edit",
        "90.0",
        f"{after.top[0].final_score:.1f}",
        "docs/checks/scenario-after-edit.json",
    )

    # 8. 幂等与排序
    snapshots = {
        json.dumps(evaluate_match(requirement(), candidates(), records(), SELECTED, NOW, top_n=3).payload(), sort_keys=True)
        for _ in range(3)
    }
    check("IDEM", "payload_identical_across_3_runs", "1", len(snapshots), "docs/checks/scenario-before-edit.json")
    entries = [entry for item in all_scored.values() for entry in item.penalties]
    check("IDEM", "penalty_entry_count", "4", len(entries), penalty_table)
    check(
        "IDEM",
        "penalty_entry_points_sum",
        "-60.0",
        f"{sum(entry['points'] for entry in entries):.1f}",
        penalty_table,
    )
    check(
        "RANK",
        "top_ids",
        "cand-04,cand-05,cand-02",
        ",".join(item.candidate_id for item in before.top),
        "docs/checks/scenario-before-edit.json",
    )
    check(
        "RANK",
        "hard_filtered_ids",
        "cand-06",
        ",".join(item["candidate_id"] for item in before.filtered),
        "docs/checks/scenario-before-edit.json",
    )
    check(
        "WEIGHTS",
        "effective_version_id",
        "wv-2026-11",
        SELECTED.id,
        version_table,
    )
    strict = version(
        id="wv-2026-11b",
        version_no=8,
        effective_from=BASELINE.replace(month=11, day=15),
        params=params(penalty_points=20.0),
    )
    strict_result = evaluate_match(
        requirement(),
        [item for item in candidates() if item.id == "cand-01"],
        [record("rec-01", "cand-01", 12, "deferred")],
        strict,
        NOW,
    )
    check(
        "WEIGHTS",
        "penalty_with_20_point_version",
        "-20.0",
        f"{strict_result.top[0].penalty_points:.1f}",
        version_table,
    )
    check(
        "WEIGHTS",
        "final_score_with_20_point_version",
        "66.0",
        f"{strict_result.top[0].final_score:.1f}",
        version_table,
    )

    # 9. 十进制精确性：Decimal 内核不漂移，float 对照对照组会漂移
    hundred_penalties = sum(
        (-window_points(12, SELECTED.params) for _ in range(100)), Decimal("0")
    )
    float_control = 0.7 * 101 + 0.3
    decimal_control = (
        sum((Decimal("0.7") for _ in range(101)), Decimal("0")) + Decimal("0.3")
    )
    drift_count = 0
    running = Decimal("0.0")
    for step in range(1, 1001):
        running += Decimal("0.1")
        if running != Decimal("0.1") * step:
            drift_count += 1
    precision_table = write_csv(
        "precision-table.csv",
        ["case", "float_result", "decimal_result"],
        [
            ["100 次扣 15.0 累加", "-1500.0", f"{hundred_penalties:.1f}"],
            ["101 次 0.7 加 0.3", repr(float_control), f"{decimal_control:.1f}"],
            ["0.1 累加 1000 次的漂移计数", "n/a", str(drift_count)],
        ],
    )
    check("PRECISION", "sum_100_penalties_exact", "-1500.0", f"{hundred_penalties:.1f}", precision_table)
    check("PRECISION", "decimal_accumulation_drift_count", "0", str(drift_count), precision_table)
    check(
        "PRECISION",
        "float_control_drift_observed",
        "70.99999999999999",
        repr(float_control),
        precision_table,
    )

    evidence_path = CHECKS / "ac-evidence.log"
    evidence_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    failures = [line for line in lines if line.split("|")[2] != line.split("|")[3]]
    print(f"EVIDENCE rows={len(lines)} failures={len(failures)} -> docs/checks/ac-evidence.log")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
