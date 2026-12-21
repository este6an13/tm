# TM

Research codebase on stochastic modelling of Bogotá's BRT system (TransMilenio). The goal is results rigorous enough to publish, so correctness, traceability and reproducibility matter more than speed. See `README.md` for the research questions and current findings.

Before writing or changing code, read:

- `docs/coding-style.md`: the conventions to follow so new code matches the existing code.
- `docs/codebase-organization.md`: where things live, how data flows, and how to add a new analysis.

## Working here

- Run scripts as modules from the repo root: `uv run python -m src.eda.day_type`, `uv run python -m src.data.pipeline`.
- Every analysis answers one explicit question. Statistical choices (metrics, thresholds, sampling, what to exclude) are the user's decisions: explain the trade-off and recommend, don't decide silently.
- Anything that changes an analysis's output belongs in its `params_dict`, so artifact hashes stay honest.
- Leave changes uncommitted for the user to review unless asked to commit.
- When a convention in the docs no longer fits, propose the change and update the doc with it, rather than diverging quietly.
