"""Simulated replay clock (WBS 2.1.1)."""

from pathlib import Path

import yaml


class ReplayClock:
    """Tracks the current gameweek and whether its results are published."""

    def __init__(
        self,
        season: str,
        start_gw: int = 1,
        max_gw: int = 38,
        seconds_per_step: float = 0.0,
    ):
        if start_gw < 1 or start_gw > max_gw:
            raise ValueError(f"Invalid gameweek range: {start_gw}..{max_gw}")
        if seconds_per_step < 0:
            raise ValueError("seconds_per_step must be non-negative")
        self.season = season
        self.gw = start_gw
        self.max_gw = max_gw
        self.seconds_per_step = float(seconds_per_step)
        self.results_published = False

    @classmethod
    def from_config(cls, path: Path | str) -> "ReplayClock":
        cfg = yaml.safe_load(Path(path).read_text())
        return cls(
            season=str(cfg["season"]),
            start_gw=int(cfg["start_gw"]),
            max_gw=int(cfg["max_gw"]),
            seconds_per_step=float(cfg.get("seconds_per_step", 0.0)),
        )

    @property
    def last_result_gw(self) -> int:
        return self.gw if self.results_published else self.gw - 1

    def can_serve_results(self, season: str, gw: int) -> bool:
        if season != self.season:
            return season < self.season
        return gw <= self.last_result_gw

    def advance(self) -> dict:
        if not self.results_published:
            self.results_published = True
        elif self.gw < self.max_gw:
            self.gw += 1
            self.results_published = False
        else:
            raise ValueError(f"Replay for {self.season} has finished")
        return self.state()

    def state(self) -> dict:
        return {
            "season": self.season,
            "gw": self.gw,
            "max_gw": self.max_gw,
            "results_published": self.results_published,
            "last_result_gw": self.last_result_gw,
            "seconds_per_step": self.seconds_per_step,
        }
