"""Data gate validation checks: format, completeness, and ranges (WBS 2.3.1)."""

import logging
import math
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import yaml

from src import data

logger = logging.getLogger(__name__)

INTEGER_COLUMNS = {"GW", "element", "fixture", "code"}
STRING_COLUMNS = {"season", "name", "position", "team", "kickoff_time"}
BOOL_COLUMNS = {"was_home"}


@dataclass(frozen=True)
class GateResult:
    """Outcome of validating one gameweek table batch."""

    passed: bool
    table: str
    season: str
    gw: int
    alert: str | None = None
    response: str | None = None
    errors: tuple[str, ...] = ()
    quarantine_path: Path | None = None


def _is_numeric_non_bool(series: pd.Series) -> bool:
    return bool(
        pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)
    )


def _is_string_series(series: pd.Series) -> bool:
    non_null = series.dropna()
    if non_null.empty:
        return bool(
            pd.api.types.is_string_dtype(series) or pd.api.types.is_object_dtype(series)
        )
    return all(isinstance(v, str) for v in non_null)


class DataGate:
    """Validates before/after batches and quarantines failures without mutation."""

    def __init__(self, config: dict, columns: dict | None = None):
        self.config = config
        self.columns = data.load_columns() if columns is None else columns

    @classmethod
    def from_config(
        cls,
        path: Path | str,
        columns: dict | None = None,
    ) -> "DataGate":
        return cls(yaml.safe_load(Path(path).read_text()), columns=columns)

    def _required_columns(self, table: str, season: str) -> list[str]:
        if table == "before":
            return [*self.columns["key"], *self.columns["before"]]
        if table == "after":
            cols = [*self.columns["key"], *self.columns["after"]]
            if season in self.config["defensive_seasons"]:
                cols.extend(self.columns["defensive"])
            return cols
        raise ValueError(f"Unknown table '{table}'. Expected 'before' or 'after'.")

    def _fail(
        self,
        df: pd.DataFrame,
        table: str,
        season: str,
        gw: int,
        kind: str,
        errors: list[str],
    ) -> GateResult:
        alert = self.config["alerts"][kind]
        response = self.config["response"]
        quarantine_dir = Path(self.config["quarantine_dir"])
        quarantine_dir.mkdir(parents=True, exist_ok=True)
        path = quarantine_dir / f"{season}_gw{gw}_{table}_{alert}.csv"
        df.to_csv(path, index=False)
        logger.error(
            "alert=%s response=%s season=%s gw=%s table=%s path=%s details=%s",
            alert,
            response,
            season,
            gw,
            table,
            path,
            "; ".join(errors),
        )
        return GateResult(
            passed=False,
            table=table,
            season=season,
            gw=gw,
            alert=alert,
            response=response,
            errors=tuple(errors),
            quarantine_path=path,
        )

    def _check_format(self, df: pd.DataFrame, required: list[str]) -> list[str]:
        missing = [col for col in required if col not in df.columns]
        if missing:
            return [f"missing columns: {missing}"]

        errors: list[str] = []
        key_cols = set(self.columns["key"])
        for col in required:
            series = df[col]
            if col in key_cols and series.isna().any():
                continue
            if col in BOOL_COLUMNS:
                if not pd.api.types.is_bool_dtype(series):
                    errors.append(f"{col} must be bool, got {series.dtype}")
            elif col in INTEGER_COLUMNS:
                if not (
                    pd.api.types.is_integer_dtype(series)
                    and not pd.api.types.is_bool_dtype(series)
                ):
                    errors.append(f"{col} must be integer, got {series.dtype}")
            elif col in STRING_COLUMNS:
                if not _is_string_series(series):
                    errors.append(f"{col} must be string, got {series.dtype}")
            elif col == "opponent_team":
                continue
            elif not _is_numeric_non_bool(series):
                errors.append(f"{col} must be numeric, got {series.dtype}")
        return errors

    def _check_completeness(
        self,
        df: pd.DataFrame,
        table: str,
        required: list[str],
        expected_fixtures: set[int] | None,
    ) -> list[str]:
        errors: list[str] = []
        for col in required:
            if df[col].isna().any():
                errors.append(f"{col} contains missing values")

        if expected_fixtures is not None:
            present = {int(x) for x in df["fixture"].dropna().unique()}
            missing_fixtures = sorted(expected_fixtures - present)
            if missing_fixtures:
                errors.append(f"missing fixtures: {missing_fixtures}")

        if table == "before":
            for fixture_id, group in df.groupby("fixture", sort=True):
                sides = set(group["was_home"].dropna().astype(bool))
                if sides != {True, False}:
                    errors.append(f"fixture {int(fixture_id)} is missing a side")
        return errors

    def _check_ranges(
        self,
        df: pd.DataFrame,
        table: str,
        required: list[str],
    ) -> list[str]:
        errors: list[str] = []
        numeric_cols = [
            c
            for c in required
            if c not in STRING_COLUMNS
            and c not in BOOL_COLUMNS
            and c != "opponent_team"
        ]
        for col in numeric_cols:
            if not _is_numeric_non_bool(df[col]):
                continue
            if any(not math.isfinite(float(v)) for v in df[col].dropna()):
                errors.append(f"{col} contains non-finite values")

        for col, bounds in self.config.get("ranges", {}).items():
            if col not in df.columns:
                continue
            series = df[col].dropna()
            if "min" in bounds and (series < bounds["min"]).any():
                errors.append(f"{col} has values below {bounds['min']}")
            if "max" in bounds and (series > bounds["max"]).any():
                errors.append(f"{col} has values above {bounds['max']}")

        if table == "before" and "position" in df.columns:
            allowed = set(self.config.get("allowed_positions", []))
            bad_pos = sorted(set(df["position"].dropna().unique()) - allowed)
            if bad_pos:
                errors.append(f"unexpected positions: {bad_pos}")
        return errors

    def validate(
        self,
        df: pd.DataFrame,
        table: str,
        season: str,
        gw: int,
        expected_fixtures: set[int] | None = None,
    ) -> GateResult:
        required = self._required_columns(table, season)
        if df.empty:
            return self._fail(df, table, season, gw, "completeness", ["empty batch"])

        format_errors = self._check_format(df, required)
        if format_errors:
            return self._fail(df, table, season, gw, "format", format_errors)

        null_keys = [
            f"{col} contains missing values"
            for col in self.columns["key"]
            if df[col].isna().any()
        ]
        if null_keys:
            return self._fail(df, table, season, gw, "completeness", null_keys)

        comp_errors = self._check_completeness(df, table, required, expected_fixtures)
        if comp_errors:
            return self._fail(df, table, season, gw, "completeness", comp_errors)

        range_errors = self._check_ranges(df, table, required)
        if range_errors:
            return self._fail(df, table, season, gw, "range", range_errors)

        return GateResult(passed=True, table=table, season=season, gw=gw)
