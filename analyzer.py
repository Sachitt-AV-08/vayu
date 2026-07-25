"""
VAYU — Visual Architecture Yielding Understanding
Codebase analyzer: AST parsing, dependency graphs, complexity metrics, dead code detection.
"""

import ast
import json
import os
import re
import hashlib
from collections import defaultdict
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional


@dataclass
class Node:
    id: str
    name: str
    type: str  # file, function, class, method
    file_path: str
    line: int = 0
    end_line: int = 0
    loc: int = 0
    complexity: int = 1
    community: int = -1
    dead: bool = False
    children: list = field(default_factory=list)
    docstring: str = ""
    params: list = field(default_factory=list)
    imports: list = field(default_factory=list)
    calls: list = field(default_factory=list)


@dataclass
class Edge:
    source: str
    target: str
    type: str  # imports, calls, contains, inherits, uses
    weight: float = 1.0


@dataclass
class GraphData:
    nodes: list = field(default_factory=list)
    edges: list = field(default_factory=list)
    communities: dict = field(default_factory=dict)
    metrics: dict = field(default_factory=dict)
    hotspots: list = field(default_factory=list)
    dead_code: list = field(default_factory=list)


class PythonAnalyzer:
    def __init__(self, file_path: str, base_dir: str):
        self.file_path = file_path
        self.rel_path = os.path.relpath(file_path, base_dir).replace("\\", "/")
        self.nodes: list[Node] = []
        self.edges: list[Edge] = []
        self.complexity_cache: dict[str, int] = {}

    def analyze(self) -> tuple[list[Node], list[Edge]]:
        try:
            with open(self.file_path, "r", encoding="utf-8", errors="replace") as f:
                source = f.read()
        except Exception:
            return [], []

        file_id = f"file:{self.rel_path}"
        loc = len(source.splitlines())
        blank = sum(1 for l in source.splitlines() if not l.strip())
        comment = sum(1 for l in source.splitlines() if l.strip().startswith("#"))

        file_node = Node(
            id=file_id,
            name=os.path.basename(self.file_path),
            type="file",
            file_path=self.rel_path,
            loc=loc,
        )
        file_node.children = []
        self.nodes.append(file_node)

        try:
            tree = ast.parse(source, filename=self.file_path)
        except SyntaxError:
            return self.nodes, self.edges

        self._walk_module(tree, file_id, source)
        self._detect_calls(tree, file_id)
        return self.nodes, self.edges

    def _walk_module(self, tree: ast.AST, parent_id: str, source: str):
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                self._handle_class(node, parent_id, source)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if parent_id.startswith("file:"):
                    self._handle_function(node, parent_id, source, "function")

    def _handle_class(self, node: ast.ClassDef, parent_id: str, source: str):
        cls_id = f"class:{self.rel_path}:{node.name}"
        body = ast.get_source_segment(source, node) or ""
        loc = len(body.splitlines()) if body else 0

        bases = []
        for b in node.bases:
            if isinstance(b, ast.Name):
                bases.append(b.id)
            elif isinstance(b, ast.Attribute):
                bases.append(ast.unparse(b))

        cls_node = Node(
            id=cls_id,
            name=node.name,
            type="class",
            file_path=self.rel_path,
            line=node.lineno,
            end_line=getattr(node, "end_lineno", node.lineno),
            loc=loc,
            docstring=ast.get_docstring(node) or "",
        )
        self.nodes.append(cls_node)
        self.edges.append(Edge(parent_id, cls_id, "contains"))

        for base in bases:
            self.edges.append(Edge(cls_id, f"class:{base}", "inherits", 1.5))

        methods = []
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                method_id = self._handle_function(item, cls_id, source, "method")
                methods.append(method_id)

        # God class detection
        if len(methods) > 20 or loc > 500:
            cls_node.community = -2  # marker for god class

    def _handle_function(self, node, parent_id: str, source: str, ftype: str) -> str:
        func_id = f"{ftype}:{self.rel_path}:{node.name}:{node.lineno}"
        body = ast.get_source_segment(source, node) or ""
        loc = len(body.splitlines()) if body else 0
        complexity = self._cyclomatic_complexity(node)

        params = []
        for arg in node.args.args:
            params.append(arg.arg)

        func_node = Node(
            id=func_id,
            name=node.name,
            type=ftype,
            file_path=self.rel_path,
            line=node.lineno,
            end_line=getattr(node, "end_lineno", node.lineno),
            loc=loc,
            complexity=complexity,
            docstring=ast.get_docstring(node) or "",
            params=params,
        )
        self.nodes.append(func_node)
        self.edges.append(Edge(parent_id, func_id, "contains"))

        if loc > 50 or complexity > 10:
            func_node.community = -3  # hotspot marker

        return func_id

    def _detect_calls(self, tree: ast.AST, file_id: str):
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func_name = ""
                if isinstance(node.func, ast.Name):
                    func_name = node.func.id
                elif isinstance(node.func, ast.Attribute):
                    func_name = node.func.attr
                if func_name:
                    self.edges.append(Edge(file_id, f"call:{func_name}", "calls", 0.5))

    @staticmethod
    def _cyclomatic_complexity(node: ast.AST) -> int:
        complexity = 1
        for child in ast.walk(node):
            if isinstance(child, (ast.If, ast.While, ast.For, ast.AsyncFor)):
                complexity += 1
            elif isinstance(child, ast.ExceptHandler):
                complexity += 1
            elif isinstance(child, (ast.And, ast.Or)):
                complexity += 1
            elif isinstance(child, ast.BoolOp):
                complexity += len(child.values) - 1
            elif isinstance(child, ast.comprehension):
                complexity += 1
                if child.ifs:
                    complexity += len(child.ifs)
        return complexity


