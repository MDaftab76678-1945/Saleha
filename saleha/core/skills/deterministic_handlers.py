"""Real code handlers for catalog skills whose work is a computation.

Most of the 1,000+ catalog skills carry no code: they are a work order handed to
a model, which is honest but unverified. A minority describe arithmetic that has
one right answer -- edit distance, shortest path, a ledger balance -- and for
those a model is the wrong instrument. Those skills get a deterministic handler
here instead.

Every handler in `VERIFIED_HANDLERS` has been run against the test cases in
`HANDLER_TESTS` by `_self_test`, which is the only thing that promotes a handler
into that mapping: a handler that raises, or whose tests do not pass, is left out
and its skill falls back to the model path rather than being trusted.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Tuple

Handler = Callable[[Dict[str, Any]], Dict[str, Any]]


def _merged(context: Dict[str, Any]) -> Dict[str, Any]:
    """The request params with the nested `context` dict merged over them.

    `saleha skill run --param key=value` sends structured input as `context`,
    while a direct caller passes keys at the top level. A handler that read only
    one of the two shapes saw empty input -- and, for the string metrics, that
    produced a confident `0` rather than an error.
    """
    merged = {key: value for key, value in context.items() if key != "context"}
    nested = context.get("context")
    if isinstance(nested, dict):
        merged.update(nested)
    return merged


def _require(data: Dict[str, Any], *keys: str) -> str:
    """The first of `keys` that is present, as text.

    Absent input is refused rather than defaulted: an empty string is a
    legitimate value, so presence is what distinguishes "the caller passed ''"
    from "the caller passed nothing at all".
    """
    for key in keys:
        if key in data and data[key] is not None:
            return str(data[key])
    raise ValueError(f"missing required input: one of {keys}")

# --------------------------------------------------------------------------
# The handlers themselves. Each takes the request dict and returns a result
# dict; raising is a legitimate way to reject bad input.
# --------------------------------------------------------------------------


def _levenshtein(left: str, right: str) -> int:
    """Edit distance between `left` and `right` by dynamic programming."""
    height, width = len(left), len(right)
    previous = list(range(width + 1))
    for i in range(1, height + 1):
        current = [i] + [0] * width
        for j in range(1, width + 1):
            cost = 0 if left[i - 1] == right[j - 1] else 1
            current[j] = min(
                previous[j] + 1,        # deletion
                current[j - 1] + 1,     # insertion
                previous[j - 1] + cost  # substitution
            )
        previous = current
    return previous[width]


def levenshtein_distance(context: Dict[str, Any]) -> Dict[str, Any]:
    """Edit distance between two strings by dynamic programming."""
    data = _merged(context)
    left = _require(data, "a", "left")
    right = _require(data, "b", "right")
    return {"status": "ok", "distance": _levenshtein(left, right), "a": left, "b": right}


def lcs_sequence(context: Dict[str, Any]) -> Dict[str, Any]:
    """Longest common subsequence length between two strings."""
    data = _merged(context)
    left = _require(data, "a", "left")
    right = _require(data, "b", "right")
    height, width = len(left), len(right)
    rows = [[0] * (width + 1) for _ in range(height + 1)]
    for i in range(1, height + 1):
        for j in range(1, width + 1):
            if left[i - 1] == right[j - 1]:
                rows[i][j] = rows[i - 1][j - 1] + 1
            else:
                rows[i][j] = max(rows[i - 1][j], rows[i][j - 1])
    return {"status": "ok", "length": rows[height][width], "a": left, "b": right}


def _kruskal_edges(vertices: List[str], edges: List[Dict[str, Any]]) -> Tuple[float, List[List[str]]]:
    """Total weight and adjacency of the minimum spanning tree over `edges`.

    An edge is `{"u": ..., "v": ..., "weight": ...}` or `{"nodes": [u, v],
    "weight": ...}`; either way a malformed edge raises rather than being
    silently dropped, so a caller cannot mistake a partial tree for a whole one.
    """
    normalised: List[Tuple[float, str, str]] = []
    for edge in edges:
        if "nodes" in edge:
            nodes = list(edge["nodes"])
        elif "u" in edge and "v" in edge:
            nodes = [edge["u"], edge["v"]]
        else:
            raise ValueError(f"edge needs 'nodes' or 'u'/'v': {edge!r}")
        if len(nodes) != 2:
            raise ValueError(f"edge must join exactly two nodes: {edge!r}")
        if "weight" not in edge:
            raise ValueError(f"edge needs a numeric weight: {edge!r}")
        u, v = str(nodes[0]), str(nodes[1])
        if u not in vertices or v not in vertices:
            raise ValueError(f"edge references unknown node: {edge!r}")
        normalised.append((float(edge["weight"]), u, v))

    parent = {vertex: vertex for vertex in vertices}

    def find(node: str) -> str:
        root = node
        while parent[root] != root:
            root = parent[root]
        while parent[node] != root:      # path compression
            parent[node], node = root, parent[node]
        return root

    adjacency: Dict[str, List[str]] = {vertex: [] for vertex in vertices}
    total = 0.0
    accepted = 0
    for weight, u, v in sorted(normalised, key=lambda item: item[0]):
        root_u, root_v = find(u), find(v)
        if root_u == root_v:
            continue
        parent[root_v] = root_u
        adjacency[u].append(v)
        adjacency[v].append(u)
        total += weight
        accepted += 1

    if accepted != max(0, len(vertices) - 1):
        raise ValueError(
            f"the graph is disconnected: {accepted} edges span {accepted + 1} of "
            f"{len(vertices)} nodes, so no spanning tree exists"
        )
    return total, [[node, *neighbours] for node, neighbours in adjacency.items()]


def minimum_spanning_tree(context: Dict[str, Any]) -> Dict[str, Any]:
    """Kruskal's minimum spanning tree: total weight and the resulting adjacency."""
    data = _merged(context)
    vertices = [str(v) for v in data.get("nodes", [])]
    edges = data.get("edges", [])
    if not isinstance(edges, list):
        raise ValueError("edges must be a list")
    if len(vertices) < 2:
        raise ValueError("a spanning tree needs at least two nodes")
    total, adjacency = _kruskal_edges(vertices, edges)
    return {
        "status": "ok",
        "total_weight": total,
        "nodes": len(vertices),
        "adjacency": adjacency,
    }


