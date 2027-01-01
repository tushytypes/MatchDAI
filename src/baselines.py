"""Last-gameweek and form baselines, scored walk-forward (WBS 3.2).

uv run python -m src.baselines          print the errors
uv run python -m src.baselines --log    also log the run on W&B
"""

import argparse
from pathlib import Path

import pandas as pd
import yaml

from src import data

NAMES = ["last_gameweek", "form"]


def predict(before, after, season, gw, form_gameweeks):
    """Both baselines for every footballer with a match in `gw`, indexed by code.

    `appeared` says if he played at least a minute in the gameweeks used by `form`.
    """
    before, after = data.as_of(before, after, season, gw)
    results = data.gameweek_results(before, after, season)
    window = results.groupby("code").tail(form_gameweeks).groupby("code")
    history = pd.DataFrame(
        {
            "last_gameweek": results.groupby("code")["total_points"].last(),
            "form": window["total_points"].mean(),
            "appeared": window["minutes"].sum() > 0,
        }
    )

    now = before[(before["season"] == season) & (before["GW"] == gw)]
    out = now.drop_duplicates("code").set_index("code")[["position"]].join(history)
    average = results.groupby("position")["total_points"].mean()
    for name in NAMES:
        out[name] = out[name].fillna(out["position"].map(average))
    out["appeared"] = out["appeared"].eq(True)
    return out


def walk_forward(before, after, season, form_gameweeks):
    """Predictions and real points of the footballers who count in every MAE."""
    codes = before[[*data.load_columns()["key"], "code"]]
    results = after[after["season"] == season].merge(codes)
    weeks = []
    for gw, week in results.groupby("GW"):
        predictions = predict(before, after, season, gw, form_gameweeks)
        points = week.groupby("code")["total_points"].sum().rename("points")
        weeks.append(predictions.join(points).assign(GW=gw))
    scored = pd.concat(weeks).reset_index()
    return scored[scored["appeared"]].reset_index(drop=True)


def errors(scored):
    """MAE and RMSE of each baseline, overall and per position."""
    groups = {"all": scored, **dict(list(scored.groupby("position")))}
    table = {}
    for group, rows in groups.items():
        table[group] = {"rows": len(rows)}
        for name in NAMES:
            error = rows["points"] - rows[name]
            table[group][f"{name}_mae"] = error.abs().mean()
            table[group][f"{name}_rmse"] = (error**2).mean() ** 0.5
    return pd.DataFrame(table).T


def log(table, config):
    import wandb

    config = {**config, "git_commit": data.git("rev-parse", "HEAD")}
    with wandb.init(
        project=config["wandb_project"], job_type="baselines", config=config
    ) as run:
        run.summary.update(
            {f"{g}/{k}": v for g, row in table.iterrows() for k, v in row.items()}
        )


def main(argv=None):
    parser = argparse.ArgumentParser(description="Score the baselines.")
    parser.add_argument("--log", action="store_true", help="also log the run on W&B")
    args = parser.parse_args(argv)

    config = yaml.safe_load(Path("configs/data.yaml").read_text())
    config |= yaml.safe_load(Path("configs/baselines.yaml").read_text())
    before, after = data.split(config["output"])
    scored = walk_forward(before, after, config["season"], config["form_gameweeks"])
    table = errors(scored)
    print(table.round(3))
    if args.log:
        log(table, config)


if __name__ == "__main__":
    main()
