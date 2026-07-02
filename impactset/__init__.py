"""impactset: dependency-graph test impact analysis with co-change learning.

The public surface is intentionally small. Build a DependencyGraph, attach a
test-to-entry-module map, optionally train a CoChangeModel on commit history,
then ask a TestSelector which tests a given change set should run.
"""

from .depgraph import DependencyGraph
from .cochange import CoChangeModel
from .selector import TestSelector, SelectionResult

__all__ = [
    "DependencyGraph",
    "CoChangeModel",
    "TestSelector",
    "SelectionResult",
]

__version__ = "0.1.0"