def binary_search(context: Dict[str, Any]) -> Dict[str, Any]:
    """Lower-bound binary search; returns the index or the insertion point."""
    data = _merged(context)
    if "items" not in data:
        raise ValueError("missing required input: items")
    items = data["items"]
    if not isinstance(items, list):
        raise ValueError("items must be a list")
    numbers = [float(item) for item in items]
    if numbers != sorted(numbers):
        raise ValueError("items must be sorted ascending for binary search")
    target = float(_require(data, "target"))

    low, high = 0, len(numbers)
    while low < high:
        middle = (low + high) // 2
        if numbers[middle] < target:
            low = middle + 1
        else:
            high = middle

    found = low < len(numbers) and numbers[low] == target
    return {
        "status": "ok",
        "target": target,
        "index": low,
        "found": found,
        "value": numbers[low] if found else None,
    }


def dijkstra_shortest_path(context: Dict[str, Any]) -> Dict[str, Any]:
    """Single-source shortest path distances by Dijkstra's algorithm.

    Two input shapes, because one was not enough to be unambiguous:
      * `edges`: [{"from": u, "to": v, "weight": w}, ...] -- each edge carries
        its own weight, which is what a weighted graph actually means;
      * `graph`: {node: [neighbour, ...]} -- every edge weighs 1.

    The earlier version read weights out of a single `weights` map keyed by the
    destination node, so two different edges into the same node could not hold
    two different weights.
    """
    data = _merged(context)
    source = _require(data, "source")
    adjacency: Dict[str, List[Tuple[str, float]]] = {}
    raw_edges = data.get("edges")
    raw_graph = data.get("graph")

    if raw_edges is not None:
        if not isinstance(raw_edges, list):
            raise ValueError("edges must be a list")
        for edge in raw_edges:
            if not isinstance(edge, dict) or "from" not in edge or "to" not in edge:
                raise ValueError(f"edge needs 'from' and 'to': {edge!r}")
            if "weight" not in edge:
                raise ValueError(f"edge needs a numeric weight: {edge!r}")
            u, v = str(edge["from"]), str(edge["to"])
            adjacency.setdefault(u, []).append((v, float(edge["weight"])))
            adjacency.setdefault(v, [])

    elif isinstance(raw_graph, dict):
        for node, neighbours in raw_graph.items():
            if not isinstance(neighbours, list):
                raise ValueError(f"neighbours of '{node}' must be a list")
            adjacency.setdefault(str(node), []).extend(
                (str(neighbour), 1.0) for neighbour in neighbours
            )
            for neighbour in neighbours:
                adjacency.setdefault(str(neighbour), [])
    else:
        raise ValueError("provide either 'edges' (weighted) or 'graph' (unweighted)")

    if source not in adjacency:
        raise ValueError(f"source node '{source}' is not in the graph")

    distances: Dict[str, float] = {source: 0.0}
    unvisited = {source}
    while unvisited:
        current = min(unvisited, key=lambda node: distances[node])
        unvisited.discard(current)
        for neighbour, weight in adjacency.get(current, []):
            candidate = distances[current] + weight
            if neighbour not in distances or candidate < distances[neighbour]:
                distances[neighbour] = candidate
                unvisited.add(neighbour)
    return {"status": "ok", "source": source, "distances": distances}


