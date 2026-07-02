"""Static import dependency graph and reachability queries.

An edge (a, b) means module a imports module b, so a depends on b. If b is
edited, every module that transitively imports b may be affected. A test
exercises the transitive set of modules reachable by following import edges
downward from its entry module (its "coverage" in the static approximation).
"""

from collections import deque


class DependencyGraph:
    """Directed import graph over module names.

    Edges point from importer to imported: add_edge("app.api", "app.db") means
    app.api imports app.db.
    """

    def __init__(self):
        self._out = {}   # module -> set of modules it imports (dependencies)
        self._in = {}    # module -> set of modules that import it (dependents)

    def add_module(self, name):
        self._out.setdefault(name, set())
        self._in.setdefault(name, set())

    def add_edge(self, importer, imported):
        self.add_module(importer)
        self.add_module(imported)
        self._out[importer].add(imported)
        self._in[imported].add(importer)

    @property
    def modules(self):
        return list(self._out.keys())

    def imports_of(self, module):
        return set(self._out.get(module, ()))

    def dependents_of(self, module):
        return set(self._in.get(module, ()))

    def descendants(self, module):
        """All modules reachable by following import edges downward from module.

        This is the static coverage set: what a test rooted at `module` touches.
        The module itself is included.
        """
        return self._reach(module, self._out)

    def ancestors(self, module):
        """All modules that transitively import `module` (its blast radius)."""
        return self._reach(module, self._in)

    def _reach(self, start, adj):
        seen = {start}
        q = deque([start])
        while q:
            cur = q.popleft()
            for nxt in adj.get(cur, ()):  # noqa: SIM118
                if nxt not in seen:
                    seen.add(nxt)
                    q.append(nxt)
        return seen

    def static_cover(self, entry_modules):
        """Union of descendants over a set of entry modules.

        entry_modules is what a test imports at top level. The returned set is
        the modules the test statically depends on.
        """
        cover = set()
        for m in entry_modules:
            cover |= self.descendants(m)
        return cover
