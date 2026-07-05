# Ripple

LLM-augmented test impact analysis with flaky-aware CI scheduling — free and
open source.

Ripple decides which tests actually need to run for a given code change,
instead of running your whole suite on every push.

## Why

Static dependency-graph test impact analysis already exists in open source.
What's missing:

- A **semantic fallback** that catches test relevance from non-import
  relationships (config, prompt templates, schema migrations) using an LLM,
  invoked only where static analysis can't explain a change.
- A **free, CI-native gate**: a GitHub Action with PR-comment explainability
  and flaky-aware scheduling (auto-rerun new/flaky tests, defer expensive
  low-risk tests to nightly). Commercial tools do this, priced for
  enterprise teams.

Ripple aims to be the free, small-team version of that combination.

## Status

Early / pre-alpha. Layers 1, 3, and 4 (static import-graph analysis,
flaky-aware scheduling, and CI integration) work end to end.

## Install

```bash
pip install -e ".[dev]"

# Layer 1 -- which tests does a change actually affect?
ripple analyze --base main            # human-readable report
ripple analyze --base main --json     # machine-readable, for CI
ripple analyze --base main --verbose  # show the full import chain per test

# Layer 3 -- run tests with flaky-aware scheduling
ripple run tests/                     # records history, reruns new/flaky tests
ripple run tests/ --expensive tests/test_slow.py --defer-expensive
ripple history                        # local flaky-test summary

# Layer 4 -- combine both: run only what's impacted, write a PR comment
ripple run --impacted --base main --comment-file comment.md
```

The GitHub Action in `.github/workflows/ripple.yml` wires this into PRs:
runs only impacted tests (falling back to the full suite if a change isn't
explainable by the static graph), and posts one PR comment that it updates
in place on every push instead of piling up duplicates.

## Development

This project is built in layers:

1. Static dependency graph (no AI) -- done
2. LLM semantic fallback for non-import relationships
3. Flaky-aware test scheduling -- done
4. GitHub Action + PR comment explainability -- done

## License

MIT — see `LICENSE`.