class JSAnalyzer:
    FUNC_RE = re.compile(
        r"(?:export\s+)?(?:async\s+)?function\s+(\w+)|"
        r"(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s+)?(?:\(|function)",
        re.MULTILINE,
    )
    CLASS_RE = re.compile(r"(?:export\s+)?class\s+(\w+)", re.MULTILINE)
    IMPORT_RE = re.compile(
        r"""(?:import\s+.*?from\s+['"](.+?)['"]|"""
        r"""require\s*\(\s*['"](.+?)['"]\s*\))""",
        re.MULTILINE,
    )
    ARROW_FUNC_RE = re.compile(
        r"(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s+)?\(", re.MULTILINE
    )

    def __init__(self, file_path: str, base_dir: str):
        self.file_path = file_path
        self.rel_path = os.path.relpath(file_path, base_dir).replace("\\", "/")
        self.nodes: list[Node] = []
        self.edges: list[Edge] = []

    def analyze(self) -> tuple[list[Node], list[Edge]]:
        try:
            with open(self.file_path, "r", encoding="utf-8", errors="replace") as f:
                source = f.read()
        except Exception:
            return [], []

        lines = source.splitlines()
        loc = len(lines)
        file_id = f"file:{self.rel_path}"

        self.nodes.append(
            Node(id=file_id, name=os.path.basename(self.file_path), type="file", file_path=self.rel_path, loc=loc)
        )

        for m in self.FUNC_RE.finditer(source):
            name = m.group(1) or m.group(2)
            if not name or name in ("if", "for", "while", "switch", "return"):
                continue
            line = source[: m.start()].count("\n") + 1
            func_id = f"function:{self.rel_path}:{name}:{line}"
            self.nodes.append(
                Node(id=func_id, name=name, type="function", file_path=self.rel_path, line=line)
            )
            self.edges.append(Edge(file_id, func_id, "contains"))

        for m in self.CLASS_RE.finditer(source):
            name = m.group(1)
            line = source[: m.start()].count("\n") + 1
            cls_id = f"class:{self.rel_path}:{name}"
            self.nodes.append(
                Node(id=cls_id, name=name, type="class", file_path=self.rel_path, line=line)
            )
            self.edges.append(Edge(file_id, cls_id, "contains"))

        for m in self.IMPORT_RE.finditer(source):
            mod = m.group(1) or m.group(2)
            if mod and not mod.startswith("."):
                self.edges.append(Edge(file_id, f"module:{mod}", "imports", 1.2))
            elif mod:
                self.edges.append(Edge(file_id, f"file:{mod}", "imports"))

        return self.nodes, self.edges


