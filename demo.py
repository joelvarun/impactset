"""Run the impactset experiment end to end and produce the results artifacts.

Pipeline:
  1. Build a synthetic repo with a static import graph plus hidden dynamic edges.
  2. Generate a commit history and train the co-change model on it.
  3. Calibrate the impactset affinity threshold to a target recall floor.
  4. Evaluate run_all, static_tia, and impactset on a fresh change stream.
  5. Write docs/metrics.json and render docs/before_after.png.

Every number in the README comes from this script. Nothing is hand-entered.
"""

import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from impactset import CoChangeModel, TestSelector
from impactset.synth import SyntheticRepo
from impactset.metrics import evaluate

DOCS = os.path.join(os.path.dirname(__file__), "docs")


def main():
    os.makedirs(DOCS, exist_ok=True)

    repo = SyntheticRepo(n_modules=120, n_layers=6, n_tests=200,
                         dynamic_edge_frac=0.18, seed=7)

    # Split history: train the model on one slice, calibrate on another, then
    # evaluate on a third, disjoint change stream. No leakage across splits.
    train_hist = repo.generate_history(n_commits=600)
    calib_changes = repo.sample_change_stream(300)
    eval_changes = repo.sample_change_stream(500)

    model = CoChangeModel(alpha=1.0).fit(train_hist)

    selector = TestSelector(repo.static_graph, repo.test_entries,
                            cochange=model, threshold=0.5)
    chosen_thr = selector.calibrate_threshold(
        calib_changes, repo.true_failing_tests, target_recall=0.98)

    total = len(repo.test_entries)
    strategies = {
        "run_all": selector.run_all,
        "static_tia": selector.static_tia,
        "impactset": selector.impactset,
    }
    results = {}
    for name, fn in strategies.items():
        results[name] = evaluate(
            lambda c, fn=fn: fn(c).selected,
            eval_changes, repo.true_failing_tests, total)

    n_static_edges = sum(len(repo.static_graph.imports_of(m)) for m in repo.modules)
    summary = {
        "config": {
            "modules": repo.n_modules,
            "tests": total,
            "static_edges": n_static_edges,
            "hidden_dynamic_edges": len(repo.dynamic_edges),
            "train_commits": len(train_hist),
            "eval_commits": len(eval_changes),
            "calibrated_threshold": round(chosen_thr, 3),
            "target_recall": 0.98,
        },
        "results": results,
    }

    with open(os.path.join(DOCS, "metrics.json"), "w") as f:
        json.dump(summary, f, indent=2)

    render_chart(results, summary["config"])
    print_report(summary)


def render_chart(results, config):
    order = ["run_all", "static_tia", "impactset"]
    labels = ["Run all\n(baseline)", "Static graph\nonly", "impactset\n(graph + history)"]
    caught = [results[k]["catch_rate"] * 100 for k in order]
    cost = [results[k]["mean_selected_fraction"] * 100 for k in order]

    x = range(len(order))
    width = 0.38
    fig, ax = plt.subplots(figsize=(9, 5.2))
    bars_cost = ax.bar([i - width / 2 for i in x], cost, width,
                       label="Tests executed (lower is better)", color="#c05a3a")
    bars_catch = ax.bar([i + width / 2 for i in x], caught, width,
                        label="Regressions caught (higher is better)", color="#2f6f57")

    ax.set_ylabel("Percent")
    ax.set_title("impactset: CI cost versus regressions caught")
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels)
    ax.set_ylim(0, 112)
    ax.legend(loc="upper center", ncol=2, frameon=False)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    for bars in (bars_cost, bars_catch):
        for b in bars:
            ax.annotate(f"{b.get_height():.0f}%",
                        xy=(b.get_x() + b.get_width() / 2, b.get_height()),
                        xytext=(0, 3), textcoords="offset points",
                        ha="center", va="bottom", fontsize=9)

    cap = ("Static graph analysis alone misses regressions that travel along "
           "dynamic dependencies; impactset relearns them from history.")
    fig.text(0.5, 0.005, cap, ha="center", fontsize=8.5, color="#444")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    out = os.path.join(DOCS, "before_after.png")
    fig.savefig(out, dpi=130)
    plt.close(fig)
    print(f"wrote {out}")


def print_report(summary):
    c = summary["config"]
    r = summary["results"]
    print("\nconfig:")
    for k, v in c.items():
        print(f"  {k}: {v}")
    print("\nresults (catch_rate / mean_selected_fraction):")
    for name in ["run_all", "static_tia", "impactset"]:
        m = r[name]
        print(f"  {name:11s} catch={m['catch_rate']*100:5.1f}%  "
              f"tests={m['mean_selected_fraction']*100:5.1f}%  "
              f"escaped={m['regressions_escaped']}")


if __name__ == "__main__":
    main()
