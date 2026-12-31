"""Data-source client interface tests (WBS 2.2.1)."""

import httpx
import pytest
import yaml

from src.client import DataClient

CONFIG = {
    "source": "replay",
    "sources": {
        "replay": {"base_url": "http://replay.local:8000", "timeout": 5.0},
        "official_fpl": {
            "base_url": "https://fantasy.premierleague.com",
            "timeout": 10.0,
        },
    },
}


def make_transport(seen: list[httpx.Request], status: int = 200, payload=None):
    body = {"ok": True} if payload is None else payload

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, json=body)

    return httpx.MockTransport(handler)


def write_config(tmp_path, overrides: dict | None = None):
    cfg = {**CONFIG, **(overrides or {})}
    path = tmp_path / "ingestion.yaml"
    path.write_text(yaml.safe_dump(cfg))
    return path


def test_switching_single_source_setting_changes_backend(tmp_path):
    replay_seen: list[httpx.Request] = []
    official_seen: list[httpx.Request] = []

    replay_cfg = write_config(tmp_path, {"source": "replay"})
    with DataClient.from_config(replay_cfg, make_transport(replay_seen)) as client:
        assert client.source_name == "replay"
        client.get_bootstrap_static()

    official_cfg = write_config(tmp_path, {"source": "official_fpl"})
    with DataClient.from_config(official_cfg, make_transport(official_seen)) as client:
        assert client.source_name == "official_fpl"
        client.get_bootstrap_static()

    assert str(replay_seen[0].url) == "http://replay.local:8000/api/bootstrap-static/"
    assert (
        str(official_seen[0].url)
        == "https://fantasy.premierleague.com/api/bootstrap-static/"
    )


def test_endpoints_pass_event_param_and_gameweek(tmp_path):
    seen: list[httpx.Request] = []
    cfg = write_config(tmp_path)
    payload = {"elements": [{"element": 1}]}

    with DataClient.from_config(cfg, make_transport(seen, payload=payload)) as client:
        assert client.get_bootstrap_static(event=2) == payload
        client.get_fixtures(event=2)
        client.get_event_live(2)

    assert [req.url.path for req in seen] == [
        "/api/bootstrap-static/",
        "/api/fixtures/",
        "/api/event/2/live/",
    ]
    assert seen[0].url.params["event"] == "2"
    assert seen[1].url.params["event"] == "2"


def test_http_errors_raise_status_error(tmp_path):
    cfg = write_config(tmp_path)
    transport = make_transport([], status=503, payload={"detail": "down"})

    with (
        DataClient.from_config(cfg, transport) as client,
        pytest.raises(httpx.HTTPStatusError) as exc_info,
    ):
        client.get_event_live(1)

    assert exc_info.value.response.status_code == 503


def test_unknown_source_and_invalid_inputs_fail(tmp_path):
    bad_cfg = write_config(tmp_path, {"source": "nonexistent"})
    with pytest.raises(ValueError, match="Unknown data source 'nonexistent'"):
        DataClient.from_config(bad_cfg)

    with pytest.raises(ValueError, match="positive"):
        DataClient(base_url="http://replay.local", timeout=0)

    cfg = write_config(tmp_path)
    with (
        DataClient.from_config(cfg, make_transport([])) as client,
        pytest.raises(ValueError, match=">= 1"),
    ):
        client.get_event_live(0)
