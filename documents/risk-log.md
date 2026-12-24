# Risk Log

WBS 1.2.2. Owner: Alessio Martucci. Last update: 23/12/2026.

We go through this list at every sprint review. Anyone can add a risk, with the next ID and an owner.

**Likelihood** and **Impact**: Low, Medium or High. **Status**: Open (could happen), Happened (we are dealing with it), Closed.

| ID | Risk | Likelihood | Impact | What we do about it | Owner | Status |
|---|---|---|---|---|---|---|
| R1 | Sprint 1 and 2 are short because of the holidays (26/12 to 2/1), so the data pipeline (M2) could be delayed | High | High | Build the replay API, the data gate and the baselines first, and only one injected scenario. If we are still late, follow the cut order in the proposal | Alessio | Open |
| R2 | FPL's expected points (xP) may not have been available before the deadline, and are all zero in 27 of the 38 gameweeks of 2025/26 | - | Low | Leave xP out of the features and of the MAE comparison. No KPI depends on it | Giovanni | Happened |
| R3 | The source data has gaps (gameweek 7 of 2022/23 is already missing) or changes while we work | Medium | Medium | Pin the dataset to one commit and keep a clean copy on W&B. "Last 5 gameweeks" means the last 5 played, even if a number is missing. The data gate rejects incomplete batches | Giovanni | Open |
| R4 | Results of a gameweek leak into its own features, so the model looks better than it is | Medium | High | Features for gameweek n only use data up to n-1. Leakage tests run in CI from Sprint 1 | Francesco | Open |
| R5 | The model does not beat the form baseline by 10% (O1) | Medium | High | Score the baselines in Sprint 1 so we know the target early. Look at the error per position, especially defenders, who score more under the 2025/26 rules. Try other models without changing the two-step structure | Giovanni | Open |
| R6 | Detectors fire too often, or miss the drift we inject (O3, O4) | Medium | High | Tune the thresholds on 2024/25 only. Fix the scenarios before building the detectors. Count false alarms per layer | Giovanni | Open |
| R7 | Monitoring does not beat plain retraining every 4 gameweeks (O6) | Medium | Medium | Keep the scheduled-only run as a fair comparison. If monitoring is no better, report it and explain why | Alessio | Open |
| R8 | Full season replays take too long and eat the Sprint 5 buffer (at 10 minutes per gameweek, one season is over 6 hours) | Medium | High | Measure the cycle time from Sprint 3. Run the first full replay in Sprint 4 and leave the long ones running overnight | Alessio | Open |
| R9 | The stack works on one laptop but not on the others, or someone cannot get into W&B | Medium | Medium | Everyone runs Docker Compose and opens the W&B project before the end of Sprint 0. CI uses W&B offline | Francesco | Open |
| R10 | API keys or raw data end up in the public repository | Low | High | `.env` and `data/raw/` are in `.gitignore`. Check the changed files in every review. If a key leaks, revoke it straight away | Francesco | Open |
| R11 | One of us is unavailable for a few days | Medium | High | Open small pull requests, often. Someone else reviews every PR, so at least two people know each part. If you will be away, tell the team as early as possible | Alessio | Open |
