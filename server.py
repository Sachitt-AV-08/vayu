"""
VAYU — FastAPI server
Graph-powered file explorer backend on port 8505.
"""

import json
import os
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from analyzer import CodebaseAnalyzer, scan_directory
from visualizer import prepare_graph

app = FastAPI(title="VAYU", version="1.0.0", description="Visual Architecture Yielding Understanding")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

GRAPH_STATE: dict = {}
SCAN_ROOT: str = ""


class ScanRequest(BaseModel):
    path: str
    exclude: list[str] | None = None


class FilterRequest(BaseModel):
    file_types: list[str] | None = None
    min_complexity: int | None = None
    show_dead: bool = True
    community: int | None = None


@app.post("/scan")
def scan_directory_endpoint(req: ScanRequest):
    global GRAPH_STATE, SCAN_ROOT
    target = os.path.abspath(req.path)
    if not os.path.isdir(target):
        raise HTTPException(404, f"Directory not found: {target}")
    SCAN_ROOT = target
    analyzer = CodebaseAnalyzer(target, req.exclude)
    raw = analyzer.scan()
    GRAPH_STATE = raw.__dict__ if hasattr(raw, "__dict__") else raw
    graph = prepare_graph(GRAPH_STATE)
    return {"status": "ok", "root": target, "graph": graph}


@app.get("/graph")
def get_graph():
    if not GRAPH_STATE:
        raise HTTPException(404, "No graph data. Run /scan first.")
    return prepare_graph(GRAPH_STATE)


@app.get("/graph/filter")
def get_filtered_graph(
    file_types: str | None = Query(None, description="Comma-separated extensions"),
    min_complexity: int | None = Query(None),
    show_dead: bool = Query(True),
    community: int | None = Query(None),
):
    if not GRAPH_STATE:
        raise HTTPException(404, "No graph data. Run /scan first.")
    config = {}
    if file_types:
        config["file_types"] = [f".{ft.lstrip('.')}" for ft in file_types.split(",")]
    if min_complexity is not None:
        config["min_complexity"] = min_complexity
    config["show_dead"] = show_dead
    if community is not None:
        config["community"] = community
    return prepare_graph(GRAPH_STATE, config)


@app.get("/file/{path:path}")
def get_file_details(path: str):
    if not GRAPH_STATE:
        raise HTTPException(404, "No graph data. Run /scan first.")
    nodes = GRAPH_STATE.get("nodes", [])
    file_nodes = [n for n in nodes if n.get("file_path") == path]
    if not file_nodes:
        raise HTTPException(404, f"File not found: {path}")

    edges = GRAPH_STATE.get("edges", [])
    children = [n for n in nodes if n.get("file_path") == path and n["type"] != "file"]
    imports = [e for e in edges if e["source"] == f"file:{path}" and e["type"] == "imports"]
    dependents = [e for e in edges if e["target"] == f"file:{path}" and e["type"] == "imports"]

    full_path = os.path.join(SCAN_ROOT, path) if SCAN_ROOT else path
    code = ""
    if os.path.isfile(full_path):
        try:
            with open(full_path, "r", encoding="utf-8", errors="replace") as f:
                code = f.read()
        except Exception:
            pass

    return {
        "file": file_nodes[0],
        "children": children,
        "imports": imports,
        "dependents": dependents,
        "code": code,
        "metrics": GRAPH_STATE.get("metrics", {}).get(path, {}),
    }


@app.get("/communities")
def get_communities():
    if not GRAPH_STATE:
        raise HTTPException(404, "No graph data.")
    comms = GRAPH_STATE.get("communities", {})
    nodes = GRAPH_STATE.get("nodes", [])
    result = {}
    for cid, member_ids in comms.items():
        members = [n for n in nodes if n["id"] in member_ids]
        result[str(cid)] = {
            "size": len(member_ids),
            "members": [{"id": m["id"], "name": m["name"], "type": m["type"]} for m in members[:100]],
        }
    return result


@app.get("/dead-code")
def get_dead_code():
    if not GRAPH_STATE:
        raise HTTPException(404, "No graph data.")
    nodes = GRAPH_STATE.get("nodes", [])
    dead_ids = set(GRAPH_STATE.get("dead_code", []))
    dead = [n for n in nodes if n["id"] in dead_ids]
    return {"count": len(dead), "items": dead}


@app.get("/hotspots")
def get_hotspots():
    if not GRAPH_STATE:
        raise HTTPException(404, "No graph data.")
    nodes = GRAPH_STATE.get("nodes", [])
    hot_ids = GRAPH_STATE.get("hotspots", [])
    hotspots = [n for n in nodes if n["id"] in hot_ids]
    hotspots.sort(key=lambda n: n.get("complexity", 0), reverse=True)
    return {"count": len(hotspots), "items": hotspots[:50]}


