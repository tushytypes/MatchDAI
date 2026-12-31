"""Data-source client interface (WBS 2.2.1)."""

from pathlib import Path
from typing import Self

import httpx
import yaml


class DataClient:
    """Single HTTP client interface for the Replay API and the official FPL API."""

    def __init__(
        self,
        base_url: str,
        timeout: float = 10.0,
        source_name: str = "replay",
        transport: httpx.BaseTransport | None = None,
    ):
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        self.base_url = base_url.rstrip("/")
        self.timeout = float(timeout)
        self.source_name = source_name
        self._client = httpx.Client(
            base_url=self.base_url,
            timeout=self.timeout,
            transport=transport,
        )

    @classmethod
    def from_config(
        cls,
        path: Path | str,
        transport: httpx.BaseTransport | None = None,
    ) -> "DataClient":
        cfg = yaml.safe_load(Path(path).read_text())
        source_name = cfg["source"]
        sources = cfg["sources"]
        if source_name not in sources:
            available = ", ".join(sorted(sources))
            raise ValueError(
                f"Unknown data source '{source_name}'. Available: {available}"
            )
        source_cfg = sources[source_name]
        return cls(
            base_url=str(source_cfg["base_url"]),
            timeout=float(source_cfg.get("timeout", 10.0)),
            source_name=str(source_name),
            transport=transport,
        )

    def _get(self, path: str, params: dict | None = None) -> dict | list:
        response = self._client.get(path, params=params)
        response.raise_for_status()
        return response.json()

    def get_bootstrap_static(self, event: int | None = None) -> dict:
        params = {"event": event} if event is not None else None
        return self._get("/api/bootstrap-static/", params=params)

    def get_fixtures(self, event: int | None = None) -> dict | list:
        params = {"event": event} if event is not None else None
        return self._get("/api/fixtures/", params=params)

    def get_event_live(self, gw: int) -> dict:
        if gw < 1:
            raise ValueError("Gameweek must be >= 1")
        return self._get(f"/api/event/{gw}/live/")

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
