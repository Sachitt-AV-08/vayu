<p align="center">
  <img src="https://img.shields.io/badge/version-1.0.0-00d4ff?style=flat-square" alt="version">
  <img src="https://img.shields.io/badge/python-3.10+-ff6b35?style=flat-square" alt="python">
  <img src="https://img.shields.io/badge/license-MIT-22c55e?style=flat-square" alt="license">
  <img src="https://img.shields.io/badge/3D-THREE.js-00d4ff?style=flat-square" alt="threejs">
</p>

<h1 align="center">VAYU</h1>
<h3 align="center">Visual Architecture Yielding Understanding</h3>
<p align="center">Graph-powered file explorer — explore code by relationships, communities, dependencies, complexity, and dead code.</p>

---

## What is VAYU?

VAYU replaces the traditional folder-based file explorer with a **knowledge graph**. It parses your codebase using AST (Python) and regex (JS/TS), builds a dependency and relationship graph, detects communities and dead code, then renders everything as an **interactive 3D force-directed graph**.

**Explore code by:**
- Relationships (calls, imports, inherits)
- Communities (auto-detected modules)
- Complexity hotspots
- Dead code (unreferenced functions/classes)
- Dependency chains

## Architecture

```
┌─────────────┐     ┌──────────────┐     ┌──────────────┐
│  analyzer.py │────▶│ visualizer.py │────▶│  server.py   │
│  AST parsing │     │  Graph layout │     │  FastAPI :8505│
│  Metrics     │     │  Color/size   │     │  REST + static│
└─────────────┘     └──────────────┘     └──────┬───────┘
                                                 │
                                          ┌──────▼───────┐
                                          │  static/     │
                                          │  index.html  │
                                          │  THREE.js 3D │
                                          └──────────────┘
```

## Features

| Feature | Description |
|---------|-------------|
| **AST Parsing** | Full Python class/function/import analysis via `ast` module |
| **JS/TS Support** | Regex-based function/class/import detection for JS/TS files |
| **Dependency Graph** | Import → module mapping across the entire codebase |
| **Community Detection** | Connected components as auto-detected modules |
| **Dead Code Detection** | Unreferenced functions and classes flagged |
| **Cyclomatic Complexity** | Per-function complexity scoring |
| **God Class Detection** | Classes with >20 methods or >500 LOC highlighted |
| **3D Visualization** | THREE.js force-directed graph with orbital camera |
| **Glowing Nodes** | Emissive materials, particle effects, cosmic aesthetic |
| **Node Coloring** | Blue=files, Green=functions, Orange=classes, Red=hotspots |
| **Community Hover** | Hover a node to highlight its entire community |
| **Search** | Find files, classes, functions by name |
| **File Details** | Click any node to see metrics, deps, code preview |
| **Source Code Viewer** | Modal with syntax-highlighted source |
| **Minimap** | Corner navigation minimap |
| **Dark Theme** | COSMIC aesthetic with glowing elements |

## Install

```bash
git clone https://github.com/Sachitt-AV-08/vayu.git
cd vayu
pip install -r requirements.txt
```

## Usage

### Start the server

```bash
python server.py
```

Open **http://localhost:8505** in your browser.

### Scan a directory

1. Enter a path in the sidebar input
2. Click **SCAN**
3. Watch the 3D graph render

### CLI analysis

```bash
# Quick summary
python analyzer.py /path/to/project

# JSON output
python -c "
import json
from analyzer import scan_directory
data = scan_directory('/path/to/project')
print(json.dumps(data['metrics']['_summary'], indent=2))
"
```

### API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/scan` | Scan a directory, return graph |
| `GET` | `/graph` | Full graph JSON |
| `GET` | `/graph/filter?file_types=py&min_complexity=5` | Filtered graph |
| `GET` | `/file/{path}` | File details + source code |
| `GET` | `/communities` | Detected communities |
| `GET` | `/dead-code` | Unreferenced code |
| `GET` | `/hotspots` | Most complex files |
| `GET` | `/health-check` | Server status |

## Graph Data Format

```json
{
  "nodes": [
    {
      "id": "file:src/main.py",
      "name": "main.py",
      "type": "file",
      "file": "src/main.py",
      "loc": 245,
      "complexity": 1,
      "size": 8.5,
      "color": "#00d4ff",
      "community": 0,
      "dead": false,
      "hotspot": false
    }
  ],
  "edges": [
    {
      "source": "file:src/main.py",
      "target": "file:src/utils.py",
      "type": "imports",
      "weight": 1.2
    }
  ],
  "stats": {
    "total_files": 42,
    "total_loc": 12500,
    "avg_complexity": 4.2,
    "dead_code_pct": 8.3
  }
}
```

## Node Types

| Type | Color | Description |
|------|-------|-------------|
| `file` | Blue `#00d4ff` | Source file |
| `function` | Green `#22c55e` | Function |
| `method` | Green `#22c55e` | Class method |
| `class` | Orange `#ff6b35` | Class definition |

## Edge Types

| Type | Description |
|------|-------------|
| `imports` | File imports module/file |
| `contains` | File contains function/class |
| `calls` | Function calls another |
| `inherits` | Class inherits from another |
| `uses` | General usage relationship |

## License

MIT © 2026 COSMIC
