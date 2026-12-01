"""FastAPI 接口：匹配打分与当前惩罚规则。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .models import (
    Candidate,
    PenaltyParams,
    RecommendationRecord,
    RecommendationStatus,
    Requirement,
    WeightVersion,
)
from .scoring import evaluate_match
from .weights import NoEffectiveWeightVersion, resolve_weight_version

app = FastAPI(
    title="Member Space Match Penalty",
    version="1.0.0",
    description="会员空间平台匹配的「近期已推荐但未采纳」惩罚服务",
)


class RequirementIn(BaseModel):
    id: str
    title: str = ""
    content_updated_at: datetime


class CandidateIn(BaseModel):
    id: str
    name: str = ""
    base_score: float
    is_rejected: bool = False


class RecordIn(BaseModel):
    id: str
    requirement_id: str
    candidate_id: str
    recommended_at: datetime
    status: RecommendationStatus


class ParamsIn(BaseModel):
    penalty_points: float = 15.0
    window_days: int = 30
    deferral_limit: int = 2
    top_n: int = 5


class WeightVersionIn(BaseModel):
    id: str
    version_no: int
    status: str = "published"
    effective_from: datetime
    effective_to: datetime | None = None
    params: ParamsIn = Field(default_factory=ParamsIn)


class ScoreRequest(BaseModel):
    requirement: RequirementIn
    candidates: list[CandidateIn]
    records: list[RecordIn] = Field(default_factory=list)
    weight_versions: list[WeightVersionIn]
    now: datetime
    top_n: int | None = None


class RulesRequest(BaseModel):
    weight_versions: list[WeightVersionIn]
    now: datetime


def _to_requirement(value: RequirementIn) -> Requirement:
    return Requirement(
        id=value.id,
        title=value.title,
        content_updated_at=value.content_updated_at,
    )


def _to_candidates(values: list[CandidateIn]) -> list[Candidate]:
    return [
        Candidate(
            id=item.id,
            name=item.name,
            base_score=item.base_score,
            is_rejected=item.is_rejected,
        )
        for item in values
    ]


def _to_records(values: list[RecordIn]) -> list[RecommendationRecord]:
    return [
        RecommendationRecord(
            id=item.id,
            requirement_id=item.requirement_id,
            candidate_id=item.candidate_id,
            recommended_at=item.recommended_at,
            status=item.status,
        )
        for item in values
    ]


def _to_versions(values: list[WeightVersionIn]) -> list[WeightVersion]:
    return [
        WeightVersion(
            id=item.id,
            version_no=item.version_no,
            status=item.status,
            effective_from=item.effective_from,
            effective_to=item.effective_to,
            params=PenaltyParams(**item.params.model_dump()),
        )
        for item in values
    ]


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/v1/match/penalty-rules")
def penalty_rules(request: RulesRequest) -> dict[str, Any]:
    """返回 now 时刻生效的权重版本与惩罚参数。"""
    try:
        version = resolve_weight_version(_to_versions(request.weight_versions), request.now)
    except NoEffectiveWeightVersion as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=f"输入不合法：{exc}") from exc
    return {
        "weight_version": {"id": version.id, "version_no": version.version_no},
        "params": version.params.as_dict(),
    }


@app.post("/api/v1/match/score")
def score(request: ScoreRequest) -> dict[str, Any]:
    """按生效权重版本打分，返回前 N 名、被排除的候选与扣分明细。"""
    try:
        requirement = _to_requirement(request.requirement)
        candidates = _to_candidates(request.candidates)
        records = _to_records(request.records)
        versions = _to_versions(request.weight_versions)
        version = resolve_weight_version(versions, request.now)
        result = evaluate_match(
            requirement,
            candidates,
            records,
            version,
            request.now,
            request.top_n,
        )
    except NoEffectiveWeightVersion as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=f"输入不合法：{exc}") from exc
    return result.payload()