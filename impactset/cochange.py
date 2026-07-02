"""Co-change model: learn module-to-test failure affinity from commit history.

Static import graphs are incomplete. Real regressions travel along edges the
import parser never sees: dynamic dispatch, dependency injection, plugin
registries, config-driven wiring, monkeypatching, serialized fixtures. Those
couplings do not appear in `import` statements but they do appear in history:
when module m is edited, test t fails, over and over.

This model estimates P(test t fails | module m in the change set) from a log of
past commits and their observed test failures, with Laplace smoothing so a
single coincidence does not dominate.
"""

from collections import defaultdict


class CoChangeModel:
    def __init__(self, alpha=1.0):
        # alpha is the Laplace smoothing strength (pseudo-counts).
        self.alpha = float(alpha)
        self._changed = defaultdict(int)              # m -> commits that touched m
        self._co_fail = defaultdict(lambda: defaultdict(int))  # m -> t -> co-fail count
        self._tests = set()
        self._commits = 0

    def fit(self, history):
        """Train on history.

        history is an iterable of (changed_modules, failing_tests) pairs, where
        each element is a set/list of names. Returns self for chaining.
        """
        for changed, failing in history:
            self._commits += 1
            failing = set(failing)
            self._tests |= failing
            for m in set(changed):
                self._changed[m] += 1
                row = self._co_fail[m]
                for t in failing:
                    row[t] += 1
        return self

    def affinity(self, module, test):
        """Smoothed P(test fails | this module was changed)."""
        changed = self._changed.get(module, 0)
        co = self._co_fail.get(module, {}).get(test, 0)
        # Two outcomes per observation (fail / not-fail) -> 2*alpha in denominator.
        return (co + self.alpha) / (changed + 2.0 * self.alpha)

    def score(self, change_set, test):
        """Failure likelihood for a test given a multi-module change.

        A test is suspicious if any single changed module has historically driven
        it to fail, so we take the max affinity across the change set.
        """
        best = 0.0
        for m in change_set:
            a = self.affinity(m, test)
            if a > best:
                best = a
        return best

    @property
    def tests(self):
        return set(self._tests)

    @property
    def observed_commits(self):
        return self._commits
