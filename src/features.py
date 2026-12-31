"""Model features, the same function for training and serving (WBS 2.4.1)."""

import pandas as pd

from src import data

KEY = data.load_columns()["key"]
TARGETS = ["total_points", "minutes"]


def team_strength(before, after, matches):
    """Average goal difference of each team over its last matches."""
    sides = before.drop_duplicates(["season", "fixture", "was_home"])
    played = sides.merge(after[[*KEY, "team_h_score", "team_a_score"]], on=KEY)
    difference = played["team_h_score"] - played["team_a_score"]
    played["difference"] = difference.where(played["was_home"], -difference)
    played = played.sort_values(["season", "GW", "fixture"])
    last = played.groupby("team").tail(matches)
    return last.groupby("team")["difference"].mean()


def build(before, after, season, gw, config):
    """Features of `gw`, one row per footballer per match."""
    before, after = data.as_of(before, after, season, gw)
    now = before[(before["season"] == season) & (before["GW"] == gw)]
    results = data.gameweek_results(before, after, season)
    recent = after[after["season"].isin(results["season"].unique())]
    strength = team_strength(before, recent, config["strength_matches"])

    out = now[[*KEY, "code", "position"]].reset_index(drop=True)
    out["home"] = now["was_home"].astype(int).values
    out["matches_in_gw"] = out.groupby("code")["fixture"].transform("size")
    out["price"] = now["value"].values
    out["selected"] = now["selected"].values
    out["net_transfers"] = now["transfers_balance"].values

    teams = now.drop_duplicates(["fixture", "was_home"])
    teams = teams.set_index(["fixture", "was_home"])["team"]
    opponents = teams.reindex(zip(now["fixture"], ~now["was_home"]))
    out["opponent_strength"] = opponents.map(strength).values
    # Promoted teams have no history: treat them like the three weakest teams
    weakest = strength.nsmallest(3).mean()
    out["opponent_strength"] = out["opponent_strength"].fillna(weakest)

    average = results.groupby("position")[TARGETS].mean()
    for n in config["form_gameweeks"]:
        window = results.groupby("code").tail(n).groupby("code")[TARGETS].mean()
        for name, column in {"form": "total_points", "minutes": "minutes"}.items():
            new = out["position"].map(average[column])
            out[f"{name}_{n}"] = out["code"].map(window[column]).fillna(new)
    return out


def training_rows(before, after, season, gw, config):
    """Features and results of every gameweek before `gw`.

    The first gameweek in the data is left out: it has no history.
    """
    known = data.as_of(before, after, season, gw)[1]
    weeks = known[["season", "GW"]].drop_duplicates().sort_values(["season", "GW"])
    rows = [build(before, after, s, w, config) for s, w in weeks.values[1:]]
    return pd.concat(rows, ignore_index=True).merge(known[[*KEY, *TARGETS]], on=KEY)