class MetricsAnalyzer:
    def __init__(self, file_path: str, base_dir: str):
        self.file_path = file_path
        self.rel_path = os.path.relpath(file_path, base_dir).replace("\\", "/")

    def analyze(self) -> dict:
        try:
            with open(self.file_path, "r", encoding="utf-8", errors="replace") as f:
                source = f.read()
        except Exception:
            return {}
        lines = source.splitlines()
        total = len(lines)
        blank = sum(1 for l in lines if not l.strip())
        comment = sum(
            1
            for l in lines
            if l.strip().startswith("#") or l.strip().startswith("//") or l.strip().startswith("/*")
        )
        code = total - blank - comment
        return {
            "total_lines": total,
            "blank_lines": blank,
            "comment_lines": comment,
            "code_lines": code,
            "code_ratio": round(code / max(total, 1), 3),
        }


class CodebaseAnalyzer:
    SUPPORTED = {".py", ".js", ".jsx", ".ts", ".tsx", ".json", ".yaml", ".yml", ".md", ".toml", ".cfg", ".ini", ".html", ".css"}
    IGNORE = {
        "__pycache__", "node_modules", ".git", ".venv", "venv", "dist", "build",
        ".next", ".nuxt", "__generated__", ".mypy_cache", ".pytest_cache",
        "egg-info", ".tox", ".eggs",
    }

    def __init__(self, root_dir: str, exclude_dirs: Optional[list[str]] = None):
        self.root_dir = os.path.abspath(root_dir)
        self.exclude = set(self.IGNORE)
        if exclude_dirs:
            self.exclude.update(exclude_dirs)
        self.all_nodes: list[Node] = []
        self.all_edges: list[Edge] = []
        self.file_metrics: dict[str, dict] = {}
        self.communities: dict[int, list[str]] = {}

    def _analyze_file(self, fpath: str, ext: str):
        if ext == ".py":
            analyzer = PythonAnalyzer(fpath, self.root_dir)
            nodes, edges = analyzer.analyze()
        elif ext in (".js", ".jsx", ".ts", ".tsx"):
            analyzer = JSAnalyzer(fpath, self.root_dir)
            nodes, edges = analyzer.analyze()
        else:
            ma = MetricsAnalyzer(fpath, self.root_dir)
            metrics = ma.analyze()
            rel = os.path.relpath(fpath, self.root_dir).replace("\\", "/")
            file_id = f"file:{rel}"
            nodes = [Node(id=file_id, name=os.path.basename(fpath), type="file", file_path=rel, loc=metrics.get("total_lines", 0))]
            edges = []

        self.all_nodes.extend(nodes)
        self.all_edges.extend(edges)

        # file metrics
        ma = MetricsAnalyzer(fpath, self.root_dir)
        metrics = ma.analyze()
        rel = os.path.relpath(fpath, self.root_dir).replace("\\", "/")
        self.file_metrics[rel] = metrics

    def _build_dependency_graph(self):
        node_ids = {n.id for n in self.all_nodes}
        file_map = {}
        for n in self.all_nodes:
            if n.type == "file":
                file_map[n.file_path] = n.id

        resolved = []
        for e in self.all_edges:
            if e.type == "imports":
                target = e.target
                if target.startswith("file:"):
                    resolved.append(e)
                elif target.startswith("module:"):
                    mod = target[len("module:"):]
                    for fpath, fid in file_map.items():
                        stem = os.path.splitext(os.path.basename(fpath))[0]
                        if stem == mod or fpath.replace("/", ".").endswith(mod):
                            resolved.append(Edge(e.source, fid, "imports", e.weight))
                            break
                    else:
                        resolved.append(e)
                else:
                    resolved.append(e)
            elif e.type == "inherits":
                if e.target in node_ids:
                    resolved.append(e)
                else:
                    cls_name = e.target.split(":")[-1] if ":" in e.target else e.target
                    for n in self.all_nodes:
                        if n.type == "class" and n.name == cls_name:
                            resolved.append(Edge(e.source, n.id, "inherits", e.weight))
                            break
                    else:
                        resolved.append(e)
            else:
                resolved.append(e)
        self.all_edges = resolved

    def _detect_communities(self):
        adj: dict[str, set] = defaultdict(set)
        for e in self.all_edges:
            if e.type in ("imports", "contains", "inherits"):
                adj[e.source].add(e.target)
                adj[e.target].add(e.source)

        visited = set()
        comp_id = 0
        self.communities = {}

        for node_id in adj:
            if node_id in visited:
                continue
            if not adj[node_id]:
                continue
            stack = [node_id]
            component = []
            while stack:
                current = stack.pop()
                if current in visited:
                    continue
                visited.add(current)
                component.append(current)
                for neighbor in adj[current]:
                    if neighbor not in visited:
                        stack.append(neighbor)
            if len(component) > 1:
                self.communities[comp_id] = component
                for nid in component:
                    for n in self.all_nodes:
                        if n.id == nid:
                            if n.community >= 0 or n.community == -1:
                                n.community = comp_id
                comp_id += 1

    def _detect_dead_code(self):
        all_ids = {n.id for n in self.all_nodes}
        targets = set()
        for e in self.all_edges:
            targets.add(e.target)

        func_class_nodes = [n for n in self.all_nodes if n.type in ("function", "method", "class")]
        self._dead_ids = []
        for n in func_class_nodes:
            if n.type == "class":
                has_ref = n.id in targets or any(n.name in t for t in targets)
            else:
                has_ref = n.id in targets
            if not has_ref:
                n.dead = True
                self._dead_ids.append(n.id)

    def _calculate_hotspots(self):
        self._hotspot_ids = []
        for n in self.all_nodes:
            if n.type in ("function", "method", "class") and (n.complexity > 10 or n.loc > 100):
                self._hotspot_ids.append(n.id)
        self._hotspot_ids.sort(key=lambda nid: next((n.complexity for n in self.all_nodes if n.id == nid), 0), reverse=True)
        self._hotspot_ids = self._hotspot_ids[:50]

    def _detect_patterns(self):
        self.patterns = {
            "god_classes": [],
            "long_methods": [],
            "deep_nesting": [],
            "duplicate_suspects": [],
            "complex_functions": [],
            "large_files": [],
            "circular_deps": [],
        }
        for n in self.all_nodes:
            if n.type == "class" and n.loc > 500:
                self.patterns["god_classes"].append({
                    "id": n.id, "name": n.name,
                    "file": n.file_path, "loc": n.loc, "line": n.line,
                })
            if n.type in ("function", "method"):
                if n.loc > 80:
                    self.patterns["long_methods"].append({
                        "id": n.id, "name": n.name,
                        "file": n.file_path, "loc": n.loc, "line": n.line,
                    })
                if n.complexity > 15:
                    self.patterns["complex_functions"].append({
                        "id": n.id, "name": n.name,
                        "file": n.file_path, "complexity": n.complexity, "line": n.line,
                    })

        for n in self.all_nodes:
            if n.type == "file" and n.loc > 1000:
                self.patterns["large_files"].append({
                    "id": n.id, "name": n.name,
                    "file": n.file_path, "loc": n.loc,
                })

        self._detect_duplicates()
        self._detect_circular_deps()

    def _detect_duplicates(self):
        file_hashes: dict[str, list[str]] = {}
        for dirpath, _, filenames in os.walk(self.root_dir):
            for fname in filenames:
                ext = os.path.splitext(fname)[1].lower()
                if ext not in (".py", ".js", ".ts", ".jsx", ".tsx"):
                    continue
                fpath = os.path.join(dirpath, fname)
                try:
                    with open(fpath, "r", encoding="utf-8", errors="replace") as f:
                        lines = [l.strip() for l in f.readlines() if l.strip() and not l.strip().startswith("#")]
                    if len(lines) < 5:
                        continue
                    content = "\n".join(lines)
                    h = hashlib.md5(content.encode()).hexdigest()
                    rel = os.path.relpath(fpath, self.root_dir).replace("\\", "/")
                    file_hashes.setdefault(h, []).append(rel)
                except Exception:
                    continue

        for h, files in file_hashes.items():
            if len(files) > 1:
                self.patterns["duplicate_suspects"].append({
                    "hash": h[:8],
                    "files": files,
                    "line_count": len(open(os.path.join(self.root_dir, files[0]), "r", errors="replace").readlines())
                    if os.path.isfile(os.path.join(self.root_dir, files[0])) else 0,
                })

    def _detect_circular_deps(self):
        adj: dict[str, set] = defaultdict(set)
        for e in self.all_edges:
            if e.type == "imports":
                adj[e.source].add(e.target)

        def dfs_cycle(start, path):
            for neighbor in adj.get(start, []):
                if neighbor == start:
                    self.patterns["circular_deps"].append({"path": path + [neighbor]})
                    return
                if neighbor not in path:
                    dfs_cycle(neighbor, path + [neighbor])

        visited = set()
        for node_id in adj:
            if node_id not in visited:
                dfs_cycle(node_id, [node_id])
                visited.add(node_id)

    def _detect_deep_nesting(self, threshold=5):
        for n in self.all_nodes:
            if n.type not in ("function", "method"):
                continue
            fpath = os.path.join(self.root_dir, n.file_path)
            if not os.path.isfile(fpath):
                continue
            try:
                with open(fpath, "r", encoding="utf-8", errors="replace") as f:
                    lines = f.readlines()
                start = max(0, n.line - 1)
                end = min(len(lines), n.end_line)
                max_depth = 0
                for i in range(start, end):
                    if i >= len(lines):
                        break
                    line = lines[i]
                    stripped = line.lstrip()
                    if stripped:
                        indent = len(line) - len(stripped)
                        depth = indent // 4
                        max_depth = max(max_depth, depth)
                if max_depth >= threshold:
                    self.patterns["deep_nesting"].append({
                        "id": n.id, "name": n.name,
                        "file": n.file_path, "depth": max_depth, "line": n.line,
                    })
            except Exception:
                continue

    def _calculate_metrics(self):
        total_files = sum(1 for n in self.all_nodes if n.type == "file")
        total_loc = sum(n.loc for n in self.all_nodes if n.type == "file")
        total_funcs = sum(1 for n in self.all_nodes if n.type in ("function", "method"))
        total_classes = sum(1 for n in self.all_nodes if n.type == "class")
        avg_complexity = 0
        complexities = [n.complexity for n in self.all_nodes if n.complexity > 1]
        if complexities:
            avg_complexity = round(sum(complexities) / len(complexities), 2)
        dead_pct = round(len(self._dead_ids) / max(total_funcs + total_classes, 1) * 100, 1)
        max_complexity = max(complexities) if complexities else 0
        total_edges = len(self.all_edges)
        imports_count = sum(1 for e in self.all_edges if e.type == "imports")
        calls_count = sum(1 for e in self.all_edges if e.type == "calls")
        contains_count = sum(1 for e in self.all_edges if e.type == "contains")

        self.file_metrics["_summary"] = {
            "total_files": total_files,
            "total_loc": total_loc,
            "total_functions": total_funcs,
            "total_classes": total_classes,
            "avg_complexity": avg_complexity,
            "max_complexity": max_complexity,
            "dead_code_pct": dead_pct,
            "dead_code_count": len(self._dead_ids),
            "communities": len(self.communities),
            "hotspots": len(self._hotspot_ids),
            "total_edges": total_edges,
            "imports_count": imports_count,
            "calls_count": calls_count,
            "contains_count": contains_count,
            "god_classes": len(self.patterns.get("god_classes", [])),
            "long_methods": len(self.patterns.get("long_methods", [])),
            "deep_nesting": len(self.patterns.get("deep_nesting", [])),
            "duplicates": len(self.patterns.get("duplicate_suspects", [])),
            "circular_deps": len(self.patterns.get("circular_deps", [])),
        }

    def _calculate_file_risk_scores(self):
        risk_scores = {}
        for n in self.all_nodes:
            if n.type != "file":
                continue
            score = 0
            score += min(n.complexity * 2, 20)
            score += min(n.loc / 100, 10)
            children = [c for c in self.all_nodes if c.file_path == n.file_path and c.type != "file"]
            func_count = sum(1 for c in children if c.type in ("function", "method"))
            cls_count = sum(1 for c in children if c.type == "class")
            score += min(func_count * 0.5, 5)
            score += min(cls_count * 2, 8)
            has_dead = any(c.dead for c in children)
            if has_dead:
                score += 3
            score += min(n.complexity / 2, 5)
            risk_scores[n.file_path] = round(min(score, 100), 1)

        self.file_metrics["_risk_scores"] = risk_scores
        return risk_scores

    def scan(self) -> GraphData:
        for dirpath, dirnames, filenames in os.walk(self.root_dir):
            dirnames[:] = [d for d in dirnames if d not in self.exclude]
            for fname in filenames:
                ext = os.path.splitext(fname)[1].lower()
                if ext not in self.SUPPORTED:
                    continue
                fpath = os.path.join(dirpath, fname)
                self._analyze_file(fpath, ext)

        self._build_dependency_graph()
        self._detect_communities()
        self._detect_dead_code()
        self._detect_patterns()
        self._detect_deep_nesting()
        self._calculate_hotspots()
        self._calculate_metrics()
        self._calculate_file_risk_scores()

        graph = GraphData(
            nodes=[asdict(n) for n in self.all_nodes],
            edges=[asdict(e) for e in self.all_edges],
            communities=self.communities,
            metrics=self.file_metrics,
            hotspots=self._hotspot_ids,
            dead_code=self._dead_ids,
        )
        return graph


