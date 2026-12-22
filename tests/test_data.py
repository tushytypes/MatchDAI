import pandas as pd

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


def test_main_saves_the_clean_data(monkeypatch, tmp_path):
    (tmp_path / "configs").mkdir()
    (tmp_path / "configs" / "data.yaml").write_text(
        "{vaastav_commit: abc123, seasons: [2022-23], output: data/raw/clean.csv}"
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(data.sys, "argv", ["data"])
    monkeypatch.setattr(data, "download", lambda *_: RAW.assign(season="2022-23"))
    data.main()

    assert len(pd.read_csv(tmp_path / "data" / "raw" / "clean.csv")) == 3
