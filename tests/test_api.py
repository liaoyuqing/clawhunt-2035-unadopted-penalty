"""HTTP 入口：AC1/AC2/AC3 通过接口复现。"""

from fastapi.testclient import TestClient

from match_penalty.api import app

client = TestClient(app)

REQ = "req-1001"


def _candidate(cid: str, score: float) -> dict:
    return {"id": cid, "name": f"虚构企业-{cid}", "base_score": score}


def _record(rid: str, cid: str, at: str, status: str) -> dict:
    return {
        "id": rid,
        "requirement_id": REQ,
        "candidate_id": cid,
        "recommended_at": at,
        "status": status,
    }


def _body(
    candidates: list[dict],
    records: list[dict],
    updated_at: str = "2026-10-01T00:00:00Z",
    now: str = "2026-11-20T09:00:00Z",
    versions: list[dict] | None = None,
) -> dict:
    return {
        "requirement": {
            "id": REQ,
            "title": "虚构的会员企业供应链对接需求",
            "content_updated_at": updated_at,
        },
        "candidates": candidates,
        "records": records,
        "weight_versions": versions
        or [
            {
                "id": "wv-2026-11",
                "version_no": 7,
                "status": "published",
                "effective_from": "2026-11-01T00:00:00Z",
            }
        ],
        "now": now,
        "top_n": 3,
    }


def test_healthz() -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ac1_endpoint_deducts_15() -> None:
    response = client.post(
        "/api/v1/match/score",
        json=_body(
            [_candidate("cand-01", 86.0)],
            [_record("rec-01", "cand-01", "2026-11-08T09:00:00Z", "deferred")],
        ),
    )
    assert response.status_code == 200
    payload = response.json()
    top = payload["top"][0]
    assert top["penalty_points"] == -15.0
    assert top["final_score"] == 71.0
    assert top["penalties"][0]["reason"] == "12 天前已推荐，未处理"


def test_ac2_endpoint_excludes_candidate() -> None:
    response = client.post(
        "/api/v1/match/score",
        json=_body(
            [_candidate("cand-03", 84.0)],
            [
                _record("rec-01", "cand-03", "2026-10-31T09:00:00Z", "deferred"),
                _record("rec-02", "cand-03", "2026-11-17T09:00:00Z", "deferred"),
            ],
        ),
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["top"] == []
    assert [item["candidate_id"] for item in payload["excluded"]] == ["cand-03"]
    assert payload["excluded"][0]["exclusion"]["deferral_count"] == 2


def test_ac3_endpoint_edit_lifts_restrictions() -> None:
    body = _body(
        [_candidate("cand-03", 84.0)],
        [
            _record("rec-01", "cand-03", "2026-10-31T09:00:00Z", "deferred"),
            _record("rec-02", "cand-03", "2026-11-17T09:00:00Z", "deferred"),
        ],
        updated_at="2026-11-19T12:00:00Z",
    )
    response = client.post("/api/v1/match/score", json=body)
    assert response.status_code == 200
    payload = response.json()
    assert payload["excluded"] == []
    assert payload["top"][0]["candidate_id"] == "cand-03"
    assert payload["top"][0]["penalty_points"] == 0.0
    assert payload["top"][0]["final_score"] == 84.0


def test_endpoint_returns_404_without_effective_version() -> None:
    response = client.post(
        "/api/v1/match/score",
        json=_body(
            [_candidate("cand-01", 86.0)],
            [],
            versions=[
                {
                    "id": "wv-future",
                    "version_no": 99,
                    "status": "published",
                    "effective_from": "2026-12-01T00:00:00Z",
                }
            ],
        ),
    )
    assert response.status_code == 404
    assert "没有生效的权重版本" in response.json()["detail"]


def test_endpoint_rejects_naive_datetime() -> None:
    response = client.post(
        "/api/v1/match/score",
        json=_body([_candidate("cand-01", 86.0)], [], now="2026-11-20T09:00:00"),
    )
    assert response.status_code == 422
    assert "时区" in response.json()["detail"]


def test_penalty_rules_endpoint_returns_effective_params() -> None:
    response = client.post(
        "/api/v1/match/penalty-rules",
        json={
            "weight_versions": [
                {
                    "id": "wv-2026-11",
                    "version_no": 7,
                    "status": "published",
                    "effective_from": "2026-11-01T00:00:00Z",
                    "params": {"penalty_points": 15.0, "window_days": 30},
                }
            ],
            "now": "2026-11-20T09:00:00Z",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["weight_version"]["id"] == "wv-2026-11"
    assert payload["params"]["penalty_points"] == 15.0
    assert payload["params"]["window_days"] == 30