"""SQLAlchemy 2 参考持久层：把平台推荐记录读成纯函数输入。"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Integer, Numeric, String, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from .models import (
    Candidate,
    PenaltyParams,
    RecommendationRecord,
    Requirement,
    WeightVersion,
)

UTC = timezone.utc


def _as_utc(value: datetime) -> datetime:
    """SQLite 会丢掉 tzinfo；读出来补成 UTC，PostgreSQL 则原样使用。"""
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class Base(DeclarativeBase):
    """本模块的 ORM 基类；接入平台时可换成工程共享的 Base。"""


class RequirementRow(Base):
    __tablename__ = "match_requirement"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), index=True)
    site_id: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(200))
    content_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CandidateRow(Base):
    __tablename__ = "match_candidate"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), index=True)
    site_id: Mapped[str] = mapped_column(String(64), index=True)
    requirement_id: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(200))
    # 分值以十进制存（量化到 0.1）；读出来仍由 models.to_points 收敛成 Decimal
    base_score: Mapped[float] = mapped_column(Numeric(10, 1))
    is_rejected: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RecommendationRow(Base):
    __tablename__ = "match_recommendation"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), index=True)
    site_id: Mapped[str] = mapped_column(String(64), index=True)
    requirement_id: Mapped[str] = mapped_column(String(64), index=True)
    candidate_id: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(16))
    recommended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WeightVersionRow(Base):
    __tablename__ = "match_weight_version"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), index=True)
    site_id: Mapped[str] = mapped_column(String(64), index=True)
    version_no: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16))
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    penalty_points: Mapped[float] = mapped_column(Numeric(6, 1))
    window_days: Mapped[int] = mapped_column(Integer)
    deferral_limit: Mapped[int] = mapped_column(Integer)
    top_n: Mapped[int] = mapped_column(Integer)


def load_requirement(session: Session, requirement_id: str) -> Requirement:
    row = session.get(RequirementRow, requirement_id)
    if row is None or row.deleted_at is not None:
        raise LookupError(f"需求 {requirement_id} 不存在或已删除")
    return Requirement(
        id=row.id,
        title=row.title,
        content_updated_at=_as_utc(row.content_updated_at),
    )


def load_candidates(session: Session, requirement_id: str) -> list[Candidate]:
    rows = session.scalars(
        select(CandidateRow).where(
            CandidateRow.requirement_id == requirement_id,
            CandidateRow.deleted_at.is_(None),
        )
    ).all()
    return [
        Candidate(id=r.id, name=r.name, base_score=r.base_score, is_rejected=r.is_rejected)
        for r in rows
    ]


def load_records(session: Session, requirement_id: str) -> list[RecommendationRecord]:
    rows = session.scalars(
        select(RecommendationRow)
        .where(
            RecommendationRow.requirement_id == requirement_id,
            RecommendationRow.deleted_at.is_(None),
        )
        .order_by(RecommendationRow.recommended_at)
    ).all()
    return [
        RecommendationRecord(
            id=r.id,
            requirement_id=r.requirement_id,
            candidate_id=r.candidate_id,
            recommended_at=_as_utc(r.recommended_at),
            status=r.status,
        )
        for r in rows
    ]


def load_weight_versions(session: Session, org_id: str, site_id: str) -> list[WeightVersion]:
    rows = session.scalars(
        select(WeightVersionRow).where(
            WeightVersionRow.org_id == org_id,
            WeightVersionRow.site_id == site_id,
        )
    ).all()
    return [
        WeightVersion(
            id=r.id,
            version_no=r.version_no,
            status=r.status,
            effective_from=_as_utc(r.effective_from),
            effective_to=None if r.effective_to is None else _as_utc(r.effective_to),
            params=PenaltyParams(
                penalty_points=r.penalty_points,
                window_days=r.window_days,
                deferral_limit=r.deferral_limit,
                top_n=r.top_n,
            ),
        )
        for r in rows
    ]
