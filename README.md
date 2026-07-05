# Ripple

LLM-augmented test impact analysis with flaky-aware CI scheduling — free and
open source.

Ripple decides which tests actually need to run for a given code change,
instead of running your whole suite on every push.

## Why

Static dependency-graph test impact analysis already exists in open source
(see [Chisel](https://github.com/IronAdamant/Chisel)). What's missing:

- A **semantic fallback** that catches test relevance from non-import
  relationships (config, prompt templates, schema migrations) using an LLM,
  invoked only where static analysis can't explain a change.
- A **free, CI-native gate**: a GitHub Action with PR-comment explainability
  and flaky-aware scheduling (auto-rerun new/flaky tests, defer expensive
  low-risk tests to nightly). Commercial tools (Launchable, Sealights,
  Develocity) do this, priced for enterprise teams.

Ripple aims to be the free, small-team version of that combination.

## Status

Early / pre-alpha. Layer 1 (static import-graph analysis) works end to end.
See `CLAUDE.md` for architecture, scope, and build order.

## Install

```bash
pip install -e ".[dev]"
ripple analyze --base main          # human-readable report
ripple analyze --base main --json   # machine-readable, for CI
ripple analyze --base main --verbose  # show the full import chain per test
```

## Development

This project is built in layers — see `CLAUDE.md` for the full plan:

1. Static dependency graph (no AI)
2. LLM semantic fallback for non-import relationships
3. Flaky-aware test scheduling
4. GitHub Action + PR comment explainability

## License

MIT — see `LICENSE`.
