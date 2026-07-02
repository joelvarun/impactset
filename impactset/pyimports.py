"""Build a DependencyGraph from a real Python package by parsing import statements.

This makes impactset usable on an actual repository, not only the synthetic
benchmark. It walks a package directory, parses each file with the ast module
(no code execution), and records intra-package imports as edges. Third-party and
standard-library imports are ignored because they are not part of the graph you
select tests over.
"""

import ast
import os


def _module_name(root, path):
    rel = os.path.relpath(path, root)
    rel = rel[:-3] if rel.endswith(".py") else rel
    parts = rel.replace(os.sep, ".").split(".")
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def build_graph_from_package(root, package_prefix=None):
    """Return (DependencyGraph, test_entries) for a Python source tree.

    root is the directory to scan. Modules named like tests (containing "test")
    are returned as test entries mapped to the modules they import, everything
    else becomes an ordinary graph node. package_prefix restricts edges to
    imports that start with that prefix; when None it is inferred from the files.
    """
    from .depgraph import DependencyGraph

    files = []
    for dirpath, _dirs, names in os.walk(root):
        for n in names:
            if n.endswith(".py"):
                files.append(os.path.join(dirpath, n))

    names = {p: _module_name(root, p) for p in files}
    known = set(names.values())
    if package_prefix is None:
        tops = {m.split(".")[0] for m in known if m}
        package_prefix = tuple(tops)
    else:
        package_prefix = (package_prefix,)

    graph = DependencyGraph()
    for m in known:
        graph.add_module(m)

    test_entries = {}
    for path, mod in names.items():
        is_package = os.path.basename(path) == "__init__.py"
        raw = _parse_imports(path, package_prefix, mod, is_package)
        # Map each imported name onto the nearest module that exists in this tree.
        imports = {_resolve(i, known) for i in raw}
        imports = {i for i in imports if i}
        is_test = "test" in os.path.basename(path).lower()
        if is_test:
            test_entries[mod] = sorted(imports)
        else:
            for tgt in imports:
                graph.add_edge(mod, tgt)
    return graph, test_entries


def _resolve(imported, known):
    """Map an imported name onto the nearest known module (handles from-imports
    that reference a symbol inside a module)."""
    if imported in known:
        return imported
    parts = imported.split(".")
    while parts:
        parts = parts[:-1]
        cand = ".".join(parts)
        if cand in known:
            return cand
    return None


def _abs_from_relative(module, is_package, level, submodule):
    """Resolve a relative import (from .x import y) to an absolute module name."""
    parts = module.split(".")
    if not is_package:
        parts = parts[:-1]           # step from the module up to its package
    if level > 1:                    # each extra dot climbs one more package
        parts = parts[: -(level - 1)] if level - 1 <= len(parts) else []
    if submodule:
        parts = parts + submodule.split(".")
    return ".".join(parts)


def _parse_imports(path, prefixes, module, is_package):
    try:
        with open(path, "r", encoding="utf-8") as f:
            tree = ast.parse(f.read(), filename=path)
    except (SyntaxError, UnicodeDecodeError):
        return set()
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith(prefixes):
                    found.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level and node.level > 0:
                name = _abs_from_relative(module, is_package, node.level, node.module)
                if name.startswith(prefixes):
                    found.add(name)
            elif node.module and node.module.startswith(prefixes):
                found.add(node.module)
    return found
