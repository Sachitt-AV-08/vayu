"""
VAYU — Graph visualization data preparation
Converts analyzer output to Three.js compatible format with layout + styling.
"""

import math
import hashlib
from collections import defaultdict


COMMUNITY_COLORS = [
    "#00d4ff", "#ff6b35", "#a855f7", "#22c55e", "#f59e0b",
    "#ef4444", "#06b6d4", "#ec4899", "#8b5cf6", "#14b8a6",
    "#f97316", "#6366f1", "#84cc16", "#e11d48", "#0ea5e9",
    "#d946ef", "#10b981", "#f43f5e", "#3b82f6", "#facc15",
]

TYPE_COLORS = {
    "file": "#00d4ff",
    "function": "#22c55e",
    "method": "#22c55e",
    "class": "#ff6b35",
}

HOTSPOT_COLOR = "#ef4444"
DEAD_COLOR = "#4a4a4a"


def prepare_graph(graph_data: dict, filter_config: dict | None = None) -> dict:
    nodes = graph_data.get("nodes", [])
    edges = graph_data.get("edges", [])
    communities = graph_data.get("communities", {})
    hotspots = set(graph_data.get("hotspots", []))
    dead_ids = set(graph_data.get("dead_code", []))

    if filter_config:
        nodes, edges = apply_filters(nodes, edges, filter_config, hotspots, dead_ids)

    node_map = {n["id"]: n for n in nodes}
    loc_values = [n.get("loc", 1) for n in nodes if n.get("loc", 1) > 0]
    max_loc = max(loc_values) if loc_values else 1
    min_loc = min(loc_values) if loc_values else 1

    processed_nodes = []
    for n in nodes:
        nid = n["id"]
        loc = max(n.get("loc", 1), 1)
        size = normalize_size(loc, min_loc, max_loc, 2.0, 20.0)

        color = get_node_color(n, communities, hotspots, dead_ids)

        community_id = n.get("community", -1)
        if community_id < 0 and nid in hotspots:
            community_id = -2

        processed_nodes.append({
            "id": nid,
            "name": n["name"],
            "type": n["type"],
            "file": n.get("file_path", ""),
            "loc": loc,
            "complexity": n.get("complexity", 1),
            "size": round(size, 2),
            "color": color,
            "community": community_id,
            "dead": nid in dead_ids,
            "hotspot": nid in hotspots,
            "line": n.get("line", 0),
            "endLine": n.get("end_line", 0),
            "docstring": n.get("docstring", ""),
            "params": n.get("params", []),
            "x": 0, "y": 0, "z": 0,
        })

    node_ids = {n["id"] for n in processed_nodes}
    processed_edges = []
    for e in edges:
        if e["source"] in node_ids and e["target"] in node_ids:
            processed_edges.append({
                "source": e["source"],
                "target": e["target"],
                "type": e["type"],
                "weight": e.get("weight", 1.0),
            })

    critical_path = find_critical_path(processed_nodes, processed_edges)

    return {
        "nodes": processed_nodes,
        "edges": processed_edges,
        "criticalPath": critical_path,
        "stats": compute_stats(processed_nodes, processed_edges, dead_ids, hotspots),
        "communityColors": {str(i): COMMUNITY_COLORS[i % len(COMMUNITY_COLORS)] for i in communities},
    }


def normalize_size(value, min_val, max_val, min_size, max_size):
    if max_val == min_val:
        return (min_size + max_size) / 2
    return min_size + (value - min_val) / (max_val - min_val) * (max_size - min_size)


def get_node_color(node: dict, communities: dict, hotspots: set, dead_ids: set) -> str:
    nid = node["id"]
    if nid in dead_ids:
        return DEAD_COLOR
    if nid in hotspots:
        return HOTSPOT_COLOR

    community_id = node.get("community", -1)
    if community_id >= 0:
        return COMMUNITY_COLORS[community_id % len(COMMUNITY_COLORS)]

    return TYPE_COLORS.get(node["type"], "#ffffff")


def find_critical_path(nodes: list, edges: list) -> list:
    adjacency = defaultdict(list)
    in_degree = defaultdict(int)
    node_ids = {n["id"] for n in nodes}

    for e in edges:
        if e["source"] in node_ids and e["target"] in node_ids:
            adjacency[e["source"]].append(e["target"])
            in_degree[e["target"]] += 1

    queue = [nid for nid in node_ids if in_degree[nid] == 0]
    if not queue:
        queue = list(node_ids)[:1]

    longest_path = []
    for start in queue:
        path = dfs_longest(start, adjacency, node_ids)
        if len(path) > len(longest_path):
            longest_path = path

    return longest_path[:30]


def dfs_longest(node, adjacency, node_ids):
    stack = [(node, [node])]
    best = []
    while stack:
        current, path = stack.pop()
        if len(path) > len(best):
            best = path[:]
        for neighbor in adjacency.get(current, []):
            if neighbor not in path:
                stack.append((neighbor, path + [neighbor]))
    return best


