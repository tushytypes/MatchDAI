"""FPL-like Replay API tests (WBS 2.1.2)."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from src import data
from src.clock import ReplayClock
from src.replay_api import create_app


@pytest.fixture
def tables():
    """Minimal before/after tables for two gameweeks of 2025-26."""
    cols = data.load_columns()
    before_rows = [
        {
            "season": "2025-26",
            "GW": 1,
            "element": 1,
            "fixture": 10,
            "code": 101,
            "name": "Alpha",
            "position": "MID",
            "team": "Reds",
            "opponent_team": "Blues",
            "was_home": True,
            "kickoff_time": "2025-08-15T19:00:00Z",
            "value": 75,
            "selected": 1000,
            "transfers_in": 10,
            "transfers_out": 2,
            "transfers_balance": 8,
        },
        {
            "season": "2025-26",
            "GW": 1,
            "element": 2,
            "fixture": 10,
            "code": 102,
            "name": "Beta",
            "position": "DEF",
            "team": "Blues",
            "opponent_team": "Reds",
            "was_home": False,
            "kickoff_time": "2025-08-15T19:00:00Z",
            "value": 50,
            "selected": 500,
            "transfers_in": 5,
            "transfers_out": 1,
            "transfers_balance": 4,
        },
        {
            "season": "2025-26",
            "GW": 2,
            "element": 1,
            "fixture": 20,
            "code": 101,
            "name": "Alpha",
            "position": "MID",
            "team": "Reds",
            "opponent_team": "Blues",
            "was_home": False,
            "kickoff_time": "2025-08-22T19:00:00Z",
            "value": 76,
            "selected": 1200,
            "transfers_in": 200,
            "transfers_out": 5,
            "transfers_balance": 195,
        },
    ]
    after_cols = cols["after"] + cols["defensive"]
    after_rows = []
    for row in before_rows:
        res = {**{k: row[k] for k in cols["key"]}, **dict.fromkeys(after_cols, 0)}
        res["total_points"] = 7.2 if row["GW"] == 1 and row["element"] == 1 else 2
        res["minutes"] = 90
        after_rows.append(res)

    return pd.DataFrame(before_rows), pd.DataFrame(after_rows)


@pytest.fixture
def client(tables):
    before, after = tables
    clock = ReplayClock(season="2025-26", start_gw=1, max_gw=2)
    return TestClient(create_app(before, after, clock))


def test_health_and_clock_state(client):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["gw"] == 1
    assert health.json()["results_published"] is False

    clock = client.get("/api/clock")
    assert clock.status_code == 200
    assert clock.json()["last_result_gw"] == 0


def test_bootstrap_serves_pre_deadline_data_without_results(client):
    cols = data.load_columns()
    resp = client.get("/api/bootstrap-static/")
    assert resp.status_code == 200
    body = resp.json()
    assert body["current_gw"] == 1
    assert len(body["elements"]) == 2
    assert body["events"][0] == {"id": 1, "is_current": True, "finished": False}

    keys = set(body["elements"][0])
    assert {"value", "selected", "transfers_balance"} <= keys
    assert not (keys & set(cols["after"] + cols["defensive"]))


def test_bootstrap_and_fixtures_block_future_gameweeks(client):
    assert client.get("/api/bootstrap-static/", params={"event": 2}).status_code == 403
    assert client.get("/api/fixtures/", params={"event": 2}).status_code == 403


def test_fixtures_returns_one_entry_per_match(client):
    resp = client.get("/api/fixtures/")
    assert resp.status_code == 200
    fixtures = resp.json()["fixtures"]
    assert len(fixtures) == 1
    assert fixtures[0]["fixture"] == 10
    assert fixtures[0]["home_team"] == "Reds"
    assert fixtures[0]["away_team"] == "Blues"


def test_live_results_blocked_before_deadline_and_released_after(client):
    assert client.get("/api/event/1/live/").status_code == 403
    assert client.get("/api/event/0/live/").status_code == 400

    step = client.post("/api/clock/advance")
    assert step.status_code == 200
    assert step.json()["results_published"] is True

    gw1 = client.get("/api/event/1/live/")
    assert gw1.status_code == 200
    points = {r["element"]: r["total_points"] for r in gw1.json()["results"]}
    assert points == {1: 7.2, 2: 2}
    assert client.get("/api/event/2/live/").status_code == 403


def test_advance_moves_to_next_gw_and_stops_at_max_gw(client):
    client.post("/api/clock/advance")  # GW 1 results
    client.post("/api/clock/advance")  # GW 2 pre-deadline
    assert client.get("/api/bootstrap-static/").json()["current_gw"] == 2
    assert client.get("/api/event/1/live/").status_code == 200
    assert client.get("/api/event/2/live/").status_code == 403

    client.post("/api/clock/advance")  # GW 2 results
    assert client.get("/api/event/2/live/").status_code == 200
    assert client.post("/api/clock/advance").status_code == 409


def test_source_tables_are_not_mutated_by_requests(tables):
    before, after = tables
    before_copy = before.copy()
    after_copy = after.copy()
    clock = ReplayClock(season="2025-26", start_gw=1, max_gw=2)
    client = TestClient(create_app(before, after, clock))

    client.get("/api/bootstrap-static/")
    client.post("/api/clock/advance")
    client.get("/api/event/1/live/")

    pd.testing.assert_frame_equal(before, before_copy)
    pd.testing.assert_frame_equal(after, after_copy)
