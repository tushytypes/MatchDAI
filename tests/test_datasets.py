"""Upload of a collected gameweek to W&B (WBS 2.4.2)."""

import sys
from unittest.mock import MagicMock

import pytest
import yaml

from src import data, datasets

ARGS = ["--season", "2025-26", "--gw", "14", "--replay", "injected"]


@pytest.fixture
def wandb(monkeypatch, tmp_path):
    """Temporary project with an empty folder of accepted files and a fake W&B."""
    (tmp_path / "configs").mkdir()
    settings = {
        "data": {"wandb_project": "test-project", "artifact_name": "fpl-clean"},
        "ingestion": {
            "output_dir": "collected",
            "gate_config": "configs/data_gate.yaml",
        },
        "data_gate": {"ranges": {"minutes": {"max": 130}}},
    }
    for name, values in settings.items():
        (tmp_path / "configs" / f"{name}.yaml").write_text(yaml.safe_dump(values))
    (tmp_path / "collected").mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(data, "git", lambda *a: "" if a[0] == "status" else "c0ffee")
    fake = MagicMock()
    monkeypatch.setitem(sys.modules, "wandb", fake)
    return fake


def test_gameweek_is_stored_with_its_tag_settings_and_commit(wandb):
    for table in ("before", "after"):
        (datasets.Path("collected") / f"2025-26_gw14_{table}.csv").touch()
    datasets.main(ARGS)

    assert wandb.Artifact.call_args.args == ("fpl-2025-26",)
    metadata = wandb.Artifact.call_args.kwargs["metadata"]
    assert metadata["wandb_project"] == "test-project"
    assert metadata["git_commit"] == "c0ffee"
    assert metadata["replay"] == "injected"
    assert metadata["data_gate"] == {"ranges": {"minutes": {"max": 130}}}
    artifact = wandb.Artifact.return_value
    files = [call.args[0] for call in artifact.add_file.call_args_list]
    assert files == [
        "collected/2025-26_gw14_before.csv",
        "collected/2025-26_gw14_after.csv",
    ]
    run = wandb.init.return_value.__enter__.return_value
    run.log_artifact.assert_called_once_with(artifact, aliases=["injected-gw14"])


def test_gameweek_without_both_accepted_tables_is_not_uploaded(wandb):
    (datasets.Path("collected") / "2025-26_gw14_before.csv").touch()
    with pytest.raises(SystemExit, match="gw14_after"):
        datasets.main(ARGS)
    wandb.init.assert_not_called()
