"""Internal dependency resolution and cycle detection."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from .models import ImportRecord


def path_to_module(path: str) -> str:
    parts = list(Path(path).with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def resolve_import(
    source_module: str,
    source_path: str,
    imported: ImportRecord,
) -> str:
    name = imported.get("module", "")
    level = imported.get("level", 0)

    if imported.get("type") != "from_import" or level <= 0:
        return name

    if Path(source_path).name == "__init__.py":
        parts = source_module.split(".")
    else:
        parts = source_module.split(".")[:-1]

    remove = level - 1
    if remove >= len(parts) and remove:
        return ""
    if remove:
        parts = parts[:-remove]

    if name:
        parts.extend(name.split("."))
    return ".".join(parts)


def find_targets(
    imported_name: str,
    module_paths: dict[str, str],
) -> set[str]:
    targets = set()
    if not imported_name:
        return targets
    if imported_name in module_paths:
        targets.add(imported_name)
    prefix = imported_name + "."
    for mod in module_paths:
        if mod.startswith(prefix):
            targets.add(mod)
    return targets


def analyze_dependencies(
    modules: list[dict],
    module_paths: dict[str, str],
) -> list[dict]:
    edges = set()

    for mod in modules:
        source_mod = mod["module"]
        for imp in mod.get("imports", []):
            # Skip deeply nested (function-local) imports for architecture edges
            scope = imp.get("scope", "")
            if scope and "." in scope:
                continue

            resolved = resolve_import(source_mod, mod["path"], imp)
            targets = find_targets(resolved, module_paths)

            if imp.get("type") == "from_import":
                for name in imp.get("names", []):
                    if name == "*":
                        continue
                    candidate = f"{resolved}.{name}" if resolved else name
                    targets.update(find_targets(candidate, module_paths))

            for target_mod in targets:
                target_path = module_paths[target_mod]
                if target_path == mod["path"]:
                    continue
                edges.add(
                    (
                        mod["path"],
                        target_path,
                        target_mod,
                        imp["line"],
                    )
                )

    return [
        {
            "source": s,
            "target": t,
            "module": m,
            "line": line,
        }
        for s, t, m, line in sorted(edges)
    ]


def detect_cycles(dependencies: list[dict], all_paths: list[str]) -> list[dict]:
    """Kosaraju strongly connected components."""
    graph: dict[str, set[str]] = defaultdict(set)
    reverse: dict[str, set[str]] = defaultdict(set)

    for p in all_paths:
        graph[p]
        reverse[p]

    for dep in dependencies:
        graph[dep["source"]].add(dep["target"])
        reverse[dep["target"]].add(dep["source"])

    visited: set[str] = set()
    order: list[str] = []

    for start in sorted(graph):
        if start in visited:
            continue
        visited.add(start)
        stack = [(start, iter(sorted(graph[start])))]
        while stack:
            node, neighbors = stack[-1]
            try:
                nb = next(neighbors)
                if nb not in visited:
                    visited.add(nb)
                    stack.append((nb, iter(sorted(graph[nb]))))
            except StopIteration:
                order.append(node)
                stack.pop()

    visited.clear()
    components: list[list[str]] = []

    for start in reversed(order):
        if start in visited:
            continue
        comp = []
        stack = [start]
        visited.add(start)
        while stack:
            node = stack.pop()
            comp.append(node)
            for nb in sorted(reverse[node]):
                if nb not in visited:
                    visited.add(nb)
                    stack.append(nb)
        components.append(sorted(comp))

    cycles = []
    for comp in components:
        if len(comp) > 1:
            cycles.append(
                {
                    "modules": comp,
                    "size": len(comp),
                    "type": "circular_dependency",
                }
            )
        elif comp:
            node = comp[0]
            if node in graph[node]:
                cycles.append(
                    {
                        "modules": comp,
                        "size": 1,
                        "type": "self_reference",
                    }
                )
    return cycles
