"""Analysis tools — complexity, dead code, dependencies, imports, large functions."""
import ast
import os
import re
import subprocess
from pathlib import Path

SCHEMAS = [
    {
        "name": "get_complexity_score",
        "description": "Calculate cyclomatic complexity per function in a file. Uses radon if available, otherwise a simple heuristic.",
        "risk_level": "read",
        "input_schema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "Path to the source file"},
            },
            "required": ["file_path"],
        },
    },
    {
        "name": "find_dead_code",
        "description": "Scan a repository for potentially unused/dead code using vulture or grep heuristics.",
        "risk_level": "read",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo_path": {"type": "string", "description": "Path to the repository"},
            },
            "required": ["repo_path"],
        },
    },
    {
        "name": "get_dependencies",
        "description": "List project dependencies from package.json, requirements.txt, go.mod, or pyproject.toml.",
        "risk_level": "read",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo_path": {"type": "string", "description": "Path to the repository"},
                "language": {"type": "string", "description": "Language: python, javascript, go. Auto-detected if omitted."},
            },
            "required": ["repo_path"],
        },
    },
    {
        "name": "find_circular_imports",
        "description": "Detect circular import chains in Python or JavaScript projects.",
        "risk_level": "read",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo_path": {"type": "string", "description": "Path to the repository"},
                "language": {"type": "string", "description": "Language: python or javascript. Auto-detected if omitted."},
            },
            "required": ["repo_path"],
        },
    },
    {
        "name": "find_large_functions",
        "description": "Find functions exceeding a line count threshold.",
        "risk_level": "read",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo_path": {"type": "string", "description": "Path to the repository"},
                "threshold_lines": {"type": "integer", "description": "Line count threshold. Default 50."},
            },
            "required": ["repo_path"],
        },
    },
]