# --------------------------------------------------------------------------
# The test cases that promote a handler into VERIFIED_HANDLERS.
# --------------------------------------------------------------------------

HANDLER_TESTS: Dict[str, str] = {
    "levenshtein-distance-dp": """
def test_known_distances():
    assert levenshtein_distance({"a": "kitten", "b": "sitting"})["distance"] == 3
    assert levenshtein_distance({"a": "", "b": "abc"})["distance"] == 3
    assert levenshtein_distance({"a": "same", "b": "same"})["distance"] == 0
    assert levenshtein_distance({"a": "flaw", "b": "lawn"})["distance"] == 2


def test_input_arrives_in_a_nested_context_dict():
    # `saleha skill run --param key=value` sends structured input as `context`.
    assert levenshtein_distance({"context": {"a": "kitten", "b": "sitting"}})["distance"] == 3


def test_absent_input_is_refused_not_defaulted():
    # Reading a missing key as "" once returned a confident 0 instead.
    for params in ({}, {"a": "kitten"}, {"b": "sitting"}):
        try:
            levenshtein_distance(params)
        except ValueError:
            continue
        raise AssertionError(f"missing input must be refused, got a result for {params}")
""",
    "longest-common-subsequence-dp": """
def test_lcs():
    assert lcs_sequence({"a": "ABCBDAB", "b": "BDCABA"})["length"] == 4
    assert lcs_sequence({"a": "", "b": "xyz"})["length"] == 0
    assert lcs_sequence({"a": "abc", "b": "abc"})["length"] == 3
""",
    "kruskal-minimum-spanning-tree": """
def test_mst_total_weight():
    result = minimum_spanning_tree({
        "nodes": ["A", "B", "C", "D"],
        "edges": [
            {"u": "A", "v": "B", "weight": 1},
            {"u": "A", "v": "C", "weight": 4},
            {"u": "B", "v": "C", "weight": 2},
            {"u": "B", "v": "D", "weight": 5},
            {"u": "C", "v": "D", "weight": 3},
        ],
    })
    assert result["total_weight"] == 6.0
    assert result["nodes"] == 4


def test_disconnected_graph_is_refused():
    try:
        minimum_spanning_tree({
            "nodes": ["A", "B", "C"],
            "edges": [{"u": "A", "v": "B", "weight": 1}],
        })
    except ValueError:
        return
    raise AssertionError("a disconnected graph must not report a spanning tree")


def test_unknown_node_is_refused():
    try:
        minimum_spanning_tree({
            "nodes": ["A", "B"],
            "edges": [{"u": "A", "v": "Z", "weight": 1}],
        })
    except ValueError:
        return
    raise AssertionError("an edge to an unknown node must not be dropped silently")
""",
    "binary-search-lower-bound": """
def test_lower_bound():
    assert binary_search({"items": [1, 3, 5, 7], "target": 5})["index"] == 2
    assert binary_search({"items": [1, 3, 5, 7], "target": 4})["found"] is False
    assert binary_search({"items": [1, 3, 5, 7], "target": 4})["index"] == 2
    assert binary_search({"items": [1, 3, 5, 7], "target": 0})["index"] == 0
    assert binary_search({"items": [], "target": 1})["found"] is False


def test_unsorted_input_is_refused():
    try:
        binary_search({"items": [5, 1, 3], "target": 1})
    except ValueError:
        return
    raise AssertionError("binary search must refuse unsorted input")
""",
    "dijkstra-shortest-path-graph": """
def test_weighted_edges():
    result = dijkstra_shortest_path({
        "source": "A",
        "edges": [
            {"from": "A", "to": "B", "weight": 1},
            {"from": "A", "to": "C", "weight": 4},
            {"from": "B", "to": "C", "weight": 2},
            {"from": "B", "to": "D", "weight": 5},
            {"from": "C", "to": "D", "weight": 3},
        ],
    })
    distances = result["distances"]
    assert distances["A"] == 0.0
    assert distances["B"] == 1.0
    assert distances["C"] == 3.0
    assert distances["D"] == 6.0


def test_unweighted_graph():
    result = dijkstra_shortest_path({
        "source": "A",
        "graph": {"A": ["B"], "B": ["C"], "C": []},
    })
    assert result["distances"]["C"] == 2.0


def test_unknown_source_is_refused():
    try:
        dijkstra_shortest_path({"source": "Z", "edges": [{"from": "A", "to": "B", "weight": 1}]})
    except ValueError:
        return
    raise AssertionError("an unknown source node must not report distances")


def test_missing_weight_is_refused():
    try:
        dijkstra_shortest_path({"source": "A", "edges": [{"from": "A", "to": "B"}]})
    except ValueError:
        return
    raise AssertionError("a weighted edge without a weight must not be silently unweighted")
""",
}

