"""Synthetic repository, commit history, and ground-truth fault model.

Everything measured in this project comes from a controlled experiment, so the
recall numbers are real, not asserted. The generator builds:

  1. A layered import DAG of application modules (the static graph a parser sees).
  2. A set of hidden dynamic edges added on top: real dependencies that never
     appear as `import` statements (dependency injection, plugin loading, config
     wiring). The union is the TRUE dependency graph.
  3. A test suite, each test rooted at one entry module.
  4. A commit history. Each commit edits a few modules; a regression is a fault
     in one changed module, and it fails exactly the tests whose TRUE cover
     reaches that module.

Static test selection only sees graph (1). The co-change model learns signal
about the hidden edges (2) from the failure history. That gap is the entire
point of the experiment.
"""

import numpy as np

from .depgraph import DependencyGraph


class SyntheticRepo:
    def __init__(self, n_modules=120, n_layers=6, n_tests=200,
                 dynamic_edge_frac=0.18, seed=7):
        self.rng = np.random.default_rng(seed)
        self.n_modules = n_modules
        self.n_layers = n_layers
        self.n_tests = n_tests
        self.dynamic_edge_frac = dynamic_edge_frac

        self.modules = [f"m{ i:03d}" for i in range(n_modules)]
        self._layer = {}
        self.static_graph = DependencyGraph()
        self.true_graph = DependencyGraph()
        self.dynamic_edges = []
        self.test_entries = {}

        self._build_layers()
        self._build_static_edges()
        self._build_dynamic_edges()
        self._build_tests()

    def _build_layers(self):
        # Assign each module to a layer; imports only go to deeper layers, which
        # keeps the static graph acyclic like a healthy codebase.
        layer_ids = self.rng.integers(0, self.n_layers, size=self.n_modules)
        for name, lid in zip(self.modules, layer_ids):
            self._layer[name] = int(lid)

    def _deeper(self, name):
        lid = self._layer[name]
        return [m for m in self.modules if self._layer[m] > lid]

    def _build_static_edges(self):
        for name in self.modules:
            self.static_graph.add_module(name)
            self.true_graph.add_module(name)
            deeper = self._deeper(name)
            if not deeper:
                continue
            k = int(self.rng.integers(1, 4))  # 1..3 imports per module
            k = min(k, len(deeper))
            for tgt in self.rng.choice(deeper, size=k, replace=False):
                self.static_graph.add_edge(name, tgt)
                self.true_graph.add_edge(name, tgt)

    def _build_dynamic_edges(self):
        # Hidden couplings: present in the true graph, absent from the static one.
        n_static = sum(len(self.static_graph.imports_of(m)) for m in self.modules)
        n_dyn = max(1, int(n_static * self.dynamic_edge_frac))
        added = 0
        guard = 0
        while added < n_dyn and guard < n_dyn * 50:
            guard += 1
            a = self.modules[int(self.rng.integers(0, self.n_modules))]
            deeper = self._deeper(a)
            if not deeper:
                continue
            b = deeper[int(self.rng.integers(0, len(deeper)))]
            if b in self.static_graph.imports_of(a):
                continue
            self.true_graph.add_edge(a, b)
            self.dynamic_edges.append((a, b))
            added += 1

    def _build_tests(self):
        # Root each test at a shallow module so its cover is a realistic slice.
        shallow = [m for m in self.modules if self._layer[m] <= self.n_layers // 2]
        if not shallow:
            shallow = self.modules
        for i in range(self.n_tests):
            entry = shallow[int(self.rng.integers(0, len(shallow)))]
            self.test_entries[f"t{ i:03d}"] = [entry]
        # Precompute true cover per test for the fault oracle.
        self._true_cover = {
            t: self.true_graph.static_cover(e) for t, e in self.test_entries.items()
        }

    def true_failing_tests(self, change_set):
        """Ground-truth failing tests for a change: a fault in any changed module
        fails every test whose TRUE cover reaches it."""
        change = set(change_set)
        return {t for t, cover in self._true_cover.items() if cover & change}

    def sample_change(self, max_files=3):
        k = int(self.rng.integers(1, max_files + 1))
        idx = self.rng.choice(self.n_modules, size=k, replace=False)
        return {self.modules[i] for i in idx}

    def generate_history(self, n_commits=400):
        """A log of (changed_modules, failing_tests) using the true fault oracle."""
        history = []
        for _ in range(n_commits):
            change = self.sample_change()
            history.append((change, self.true_failing_tests(change)))
        return history

    def sample_change_stream(self, n):
        return [self.sample_change() for _ in range(n)]