def execute_get_complexity_score(file_path: str) -> str:
    try:
        p = Path(file_path).expanduser()
        if not p.exists():
            return f"ERROR: File not found: {file_path}"

        # Try radon first
        try:
            result = subprocess.run(
                ["radon", "cc", str(p), "-s", "-a"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode == 0 and result.stdout.strip():
                return f"Complexity report for {p.name}:\n{result.stdout.strip()}"
        except FileNotFoundError:
            pass

        # Fallback: simple heuristic for Python
        if p.suffix == ".py":
            content = p.read_text()
            tree = ast.parse(content)
            lines = content.splitlines()
            results = []

            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    complexity = 1
                    for child in ast.walk(node):
                        if isinstance(child, (ast.If, ast.While, ast.For, ast.ExceptHandler)):
                            complexity += 1
                        elif isinstance(child, ast.BoolOp):
                            complexity += len(child.values) - 1

                    end_line = getattr(node, "end_lineno", node.lineno + 10)
                    size = end_line - node.lineno
                    grade = "A" if complexity <= 5 else "B" if complexity <= 10 else "C" if complexity <= 20 else "F"
                    results.append(f"  {grade} {node.name} (L{node.lineno}-{end_line}) — complexity: {complexity}, {size} lines")

            if results:
                return f"Complexity report for {p.name}:\n" + "\n".join(results)
            return f"No functions found in {p.name}"

        return f"Complexity analysis not supported for {p.suffix} files without radon."
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_find_dead_code(repo_path: str) -> str:
    try:
        root = Path(repo_path).expanduser().resolve()

        # Try vulture first
        try:
            result = subprocess.run(
                ["vulture", str(root), "--min-confidence", "80"],
                capture_output=True, text=True, timeout=60,
            )
            if result.stdout.strip():
                return f"Potentially dead code:\n{result.stdout.strip()}"
            return "No dead code detected by vulture."
        except FileNotFoundError:
            pass

        # Fallback: grep heuristic for Python
        # Find all defined functions, then check if they're referenced elsewhere
        defined = {}
        for py_file in root.rglob("*.py"):
            if "__pycache__" in str(py_file) or ".venv" in str(py_file):
                continue
            try:
                content = py_file.read_text()
                tree = ast.parse(content)
                for node in ast.walk(tree):
                    if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
                        rel = py_file.relative_to(root)
                        defined[node.name] = f"{rel}:{node.lineno}"
            except Exception:
                continue

        # Check references
        all_code = ""
        for py_file in root.rglob("*.py"):
            if "__pycache__" in str(py_file) or ".venv" in str(py_file):
                continue
            try:
                all_code += py_file.read_text() + "\n"
            except Exception:
                continue

        unused = []
        for name, location in defined.items():
            # Count occurrences (subtract 1 for the definition itself)
            count = all_code.count(name) - 1
            if count <= 0:
                unused.append(f"  {location}: def {name}() — never referenced")

        if unused:
            return "Potentially dead code (heuristic):\n" + "\n".join(unused[:30])
        return "No obviously dead code detected."
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_get_dependencies(repo_path: str, language: str = "") -> str:
    try:
        root = Path(repo_path).expanduser().resolve()

        results = []

        # Python
        req_txt = root / "requirements.txt"
        pyproject = root / "pyproject.toml"
        setup_py = root / "setup.py"

        if not language or language == "python":
            if req_txt.exists():
                results.append(f"requirements.txt:\n{req_txt.read_text().strip()}")
            if pyproject.exists():
                content = pyproject.read_text()
                # Extract dependencies section
                in_deps = False
                deps = []
                for line in content.splitlines():
                    if "dependencies" in line and "=" in line:
                        in_deps = True
                        continue
                    if in_deps:
                        if line.strip().startswith("]"):
                            in_deps = False
                            continue
                        if line.strip().startswith('"') or line.strip().startswith("'"):
                            deps.append(line.strip().strip('",\' '))
                if deps:
                    results.append("pyproject.toml dependencies:\n  " + "\n  ".join(deps))

        # JavaScript
        pkg_json = root / "package.json"
        if not language or language == "javascript":
            if pkg_json.exists():
                import json
                data = json.loads(pkg_json.read_text())
                deps = data.get("dependencies", {})
                dev_deps = data.get("devDependencies", {})
                if deps:
                    dep_lines = [f"  {k}: {v}" for k, v in deps.items()]
                    results.append("package.json dependencies:\n" + "\n".join(dep_lines))
                if dev_deps:
                    dev_lines = [f"  {k}: {v}" for k, v in dev_deps.items()]
                    results.append("package.json devDependencies:\n" + "\n".join(dev_lines))

        # Go
        go_mod = root / "go.mod"
        if not language or language == "go":
            if go_mod.exists():
                results.append(f"go.mod:\n{go_mod.read_text().strip()}")

        return "\n\n".join(results) if results else "No dependency files found."
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_find_circular_imports(repo_path: str, language: str = "") -> str:
    try:
        root = Path(repo_path).expanduser().resolve()
        lang = language or ("python" if list(root.rglob("*.py")) else "javascript")

        if lang == "python":
            import_graph = {}
            for py_file in root.rglob("*.py"):
                if "__pycache__" in str(py_file) or ".venv" in str(py_file):
                    continue
                try:
                    content = py_file.read_text()
                    tree = ast.parse(content)
                    rel = str(py_file.relative_to(root))
                    imports = []
                    for node in ast.walk(tree):
                        if isinstance(node, ast.Import):
                            for alias in node.names:
                                imports.append(alias.name)
                        elif isinstance(node, ast.ImportFrom):
                            if node.module:
                                imports.append(node.module)
                    import_graph[rel] = imports
                except Exception:
                    continue

            # DFS for cycles
            cycles = []
            visited = set()
            path = []

            def dfs(module):
                if module in path:
                    cycle_start = path.index(module)
                    cycle = path[cycle_start:] + [module]
                    cycles.append(" → ".join(cycle))
                    return
                if module in visited:
                    return
                visited.add(module)
                path.append(module)
                for imp in import_graph.get(module, []):
                    # Find matching module in graph
                    for key in import_graph:
                        if imp in key or key.replace("/", ".").replace(".py", "") == imp:
                            dfs(key)
                path.pop()

            for module in import_graph:
                dfs(module)

            if cycles:
                return "Circular imports detected:\n" + "\n".join(f"  {c}" for c in cycles[:10])
            return "No circular imports detected."
        else:
            return "Circular import detection for JavaScript: use 'npx madge --circular' for accurate results."
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_find_large_functions(repo_path: str, threshold_lines: int = 50) -> str:
    try:
        root = Path(repo_path).expanduser().resolve()
        large = []

        for py_file in root.rglob("*.py"):
            if "__pycache__" in str(py_file) or ".venv" in str(py_file) or "node_modules" in str(py_file):
                continue
            try:
                content = py_file.read_text()
                tree = ast.parse(content)
                rel = py_file.relative_to(root)
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        end_line = getattr(node, "end_lineno", node.lineno + 10)
                        size = end_line - node.lineno
                        if size >= threshold_lines:
                            large.append((size, f"  {rel}:{node.lineno} — {node.name}() — {size} lines"))
            except Exception:
                continue

        # Also check JS/TS files
        for ext in ("*.js", "*.ts", "*.jsx", "*.tsx"):
            for js_file in root.rglob(ext):
                if "node_modules" in str(js_file) or ".next" in str(js_file):
                    continue
                try:
                    lines = js_file.read_text().splitlines()
                    rel = js_file.relative_to(root)
                    fn_start = None
                    fn_name = ""
                    brace_depth = 0
                    for i, line in enumerate(lines, 1):
                        m = re.match(r"\s*(?:export\s+)?(?:async\s+)?function\s+(\w+)", line)
                        if m and brace_depth == 0:
                            fn_start = i
                            fn_name = m.group(1)
                        if fn_start:
                            brace_depth += line.count("{") - line.count("}")
                            if brace_depth <= 0 and fn_start:
                                size = i - fn_start + 1
                                if size >= threshold_lines:
                                    large.append((size, f"  {rel}:{fn_start} — {fn_name}() — {size} lines"))
                                fn_start = None
                                fn_name = ""
                                brace_depth = 0
                except Exception:
                    continue

        large.sort(reverse=True)
        if large:
            return f"Functions exceeding {threshold_lines} lines:\n" + "\n".join(item[1] for item in large[:20])
        return f"No functions exceed {threshold_lines} lines."
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"
