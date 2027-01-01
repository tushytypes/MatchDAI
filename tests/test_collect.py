"""Per-gameweek collection job tests (WBS 2.2.2)."""

import json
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


class _AppTransport(httpx.BaseTransport):
    """Adapts a FastAPI app to sync httpx for in-process client tests."""

    def __init__(self, app):
        self._test_client = TestClient(app)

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


def make_before(
    gw: int = 1, fixture: int = 10, season: str = "2025-26"
) -> pd.DataFrame:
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


def make_after(gw: int = 1, fixture: int = 10, season: str = "2025-26") -> pd.DataFrame:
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


def write_gate_config(tmp_path: Path) -> Path:
    cfg = yaml.safe_load(Path("configs/data_gate.yaml").read_text())
    cfg["quarantine_dir"] = str(tmp_path / "quarantine")
    cfg["state_path"] = str(tmp_path / "gate_state.json")
    path = tmp_path / "data_gate.yaml"
    path.write_text(yaml.safe_dump(cfg))
    return path


def build_replay_app(start_gw: int = 1):
    before = pd.concat(
        [make_before(gw=1, fixture=10), make_before(gw=2, fixture=20)],
        ignore_index=True,
    )
    after = pd.concat(
        [make_after(gw=1, fixture=10), make_after(gw=2, fixture=20)],
        ignore_index=True,
    )
    clock = ReplayClock(season="2025-26", start_gw=start_gw, max_gw=38)
    return create_app(before, after, clock), clock


def test_collect_before_writes_accepted_csv_and_persists_state(tmp_path: Path):
    app, _ = build_replay_app(start_gw=1)
    gate_cfg = write_gate_config(tmp_path)
    out_dir = tmp_path / "collected"

    with DataClient("http://replay.test", transport=_AppTransport(app)) as client:
        result = collect.collect_gameweek(
            client=client,
            gate=DataGate.from_config(gate_cfg),
            season="2025-26",
            gw=1,
            table="before",
            output_dir=out_dir,
        )

    assert result.gate_result.passed
    assert result.rows == 2
    assert result.output_path == out_dir / "2025-26_gw1_before.csv"
    assert result.output_path.exists()
    saved = pd.read_csv(result.output_path)
    assert len(saved) == 2
    state = json.loads((tmp_path / "gate_state.json").read_text())
    assert ["before", "2025-26", 1] in state


def test_collect_after_respects_deadline_and_writes_once_published(tmp_path: Path):
    app, clock = build_replay_app(start_gw=1)
    gate_cfg = write_gate_config(tmp_path)
    out_dir = tmp_path / "collected"

    with DataClient("http://replay.test", transport=_AppTransport(app)) as client:
        with pytest.raises(httpx.HTTPStatusError) as exc_info:
            collect.collect_gameweek(
                client=client,
                gate=DataGate.from_config(gate_cfg),
                season="2025-26",
                gw=1,
                table="after",
                output_dir=out_dir,
            )
        assert exc_info.value.response.status_code == 403
        assert not (out_dir / "2025-26_gw1_after.csv").exists()

        clock.advance()
        result = collect.collect_gameweek(
            client=client,
            gate=DataGate.from_config(gate_cfg),
            season="2025-26",
            gw=1,
            table="after",
            output_dir=out_dir,
        )

    assert result.gate_result.passed
    assert result.output_path == out_dir / "2025-26_gw1_after.csv"
    assert result.output_path.exists()


def test_collect_duplicate_delivery_quarantines_and_keeps_original(tmp_path: Path):
    app, clock = build_replay_app(start_gw=2)
    clock.advance()
    gate_cfg = write_gate_config(tmp_path)
    out_dir = tmp_path / "collected"

    with DataClient("http://replay.test", transport=_AppTransport(app)) as client:
        first = collect.collect_gameweek(
            client=client,
            gate=DataGate.from_config(gate_cfg),
            season="2025-26",
            gw=2,
            table="after",
            output_dir=out_dir,
        )
        assert first.gate_result.passed
        assert first.output_path is not None
        original_bytes = first.output_path.read_bytes()

        second = collect.collect_gameweek(
            client=client,
            gate=DataGate.from_config(gate_cfg),
            season="2025-26",
            gw=2,
            table="after",
            output_dir=out_dir,
        )

    assert not second.gate_result.passed
    assert second.gate_result.alert == "gate_freshness"
    assert second.gate_result.response == "quarantine_copy"
    assert second.gate_result.quarantine_path is not None
    assert second.gate_result.quarantine_path.exists()
    assert second.output_path is None
    assert first.output_path.read_bytes() == original_bytes


def test_collect_detects_missing_fixture_via_fixtures_endpoint(tmp_path: Path):
    before_rows = make_before(gw=1, fixture=10).to_dict(orient="records")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/fixtures/":
            return httpx.Response(
                200,
                json={
                    "season": "2025-26",
                    "gw": 1,
                    "fixtures": [{"fixture": 10}, {"fixture": 11}],
                },
                request=request,
            )
        return httpx.Response(
            200,
            json={"season": "2025-26", "gw": 1, "elements": before_rows},
            request=request,
        )

    gate_cfg = write_gate_config(tmp_path)
    out_dir = tmp_path / "collected"
    with DataClient(
        "http://replay.test", transport=httpx.MockTransport(handler)
    ) as client:
        result = collect.collect_gameweek(
            client=client,
            gate=DataGate.from_config(gate_cfg),
            season="2025-26",
            gw=1,
            table="before",
            output_dir=out_dir,
        )

    assert not result.gate_result.passed
    assert result.gate_result.alert == "gate_completeness"
    assert result.output_path is None
    assert not (out_dir / "2025-26_gw1_before.csv").exists()


def test_collect_invalid_table_raises_value_error(tmp_path: Path):
    app, _ = build_replay_app(start_gw=1)
    gate_cfg = write_gate_config(tmp_path)
    with (
        DataClient("http://replay.test", transport=_AppTransport(app)) as client,
        pytest.raises(ValueError, match="Unknown table"),
    ):
        collect.collect_gameweek(
            client=client,
            gate=DataGate.from_config(gate_cfg),
            season="2025-26",
            gw=1,
            table="invalid",  # type: ignore[arg-type]
            output_dir=tmp_path / "collected",
        )


def test_cli_returns_zero_on_pass_and_one_on_gate_rejection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    app, _ = build_replay_app(start_gw=1)
    gate_cfg = write_gate_config(tmp_path)
    ingestion_cfg = tmp_path / "ingestion.yaml"
    ingestion_cfg.write_text(
        yaml.safe_dump(
            {
                "source": "replay",
                "sources": {"replay": {"base_url": "http://replay.test", "timeout": 5}},
                "gate_config": str(gate_cfg),
                "output_dir": str(tmp_path / "collected"),
            }
        )
    )

    monkeypatch.setattr(
        collect.DataClient,
        "from_config",
        classmethod(
            lambda cls, path: DataClient(
                "http://replay.test", transport=_AppTransport(app)
            )
        ),
    )

    args = [
        "--season",
        "2025-26",
        "--gw",
        "1",
        "--table",
        "before",
        "--ingestion-config",
        str(ingestion_cfg),
    ]
    assert collect.main(args) == 0
    assert (tmp_path / "collected" / "2025-26_gw1_before.csv").exists()
    assert collect.main(args) == 1
