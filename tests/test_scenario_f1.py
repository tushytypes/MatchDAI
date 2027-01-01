"""End-to-end tests for scenario F1: duplicate GW 2 after delivery (WBS 2.1.4)."""

import logging
from pathlib import Path

import httpx
import pandas as pd
import pytest
import yaml
from fastapi.testclient import TestClient

from src import collect, data
from src.client import DataClient
from src.clock import ReplayClock
from src.gate import DataGate
from src.replay_api import create_app
from src.scenarios import ScenarioInjector


class _AppTransport(httpx.BaseTransport):
    def __init__(self, test_client: TestClient):
        self._test_client = test_client

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.url.query:
            path = f"{path}?{request.url.query.decode('ascii')}"
        resp = self._test_client.request(request.method, path)
        return httpx.Response(
            status_code=resp.status_code,
            headers=resp.headers,
            content=resp.content,
            request=request,
        )


def make_before(gw: int, fixture: int, season: str = "2025-26") -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "season": season,
                "GW": gw,
                "element": 1,
                "fixture": fixture,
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
                "season": season,
                "GW": gw,
                "element": 2,
                "fixture": fixture,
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
        ]
    )


def make_after(gw: int, fixture: int, season: str = "2025-26") -> pd.DataFrame:
    cols = data.load_columns()
    stat_cols = [*cols["after"], *cols["defensive"]]
    base = {**dict.fromkeys(stat_cols, 0), "minutes": 90, "total_points": 6}
    return pd.DataFrame(
        [
            {"season": season, "GW": gw, "element": 1, "fixture": fixture, **base},
            {
                "season": season,
                "GW": gw,
                "element": 2,
                "fixture": fixture,
                **base,
                "total_points": 2,
            },
        ]
    )


def write_scenarios_yaml(tmp_path: Path) -> Path:
    cfg = {
        "season": "2025-26",
        "seed": 42,
        "replays": {"clean": [], "injected": ["F1", "F2"]},
        "scenarios": [
            {
                "id": "F1",
                "name": "duplicate_gameweek",
                "inject_in": "replay_api",
                "gameweek": 2,
                "change": {"table": "after", "deliver_twice": True},
                "expect": {
                    "alert": "gate_freshness",
                    "response": "quarantine_copy",
                },
            },
            {
                "id": "F2",
                "name": "worse_candidate",
                "inject_in": "retraining",
                "when": "first_retraining",
                "change": {"shuffle_training_targets": True},
                "expect": {
                    "alert": "promotion_rejected",
                    "response": "keep_production_model",
                },
            },
        ],
    }
    path = tmp_path / "scenarios.yaml"
    path.write_text(yaml.safe_dump(cfg))
    return path


def write_gate_config(tmp_path: Path) -> Path:
    cfg = yaml.safe_load(Path("configs/data_gate.yaml").read_text())
    cfg["quarantine_dir"] = str(tmp_path / "quarantine")
    cfg["state_path"] = str(tmp_path / "gate_state.json")
    path = tmp_path / "data_gate.yaml"
    path.write_text(yaml.safe_dump(cfg))
    return path


def build_tables(season: str = "2025-26") -> tuple[pd.DataFrame, pd.DataFrame]:
    before = pd.concat(
        [make_before(gw, gw * 10, season=season) for gw in (1, 2, 3)],
        ignore_index=True,
    )
    after = pd.concat(
        [make_after(gw, gw * 10, season=season) for gw in (1, 2, 3)],
        ignore_index=True,
    )
    return before, after


def test_loader_selects_f1_from_full_scenarios_schema(tmp_path: Path):
    path = write_scenarios_yaml(tmp_path)
    injector = ScenarioInjector.from_config(path, enabled=["F1"])
    assert len(injector.scenarios) == 1
    f1 = injector.scenarios[0]
    assert f1.id == "F1"
    assert f1.season == "2025-26"
    assert f1.gameweek == 2
    assert f1.expect == {
        "alert": "gate_freshness",
        "response": "quarantine_copy",
    }


def test_loader_rejects_unknown_or_unsupported_scenarios(tmp_path: Path):
    path = write_scenarios_yaml(tmp_path)
    with pytest.raises(ValueError, match="Unknown scenario id"):
        ScenarioInjector.from_config(path, enabled=["F99"])
    with pytest.raises(ValueError, match="Unsupported scenario"):
        ScenarioInjector.from_config(path, enabled=["F2"])


