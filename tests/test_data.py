import sys
from unittest.mock import MagicMock

import pandas as pd
import pytest
import yaml

from src import data

# Invented rows: Alpha is repeated, Boss is a manager, Beta plays twice in GW1.
RAW = pd.DataFrame(
    [
        ("Alpha", "DEF", 1, 10, 2),
        ("Alpha", "DEF", 1, 10, 2),
        ("Boss", "AM", 1, 10, 5),
        ("Beta", "MID", 1, 10, 3),
        ("Beta", "MID", 1, 11, 3),
    ],
    columns=["name", "position", "GW", "fixture", "total_points"],
)


def test_managers_are_removed():
    assert "AM" not in set(data.clean(RAW)["position"])


def test_repeated_rows_are_removed():
    assert (data.clean(RAW)["name"] == "Alpha").sum() == 1


def test_double_gameweek_stays_as_two_rows():
    beta = data.clean(RAW).query("name == 'Beta'")
    assert list(beta["fixture"]) == [10, 11]


def test_download_uses_pinned_commit_and_labels_seasons(monkeypatch):
    urls = []

    def fake_read_csv(url, **kwargs):
        urls.append(url)
        return RAW.copy()

    monkeypatch.setattr(data.pd, "read_csv", fake_read_csv)
    df = data.download("abc123", ["2022-23", "2023-24"])

    assert all("/abc123/" in url for url in urls)
    assert list(df["season"].unique()) == ["2022-23", "2023-24"]


def test_report_counts_dropped_rows():
    raw = RAW.assign(season="2022-23")
    report = data.cleaning_report(raw, data.clean(raw))
    assert report.loc["2022-23"].to_dict() == {
        "raw": 5,
        "managers": 1,
        "duplicates": 1,
        "clean": 3,
    }


CONFIG = {
    "vaastav_commit": "abc123",
    "seasons": ["2022-23"],
    "download_timeout": 60,
    "output": "data/raw/clean.csv",
    "report": "data/raw/cleaning_report.csv",
    "wandb_project": "test-project",
    "artifact_name": "test-artifact",
}


@pytest.fixture
def project(monkeypatch, tmp_path):
    """Temporary project folder where download and upload are replaced by mocks."""
    (tmp_path / "configs").mkdir()
    (tmp_path / "configs" / "data.yaml").write_text(yaml.safe_dump(CONFIG))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(data.socket, "setdefaulttimeout", MagicMock())
    download = MagicMock(return_value=RAW.assign(season="2022-23"))
    monkeypatch.setattr(data, "download", download)
    monkeypatch.setattr(data, "upload", MagicMock())
    return tmp_path


def test_main_saves_the_clean_data(project):
    data.main([])

    data.download.assert_called_once_with("abc123", ["2022-23"])
    data.upload.assert_not_called()
    assert len(pd.read_csv(project / CONFIG["output"])) == 3
    assert (project / CONFIG["report"]).exists()


def test_upload_option_uploads_the_clean_data(project):
    data.main(["--upload"])
    data.upload.assert_called_once_with(data.Path(CONFIG["output"]), CONFIG)


def test_mistyped_option_fails(project):
    with pytest.raises(SystemExit):
        data.main(["--uplod"])
    data.download.assert_not_called()


def test_upload_records_settings_and_git_commit(monkeypatch):
    wandb = MagicMock()
    monkeypatch.setitem(sys.modules, "wandb", wandb)
    monkeypatch.setattr(data, "git", lambda *a: "" if a[0] == "status" else "c0ffee")
    data.upload("clean.csv", CONFIG)

    wandb.init.assert_called_once_with(project="test-project", job_type="data")
    wandb.Artifact.assert_called_once_with(
        "test-artifact", type="dataset", metadata={**CONFIG, "git_commit": "c0ffee"}
    )
    artifact = wandb.Artifact.return_value
    artifact.add_file.assert_called_once_with("clean.csv")
    run = wandb.init.return_value.__enter__.return_value
    run.log_artifact.assert_called_once_with(artifact)


def test_upload_refuses_uncommitted_changes(monkeypatch):
    wandb = MagicMock()
    monkeypatch.setitem(sys.modules, "wandb", wandb)
    monkeypatch.setattr(data, "git", lambda *a: " M src/data.py")
    with pytest.raises(SystemExit):
        data.upload("clean.csv", CONFIG)
    wandb.init.assert_not_called()