def compute_stats(nodes, edges, dead_ids, hotspots):
    total = len(nodes)
    files = sum(1 for n in nodes if n["type"] == "file")
    functions = sum(1 for n in nodes if n["type"] in ("function", "method"))
    classes = sum(1 for n in nodes if n["type"] == "class")
    total_loc = sum(n.get("loc", 0) for n in nodes)
    avg_complexity = 0
    cx = [n["complexity"] for n in nodes if n["complexity"] > 1]
    if cx:
        avg_complexity = round(sum(cx) / len(cx), 2)

    return {
        "total_nodes": total,
        "total_files": files,
        "total_functions": functions,
        "total_classes": classes,
        "total_edges": len(edges),
        "total_loc": total_loc,
        "avg_complexity": avg_complexity,
        "dead_code_count": len(dead_ids),
        "dead_code_pct": round(len(dead_ids) / max(functions + classes, 1) * 100, 1),
        "hotspot_count": len(hotspots),
    }


def apply_filters(nodes, edges, config, hotspots, dead_ids):
    filtered_nodes = nodes

    file_types = config.get("file_types")
    if file_types:
        allowed_exts = set(file_types)
        filtered_nodes = [
            n for n in filtered_nodes
            if n["type"] != "file" or any(n.get("file_path", "").endswith(ext) for ext in allowed_exts)
        ]

    min_complexity = config.get("min_complexity")
    if min_complexity is not None:
        filtered_nodes = [
            n for n in filtered_nodes
            if n.get("complexity", 1) >= min_complexity or n["type"] == "file"
        ]

    show_dead = config.get("show_dead", True)
    if not show_dead:
        filtered_nodes = [n for n in filtered_nodes if n["id"] not in dead_ids]

    community = config.get("community")
    if community is not None:
        filtered_nodes = [
            n for n in filtered_nodes
            if n.get("community", -1) == community or n["type"] == "file"
        ]

    node_ids = {n["id"] for n in filtered_nodes}
    filtered_edges = [
        e for e in edges if e["source"] in node_ids and e["target"] in node_ids
    ]

    return filtered_nodes, filtered_edges


def compute_file_summary(nodes: list) -> dict:
    file_nodes = [n for n in nodes if n["type"] == "file"]
    by_ext = {}
    for n in file_nodes:
        ext = n["file"].rsplit(".", 1)[-1] if "." in n["file"] else "other"
        ext = ext.lower()
        by_ext.setdefault(ext, {"count": 0, "loc": 0, "files": []})
        by_ext[ext]["count"] += 1
        by_ext[ext]["loc"] += n.get("loc", 0)
        by_ext[ext]["files"].append(n["name"])
    return by_ext


def compute_dependency_stats(edges: list) -> dict:
    imports = [e for e in edges if e["type"] == "imports"]
    calls = [e for e in edges if e["type"] == "calls"]
    contains = [e for e in edges if e["type"] == "contains"]
    inherits = [e for e in edges if e["type"] == "inherits"]
    external_imports = set()
    internal_imports = set()
    for e in imports:
        if e["target"].startswith("module:"):
            external_imports.add(e["target"][7:])
        else:
            internal_imports.add(e["target"])
    return {
        "total_imports": len(imports),
        "total_calls": len(calls),
        "total_contains": len(contains),
        "total_inherits": len(inherits),
        "external_modules": len(external_imports),
        "internal_refs": len(internal_imports),
        "most_imported": _top_targets(imports, 10),
        "most_callers": _top_sources(calls, 10),
    }


def _top_targets(edges: list, limit: int) -> list:
    counts = {}
    for e in edges:
        t = e["target"]
        counts[t] = counts.get(t, 0) + 1
    return [{"target": t, "count": c} for t, c in sorted(counts.items(), key=lambda x: -x[1])[:limit]]


def _top_sources(edges: list, limit: int) -> list:
    counts = {}
    for e in edges:
        s = e["source"]
        counts[s] = counts.get(s, 0) + 1
    return [{"source": s, "count": c} for s, c in sorted(counts.items(), key=lambda x: -x[1])[:limit]]


def compute_complexity_distribution(nodes: list) -> dict:
    dist = {"1": 0, "2-5": 0, "6-10": 0, "11-20": 0, "21-50": 0, "50+": 0}
    for n in nodes:
        if n["type"] not in ("function", "method"):
            continue
        cx = n.get("complexity", 1)
        if cx <= 1:
            dist["1"] += 1
        elif cx <= 5:
            dist["2-5"] += 1
        elif cx <= 10:
            dist["6-10"] += 1
        elif cx <= 20:
            dist["11-20"] += 1
        elif cx <= 50:
            dist["21-50"] += 1
        else:
            dist["50+"] += 1
    return dist


def prepare_graph_full(graph_data: dict, filter_config: dict | None = None) -> dict:
    base = prepare_graph(graph_data, filter_config)
    base["fileSummary"] = compute_file_summary(base["nodes"])
    base["dependencyStats"] = compute_dependency_stats(base["edges"])
    base["complexityDistribution"] = compute_complexity_distribution(base["nodes"])
    return base