def test_clean_replay_does_not_repeat_gw2_after(tmp_path: Path):
    scenarios_path = write_scenarios_yaml(tmp_path)
    gate_cfg = write_gate_config(tmp_path)
    out_dir = tmp_path / "collected"
    before, after = build_tables()
    clock = ReplayClock(season="2025-26", start_gw=1, max_gw=3)
    injector = ScenarioInjector.from_config(scenarios_path, enabled=[])
    app = create_app(before, after, clock, injector=injector)
    test_client = TestClient(app)

    seen_cycles: list[tuple[int, bool]] = []
    with DataClient(
        "http://replay.test", transport=_AppTransport(test_client)
    ) as client:
        for _ in range(6):
            state = test_client.get("/api/clock").json()
            seen_cycles.append((state["gw"], state["results_published"]))
            table = "after" if state["results_published"] else "before"
            res = collect.collect_gameweek(
                client=client,
                gate=DataGate.from_config(gate_cfg),
                season=state["season"],
                gw=state["gw"],
                table=table,
                output_dir=out_dir,
            )
            assert res.gate_result.passed
            if state["gw"] < 3 or not state["results_published"]:
                assert test_client.post("/api/clock/advance").status_code == 200

    assert seen_cycles == [
        (1, False),
        (1, True),
        (2, False),
        (2, True),
        (3, False),
        (3, True),
    ]
    assert not (tmp_path / "quarantine").exists()


def test_f1_delivers_gw2_after_twice_quarantines_copy_and_gw3_runs_normally(
    tmp_path: Path, caplog
):
    scenarios_path = write_scenarios_yaml(tmp_path)
    gate_cfg = write_gate_config(tmp_path)
    out_dir = tmp_path / "collected"
    before, after = build_tables()
    clock = ReplayClock(season="2025-26", start_gw=1, max_gw=3)
    injector = ScenarioInjector.from_config(scenarios_path, enabled=["F1"])
    expected = injector.scenarios[0].expect
    app = create_app(before, after, clock, injector=injector)
    test_client = TestClient(app)

    results = []
    seen_cycles: list[tuple[int, bool]] = []
    with (
        caplog.at_level(logging.INFO),
        DataClient(
            "http://replay.test", transport=_AppTransport(test_client)
        ) as client,
    ):
        for _ in range(7):
            state = test_client.get("/api/clock").json()
            seen_cycles.append((state["gw"], state["results_published"]))
            table = "after" if state["results_published"] else "before"
            res = collect.collect_gameweek(
                client=client,
                gate=DataGate.from_config(gate_cfg),
                season=state["season"],
                gw=state["gw"],
                table=table,
                output_dir=out_dir,
            )
            results.append((state["gw"], table, res))
            if state["gw"] < 3 or not state["results_published"]:
                assert test_client.post("/api/clock/advance").status_code == 200

    assert seen_cycles == [
        (1, False),
        (1, True),
        (2, False),
        (2, True),
        (2, True),
        (3, False),
        (3, True),
    ]
    assert [r.gate_result.passed for _, _, r in results] == [
        True,
        True,
        True,
        True,
        False,
        True,
        True,
    ]
    gw2_first = results[3][2]
    gw2_second = results[4][2]
    assert gw2_first.output_path is not None
    assert gw2_second.output_path is None
    assert gw2_second.gate_result.alert == expected["alert"]
    assert gw2_second.gate_result.response == expected["response"]
    assert gw2_second.gate_result.quarantine_path is not None
    assert gw2_second.gate_result.quarantine_path.exists()
    assert gw2_first.output_path.exists()
    assert (
        gw2_first.output_path.read_text()
        == gw2_second.gate_result.quarantine_path.read_text()
    )
    assert "scenario=F1" in caplog.text
    assert expected["alert"] in caplog.text
    assert expected["response"] in caplog.text


def test_f1_does_not_trigger_for_other_season(tmp_path: Path):
    scenarios_path = write_scenarios_yaml(tmp_path)
    before, after = build_tables(season="2024-25")
    clock = ReplayClock(season="2024-25", start_gw=2, max_gw=3)
    injector = ScenarioInjector.from_config(scenarios_path, enabled=["F1"])
    app = create_app(before, after, clock, injector=injector)
    test_client = TestClient(app)

    assert test_client.post("/api/clock/advance").json()["results_published"] is True
    after_advance = test_client.post("/api/clock/advance").json()
    assert (after_advance["gw"], after_advance["results_published"]) == (3, False)
