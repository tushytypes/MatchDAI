# Injected scenarios

WBS 2.1.3. Owner: Alessio Martucci. Last update: 28/12/2026.

We inject 9 scenarios on purpose: 8 faults (F1 to F8) and the O3 drift (D1). They are fixed before the detectors are built. After the merge, they change only through a plan revision.

## Rules

We run the season twice, with the same frozen configuration:

- **Clean replay:** nothing injected. It measures O1, O2, O6 and the false alarms.
- **Injected replay:** all 9 scenarios. It measures O3 and O4.

What the words mean:

- **Detected:** the alert named in the table fires by its deadline. For the faults, the deadline is the same gameweek cycle. Other alerts do not count.
- **Handled:** the response named in the table is in the log, and the next gameweek runs normally.
- **Wrong recommendation:** a published team that breaks the FPL rules, or that uses a rejected batch or impossible predictions. A valid team that scores few points is not wrong.

A rejected batch is quarantined and never used. The replay API sends a correct copy at the next cycle, so no gameweek is lost. An old team can be published again, but it must be marked as not updated.

A script compares the logs with `configs/scenarios.yaml` and prints pass or fail for each scenario.

## Scenarios

| ID | Gameweek | What we inject | Expected alert | Expected response |
| --- | --- | --- | --- | --- |
| F1 | 2 | The results are delivered twice | Data gate, freshness | Second copy quarantined, first one kept |
| F2 | First retraining | The new model is trained on shuffled points | Promotion rejected | Production model stays |
| F3 | 6 | Column `minutes` renamed to `mins` | Data gate, format | Batch quarantined, last valid data used |
| F4 | 8 | Midfielders' points +20%, not declared in the scoring rules | Data gate, consistency | Batch quarantined, last valid data used |
| F5 | 10 | The API answers 503 until the deadline | API unavailable | Last valid team published |
| F6 | 12 | Predictions of the 3 most selected footballers set to missing, -50 and 999 | Prediction out of range | Those 3 use the form baseline |
| F7 | 14 | Team budget set to 50.0, too low for any valid team | No valid team found | Last valid team published |
| F8 | 16 | Ownership (`selected`) multiplied by 0.25 | PSI on ownership | Logged only, no retraining |
| D1 | 19 to 38 | Midfielders' points +20%, declared in the scoring rules (O3) | Page-Hinkley on midfielders, by gameweek 22 | Retraining as soon as the guard allows |

F1 is built in Sprint 1 (task 2.1.4), the others in Sprint 4 (task 2.1.5). Gameweeks 17 and 18 stay free of faults, so nothing disturbs the start of the drift.

## The O3 drift (D1)

- **What changes:** midfielders' `total_points` are multiplied by 1.2 when positive, bonus included. Decimals are kept, because rounding would turn +20% into about +14.5%.
- **Why midfielders:** on 2024/25, their points vary least from week to week, so the rise is easiest to see.
- **How it passes the data gate:** `configs/scoring_rules.yaml` declares the rise as a rule change from gameweek 19, and the gate checks the points against those rules, with no tolerance. F4 is the same rise without the declaration, and must be rejected.
- **Who knows about it:** only the data gate reads the scoring rules. The model, the detectors and the retraining job do not.
- **Detector input:** actual minus predicted points, with its sign, averaged each gameweek over midfielders with at least one appearance in the previous 5 gameweeks, the same filter used for the MAE.
- **Delay:** gameweek of the alert minus 19. The target is 3 or less, so gameweek 22 at the latest. If the same alert also fires in the clean replay between gameweeks 19 and 22, O3 is not met.
- **Restart:** the detector restarts after it fires, otherwise it would keep firing every gameweek until the end of the season. A retraining on its own does not restart it, because a scheduled one could hide the drift.
