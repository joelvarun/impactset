"""Unit tests for the graph, co-change model, and selection strategies."""

from impactset import DependencyGraph, CoChangeModel, TestSelector
from impactset.synth import SyntheticRepo
from impactset.metrics import recall


def build_small_graph():
    g = DependencyGraph()
    #  api -> service -> db
    #  api -> util
    g.add_edge("api", "service")
    g.add_edge("service", "db")
    g.add_edge("api", "util")
    return g


def test_descendants_are_transitive():
    g = build_small_graph()
    assert g.descendants("api") == {"api", "service", "db", "util"}
    assert g.descendants("service") == {"service", "db"}
    assert g.descendants("db") == {"db"}


def test_ancestors_are_blast_radius():
    g = build_small_graph()
    assert g.ancestors("db") == {"db", "service", "api"}
    assert g.ancestors("util") == {"util", "api"}


def test_static_tia_selects_by_cover():
    g = build_small_graph()
    entries = {"t_api": ["api"], "t_service": ["service"]}
    sel = TestSelector(g, entries)
    # A change to db reaches both tests (both cover db transitively).
    assert sel.static_tia({"db"}).selected == {"t_api", "t_service"}
    # A change to util reaches only the api test.
    assert sel.static_tia({"util"}).selected == {"t_api"}


def test_cochange_affinity_increases_with_cooccurrence():
    model = CoChangeModel(alpha=1.0)
    history = [({"x"}, {"t1"})] * 10 + [({"x"}, set())] * 0
    model.fit(history)
    # x always failed t1, never anything else.
    assert model.affinity("x", "t1") > model.affinity("x", "t2")
    assert model.affinity("x", "t1") > 0.8


def test_impactset_recovers_dynamic_dependency():
    # Static graph has no edge from the test's entry to the changed module, but
    # history shows they fail together. impactset must still select the test.
    g = DependencyGraph()
    g.add_edge("entry", "shared")  # test covers entry, shared
    entries = {"t_dyn": ["entry"]}
    # 'hidden' is never in the static cover of t_dyn.
    model = CoChangeModel(alpha=1.0).fit([({"hidden"}, {"t_dyn"})] * 20)
    sel = TestSelector(g, entries, cochange=model, threshold=0.5)
    assert sel.static_tia({"hidden"}).selected == set()
    assert "t_dyn" in sel.impactset({"hidden"}).selected


def test_impactset_beats_static_recall_on_synthetic_repo():
    repo = SyntheticRepo(n_modules=60, n_tests=80, seed=3)
    model = CoChangeModel(alpha=1.0).fit(repo.generate_history(300))
    sel = TestSelector(repo.static_graph, repo.test_entries,
                       cochange=model, threshold=0.4)
    static_recalls, impact_recalls = [], []
    for change in repo.sample_change_stream(120):
        truth = repo.true_failing_tests(change)
        if not truth:
            continue
        static_recalls.append(recall(sel.static_tia(change).selected, truth))
        impact_recalls.append(recall(sel.impactset(change).selected, truth))
    static_mean = sum(static_recalls) / len(static_recalls)
    impact_mean = sum(impact_recalls) / len(impact_recalls)
    assert impact_mean >= static_mean
    assert impact_mean > 0.9