def scan_directory(path: str, exclude: Optional[list[str]] = None) -> dict:
    analyzer = CodebaseAnalyzer(path, exclude)
    graph = analyzer.scan()
    return asdict(graph)


def scan_and_report(path: str, output_path: Optional[str] = None) -> dict:
    result = scan_directory(path)
    summary = result["metrics"].get("_summary", {})
    risk_scores = result["metrics"].get("_risk_scores", {})

    report = {
        "summary": summary,
        "patterns": result["metrics"].get("patterns", {}),
        "top_risk_files": sorted(risk_scores.items(), key=lambda x: x[1], reverse=True)[:20],
        "communities": {k: len(v) for k, v in result["communities"].items()},
        "dead_code": len(result["dead_code"]),
        "hotspots": len(result["hotspots"]),
    }

    if output_path:
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

    return report


if __name__ == "__main__":
    import sys

    target = sys.argv[1] if len(sys.argv) > 1 else "."
    output = sys.argv[2] if len(sys.argv) > 2 else None
    result = scan_directory(target)
    summary = result["metrics"].get("_summary", {})
    print(json.dumps(summary, indent=2))
    print(f"\nNodes: {len(result['nodes'])}, Edges: {len(result['edges'])}")
    print(f"Communities: {len(result['communities'])}, Dead code: {len(result['dead_code'])}")
    print(f"Patterns: god_classes={summary.get('god_classes', 0)}, long_methods={summary.get('long_methods', 0)}")
    print(f"Circular deps: {summary.get('circular_deps', 0)}, Duplicates: {summary.get('duplicates', 0)}")
    if output:
        with open(output, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
        print(f"\nFull graph written to {output}")
