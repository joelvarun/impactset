"""Evaluation metrics for a test-selection strategy.

recall     fraction of truly-failing tests that were selected (regressions
           caught). A missed failing test is an escaped regression, the thing
           test selection must not do.
selected   fraction of the suite executed (CI cost proxy: wall time and money
           scale with tests run).
"""


def recall(selected, truth):
    if not truth:
        return 1.0
    return len(set(selected) & set(truth)) / len(truth)


def selected_fraction(selected, total_tests):
    return len(selected) / total_tests if total_tests else 0.0


def evaluate(selector_fn, change_stream, truth_fn, total_tests):
    """Average recall and selected-fraction of a strategy over a change stream.

    selector_fn maps a change set to a selected-test set.
    truth_fn maps a change set to its true failing-test set.
    Commits with no true failures are skipped for recall but still counted for
    the selected-fraction average, matching what CI actually pays.
    """
    recalls = []
    fracs = []
    caught = 0
    escaped = 0
    for change in change_stream:
        truth = truth_fn(change)
        sel = selector_fn(change)
        fracs.append(selected_fraction(sel, total_tests))
        if truth:
            recalls.append(recall(sel, truth))
            hit = len(set(sel) & set(truth))
            caught += hit
            escaped += len(truth) - hit
    return {
        "mean_recall": sum(recalls) / len(recalls) if recalls else 1.0,
        "mean_selected_fraction": sum(fracs) / len(fracs) if fracs else 0.0,
        "regressions_caught": caught,
        "regressions_escaped": escaped,
        "catch_rate": caught / (caught + escaped) if (caught + escaped) else 1.0,
        "evaluated_commits": len(fracs),
    }