@app.get("/health-check")
def health():
    return {
        "status": "ok",
        "version": "1.0.0",
        "scanned": bool(GRAPH_STATE),
        "root": SCAN_ROOT or None,
        "node_count": len(GRAPH_STATE.get("nodes", [])) if GRAPH_STATE else 0,
    }


@app.get("/patterns")
def get_patterns():
    if not GRAPH_STATE:
        raise HTTPException(404, "No graph data.")
    metrics = GRAPH_STATE.get("metrics", {})
    god_classes = metrics.get("god_classes", [])
    long_methods = metrics.get("long_methods", [])
    deep_nesting = metrics.get("deep_nesting", [])
    return {
        "god_classes": {"count": len(god_classes), "items": god_classes},
        "long_methods": {"count": len(long_methods), "items": long_methods},
        "deep_nesting": {"count": len(deep_nesting), "items": deep_nesting},
    }


@app.get("/risk-scores")
def get_risk_scores():
    if not GRAPH_STATE:
        raise HTTPException(404, "No graph data.")
    risk_scores = GRAPH_STATE.get("metrics", {}).get("_risk_scores", {})
    sorted_scores = sorted(risk_scores.items(), key=lambda x: x[1], reverse=True)
    return {
        "count": len(sorted_scores),
        "items": [{"file": f, "risk": r} for f, r in sorted_scores[:50]],
    }


@app.get("/summary")
def get_summary():
    if not GRAPH_STATE:
        raise HTTPException(404, "No graph data.")
    summary = GRAPH_STATE.get("metrics", {}).get("_summary", {})
    return summary


@app.get("/search")
def search_nodes(q: str = Query(..., description="Search query"), node_type: str = Query(None)):
    if not GRAPH_STATE:
        raise HTTPException(404, "No graph data.")
    nodes = GRAPH_STATE.get("nodes", [])
    query = q.lower()
    results = []
    for n in nodes:
        if query in n.get("name", "").lower() or query in n.get("file_path", "").lower():
            if node_type and n["type"] != node_type:
                continue
            results.append(n)
    return {"query": q, "count": len(results), "results": results[:50]}


@app.get("/tree")
def get_file_tree():
    if not GRAPH_STATE:
        raise HTTPException(404, "No graph data.")
    nodes = GRAPH_STATE.get("nodes", [])
    tree = {}
    for n in nodes:
        if n["type"] != "file":
            continue
        parts = n.get("file_path", "").split("/")
        current = tree
        for part in parts[:-1]:
            current = current.setdefault(part, {})
        current[parts[-1]] = {"id": n["id"], "loc": n.get("loc", 0)}
    return tree


@app.get("/stats/extended")
def get_extended_stats():
    if not GRAPH_STATE:
        raise HTTPException(404, "No graph data.")
    nodes = GRAPH_STATE.get("nodes", [])
    edges = GRAPH_STATE.get("edges", [])
    file_nodes = [n for n in nodes if n["type"] == "file"]
    func_nodes = [n for n in nodes if n["type"] in ("function", "method")]
    cls_nodes = [n for n in nodes if n["type"] == "class"]

    ext_dist = {}
    for n in file_nodes:
        ext = n.get("file_path", "").rsplit(".", 1)[-1] if "." in n.get("file_path", "") else "other"
        ext = ext.lower()
        ext_dist[ext] = ext_dist.get(ext, 0) + 1

    cx_values = [n.get("complexity", 1) for n in func_nodes]
    loc_values = [n.get("loc", 0) for n in func_nodes]

    return {
        "extension_distribution": ext_dist,
        "complexity": {
            "min": min(cx_values) if cx_values else 0,
            "max": max(cx_values) if cx_values else 0,
            "avg": round(sum(cx_values) / len(cx_values), 2) if cx_values else 0,
        },
        "function_size": {
            "min_loc": min(loc_values) if loc_values else 0,
            "max_loc": max(loc_values) if loc_values else 0,
            "avg_loc": round(sum(loc_values) / len(loc_values), 1) if loc_values else 0,
        },
        "edge_type_distribution": {
            "imports": sum(1 for e in edges if e["type"] == "imports"),
            "calls": sum(1 for e in edges if e["type"] == "calls"),
            "contains": sum(1 for e in edges if e["type"] == "contains"),
            "inherits": sum(1 for e in edges if e["type"] == "inherits"),
        },
    }


static_dir = Path(__file__).parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


@app.get("/")
def index():
    return FileResponse(str(static_dir / "index.html"))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8505)
