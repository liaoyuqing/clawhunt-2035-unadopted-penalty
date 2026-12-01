"""SQLAlchemy 持久层：记录写库后读回，打分与内存数据一致。"""

from datetime import timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from match_penalty import evaluate_match, resolve_weight_version
from match_penalty.store import (
    Base,
    CandidateRow,
    RecommendationRow,
    RequirementRow,
    WeightVersionRow,
    load_candidates,
    load_records,
    load_requirement,
    load_weight_versions,
)
from support import BASELINE, NOW, make_weight_version, scenario_candidates, scenario_records


@pytest.fixture()
def session():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        _seed(session)
        yield session


def _seed(session: Session) -> None:
    session.add(
        RequirementRow(
            id="req-1001",
            org_id="org-1",
            site_id="site-1",
            title="虚构的会员企业供应链对接需求",
            content_updated_at=BASELINE,
            created_at=BASELINE,
            updated_at=BASELINE,
        )
    )
    for candidate in scenario_candidates():
        session.add(
            CandidateRow(
                id=candidate.id,
                org_id="org-1",
                site_id="site-1",
                requirement_id="req-1001",
                name=candidate.name,
                base_score=candidate.base_score,
                is_rejected=candidate.is_rejected,
                created_at=BASELINE,
                updated_at=BASELINE,
            )
        )
    for record in scenario_records():
        session.add(
            RecommendationRow(
                id=record.id,
                org_id="org-1",
                site_id="site-1",
                requirement_id=record.requirement_id,
                candidate_id=record.candidate_id,
                status=record.status.value,
                recommended_at=record.recommended_at,
                created_at=BASELINE,
                updated_at=BASELINE,
            )
        )
    session.add(
        WeightVersionRow(
            id="wv-2026-11",
            org_id="org-1",
            site_id="site-1",
            version_no=7,
            status="published",
            effective_from=NOW - timedelta(days=19),
            effective_to=None,
            penalty_points=15.0,
            window_days=30,
            deferral_limit=2,
            top_n=3,
        )
    )
    session.commit()


def test_load_roundtrip_keeps_utc(session: Session) -> None:
    requirement = load_requirement(session, "req-1001")
    assert requirement.content_updated_at == BASELINE
    assert requirement.content_updated_at.tzinfo is not None
    records = load_records(session, "req-1001")
    assert len(records) == 8
    assert records[0].recommended_at.tzinfo is not None
    candidates = {item.id: item for item in load_candidates(session, "req-1001")}
    assert len(candidates) == 7
    assert candidates["cand-06"].is_rejected is True


def test_db_scoring_matches_in_memory_scoring(session: Session) -> None:
    requirement = load_requirement(session, "req-1001")
    candidates = load_candidates(session, "req-1001")
    records = load_records(session, "req-1001")
    version = resolve_weight_version(load_weight_versions(session, "org-1", "site-1"), NOW)
    from_db = evaluate_match(requirement, candidates, records, version, NOW, top_n=3).payload()
    in_memory = evaluate_match(
        requirement,
        scenario_candidates(),
        scenario_records(),
        make_weight_version(),
        NOW,
        top_n=3,
    ).payload()
    assert from_db == in_memory


def test_soft_deleted_record_is_ignored(session: Session) -> None:
    row = session.get(RecommendationRow, "rec-04")
    row.deleted_at = NOW
    session.commit()
    records = load_records(session, "req-1001")
    assert len(records) == 7
    assert "rec-04" not in [item.id for item in records]
    version = resolve_weight_version(load_weight_versions(session, "org-1", "site-1"), NOW)
    result = evaluate_match(
        load_requirement(session, "req-1001"),
        load_candidates(session, "req-1001"),
        records,
        version,
        NOW,
        top_n=3,
    )
    assert [item.candidate_id for item in result.excluded] == []