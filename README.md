# impactset

Dependency-graph test impact analysis that learns the dynamic couplings a static import parser cannot see, so it selects a small slice of the test suite per commit without silently dropping regressions.

## Problem

Running the whole test suite on every change is slow and expensive, so teams reach for test impact analysis: given the files a commit touched, run only the tests that could be affected. The usual way to compute "could be affected" is the static import graph. If a test does not import, directly or transitively, any changed module, skip it.

That works until it does not. Real regressions travel along couplings the import parser never sees:

- dependency injection and service registries wired at runtime,
- plugin and entry-point discovery,
- configuration-driven dispatch,
- serialized fixtures and golden files,
- monkeypatching in tests.

None of these are `import` statements, so a static selector treats the tests that exercise them as unaffected and skips them. The suite goes green, the regression ships. The failure is silent, which is the worst property a test selector can have.

## What it does

impactset combines two signals:

1. A static import dependency graph, parsed from the source with `ast` (no code execution). This gives the cheap, always-available approximation of what each test covers.
2. A co-change model learned from commit history. For every past commit it records which modules were edited and which tests failed, then estimates the probability that a test fails given a module was changed. Couplings that never appear as imports still show up here, because the tests failed together in the past.

A test is selected when its static cover intersects the change set, or when a changed module has historically driven it to fail above a calibrated affinity threshold. The threshold is tuned on a held-out slice of history to hold a target recall floor, so cost is traded for a guaranteed regression-catch rate rather than guessed at.

The result is a selector that runs a small fraction of the suite while catching almost every regression, including the ones static analysis misses.

## Why it is interesting

Most open test-impact tools stop at the static graph and inherit its blind spot. The novelty here is treating the static graph as an incomplete prior and correcting it with the failure history that every repository already produces for free. The co-change model needs no coverage instrumentation, no tracing, and no model inference. It is counting, with Laplace smoothing. The calibration step turns the usual vague "it selects fewer tests" claim into a recall floor you set explicitly.

## Architecture

FigJam board: https://www.figma.com/board/sJsBrnNCOrVQwRaRMVZwCS

The diagram shows the two input paths (source tree into the static import graph, commit history into the co-change model), the threshold calibrator, and how the selector fuses both to emit the impacted test set for a CI runner.

```mermaid
graph TD
  A["Change set"] --> S["TestSelector"]
  G["Static import graph"] --> S
  H["Co-change model (from history)"] --> S
  T["Calibrated threshold"] --> S
  S --> B["static_tia: cover intersects change"]
  S --> C["impactset: static plus learned couplings"]
  B --> O["Selected tests"]
  C --> O
```

## Results

![Before vs After](docs/before_after.png)

The metric is tests executed per commit versus regressions caught, measured over 500 evaluation commits on a synthetic repository of 120 modules and 200 tests, with 34 hidden dynamic dependencies deliberately kept out of the static graph. Ground truth comes from a fault oracle: a fault in a changed module fails exactly the tests whose true dependency cover reaches it. The co-change model is trained on a separate 600-commit history and the threshold is calibrated on a third disjoint slice, so no evaluation data leaks into training.

Baseline (run all): 100 percent of tests, 100 percent of regressions caught. Static graph only: 12.0 percent of tests but only 76.4 percent of regressions caught, letting 3702 regressions escape across the run because they travelled along dynamic dependencies. impactset: 15.7 percent of tests and 99.7 percent of regressions caught, with 46 escapes. In other words, impactset cuts test execution by 84.3 percent relative to running everything, while recovering nearly all of the recall that static analysis silently loses, for about 3.7 percentage points more tests than the static selector.

The numbers above are read straight from `docs/metrics.json`, which is written by `demo.py` on every run.

## How to run

Install dependencies and run the experiment:

```
pip install -r requirements.txt
python demo.py
```

This writes `docs/metrics.json` and `docs/before_after.png` and prints the per-strategy summary.

Run the unit tests:

```
python -m pytest -q
```

Run static selection on a real Python package (the tool parsing actual imports, including relative ones):

```
python cli.py --root . --changed impactset.depgraph
```

## Example outputs

Summary printed by `python demo.py`:

```
config:
  modules: 120
  tests: 200
  static_edges: 193
  hidden_dynamic_edges: 34
  train_commits: 600
  eval_commits: 500
  calibrated_threshold: 0.85
  target_recall: 0.98

results (catch_rate / mean_selected_fraction):
  run_all     catch=100.0%  tests=100.0%  escaped=0
  static_tia  catch= 76.4%  tests= 12.0%  escaped=3702
  impactset   catch= 99.7%  tests= 15.7%  escaped=46
```

Static selection on impactset's own source:

```
$ python cli.py --root . --changed impactset.depgraph
changed: impactset.depgraph
selected 1 of 1 tests (100.0% of suite):
  tests.test_selector
```

The test module depends on `impactset.depgraph` transitively through the package, so a change to it correctly selects the test.
