"""Test selection strategies and a calibrated threshold picker.

Three strategies, all answering "given this change set, which tests do I run?":

  run_all      Run the whole suite. Full recall, full cost. The baseline.
  static_tia   Run every test whose static import cover intersects the change.
               Cheap and available everywhere, but blind to dynamic couplings,
               so it silently drops regressions that travel off the import graph.
  impactset    static_tia augmented with history-learned dynamic couplings. A
               test is added when a changed module has historically failed it
               above a calibrated affinity threshold, even with no static edge.

impactset is a strict superset of static_tia here, so its recall is never lower;
the point is that it recovers the dynamic-dependency regressions static analysis
cannot see, for a small, bounded number of extra tests rather than the whole
suite.
"""

from dataclasses import dataclass


@dataclass
class SelectionResult:
    selected: set
    strategy: str

    def fraction(self, total_tests):
        return len(self.selected) / total_tests if total_tests else 0.0


class TestSelector:
    __test__ = False  # this is the selector API, not a pytest test case

    def __init__(self, graph, test_entries, cochange=None, threshold=0.5):
        """
        graph        a DependencyGraph.
        test_entries dict test_name -> iterable of entry module names.
        cochange     a fitted CoChangeModel, required for impactset.
        threshold    affinity above which a dynamic coupling is trusted.
        """
        self.graph = graph
        self.test_entries = {t: set(e) for t, e in test_entries.items()}
        self.cochange = cochange
        self.threshold = threshold
        # Precompute each test's static cover once.
        self._cover = {
            t: graph.static_cover(entries) for t, entries in self.test_entries.items()
        }

    @property
    def all_tests(self):
        return set(self.test_entries.keys())

    def run_all(self, change_set):
        return SelectionResult(set(self.all_tests), "run_all")

    def static_tia(self, change_set):
        change = set(change_set)
        sel = {t for t, cover in self._cover.items() if cover & change}
        return SelectionResult(sel, "static_tia")

    def impactset(self, change_set):
        if self.cochange is None:
            raise ValueError("impactset requires a fitted CoChangeModel")
        change = set(change_set)
        sel = set(self.static_tia(change).selected)
        for t in self.all_tests:
            if t in sel:
                continue
            if self.cochange.score(change, t) >= self.threshold:
                sel.add(t)
        return SelectionResult(sel, "impactset")

    def calibrate_threshold(self, calib_changes, truth_fn, target_recall=0.98,
                            grid=None):
        """Pick the highest threshold that still meets target recall on calib data.

        Higher threshold means fewer tests, so we want the largest threshold whose
        mean recall over the calibration commits is at least target_recall. This
        trades cost for a recall floor without ever touching the evaluation set.

        calib_changes is a list of change sets, truth_fn maps a change set to its
        true failing-test set. Returns the chosen threshold and records it.
        """
        if grid is None:
            grid = [i / 100.0 for i in range(5, 100, 5)]
        best = grid[0]
        for thr in sorted(grid):
            self.threshold = thr
            recalls = []
            for change in calib_changes:
                truth = truth_fn(change)
                if not truth:
                    continue
                sel = self.impactset(change).selected
                recalls.append(len(sel & truth) / len(truth))
            mean_recall = sum(recalls) / len(recalls) if recalls else 1.0
            if mean_recall >= target_recall:
                best = thr
            else:
                break
        self.threshold = best
        return best