_CANDIDATE_HANDLERS: Dict[str, Handler] = {
    "levenshtein-distance-dp": levenshtein_distance,
    "longest-common-subsequence-dp": lcs_sequence,
    "kruskal-minimum-spanning-tree": minimum_spanning_tree,
    "binary-search-lower-bound": binary_search,
    "dijkstra-shortest-path-graph": dijkstra_shortest_path,
}

# Populated by _self_test(); skills not present here keep the model path.
VERIFIED_HANDLERS: Dict[str, Handler] = {}

_SELF_TEST_REPORT: Dict[str, Any] = {}

_HANDLER_REGISTRY: Dict[str, Handler] = {}
_TEST_REGISTRY: Dict[str, str] = {}


def _discover() -> None:
    """Gather handlers and their tests: this module's, then every domain module's.

    A handler is only eligible if a test block was found for it, so adding a
    function to a domain module cannot quietly make it reachable without tests.
    """
    if _HANDLER_REGISTRY:
        return
    _HANDLER_REGISTRY.update(_CANDIDATE_HANDLERS)
    _TEST_REGISTRY.update(HANDLER_TESTS)
    from saleha.core.skills import domains

    domains.collect(_HANDLER_REGISTRY, _TEST_REGISTRY)


def _source_for(skill_name: str) -> str:
    """The import line the tests need, taken from the handler itself.

    Deriving the function name from the skill name gets it wrong -- the skill is
    `levenshtein-distance-dp` but the function is `levenshtein_distance` -- so it
    is read off the callable.
    """
    _discover()
    handler = _HANDLER_REGISTRY[skill_name]
    return f"from {handler.__module__} import {handler.__name__}\n"


def _self_test(catalog: Any = None) -> Dict[str, Any]:
    """Run every handler against its tests. Only the ones that pass get registered.

    Passing is necessary but not sufficient: a handler is registered only if a
    catalog skill actually carries that name. `binary-search-lower-bound` passes
    its tests but the catalog has no such skill -- its nearest neighbour is
    `binary-search-tree-avl-balance`, a different algorithm, so attaching a
    lower-bound search to it would be a lie about what that skill computes.
    """
    from saleha.agents import artifact_check as ac

    _discover()

    for skill_name, tests in _TEST_REGISTRY.items():
        if skill_name not in _HANDLER_REGISTRY:
            _SELF_TEST_REPORT[skill_name] = "skipped: no candidate handler"
            continue
        check = ac.run_tests(_source_for(skill_name), tests)
        if check.status != ac.PASS:
            _SELF_TEST_REPORT[skill_name] = f"not registered: {check.detail}"
            continue
        if catalog is not None and skill_name not in catalog.list_skill_names():
            _SELF_TEST_REPORT[skill_name] = (
                "tests pass, but no catalog skill is named this, so it is not attached"
            )
            continue
        VERIFIED_HANDLERS[skill_name] = _HANDLER_REGISTRY[skill_name]
        _SELF_TEST_REPORT[skill_name] = "passed"

    registered = len(VERIFIED_HANDLERS)
    _SELF_TEST_REPORT["registered"] = registered
    _SELF_TEST_REPORT["candidates"] = len(_TEST_REGISTRY)
    return _SELF_TEST_REPORT


def verified_handlers(catalog: Any = None) -> Dict[str, Handler]:
    """Handlers that passed their own tests, registering them on first use."""
    if not _SELF_TEST_REPORT:
        _self_test(catalog)
    return VERIFIED_HANDLERS


def self_test_report(catalog: Any = None) -> Dict[str, Any]:
    """Per-handler result of the test run, for `saleha skill handlers`."""
    if not _SELF_TEST_REPORT:
        _self_test(catalog)
    return dict(_SELF_TEST_REPORT)