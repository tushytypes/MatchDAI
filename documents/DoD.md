Definition of Done

A task is done when it meets every point below. A sprint is done when its milestone is shown at the sprint review; unfinished tasks go back to the backlog.

1. Another team member has reviewed the pull request and merged it into main.
2. The task's tests and the leakage tests (from Sprint 1) pass in CI. For Section 7 components, the test was committed before the code.
3. Settings and thresholds are kept in YAML files, not written inside the code.
4. Any new dataset or model is stored in W&B with its version, settings, and Git commit.
5. For data tasks, the resulting dataset passes the data gate.
6. For model tasks, the model is registered and passes the model checks.
7. The matching section of the project documents is updated.
8. The work is shown and accepted at the sprint review.
