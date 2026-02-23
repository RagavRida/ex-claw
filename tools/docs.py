"""Documentation tools — README, docstrings, changelog, API docs generation."""
import ast
import re
import subprocess
from pathlib import Path

SCHEMAS = [
    {"name": "generate_readme", "description": "Analyze repo structure and generate a README.md.", "risk_level": "write",
     "input_schema": {"type": "object", "properties": {"repo_path": {"type": "string"}}, "required": ["repo_path"]}},
    {"name": "generate_docstrings", "description": "Find functions missing docstrings and generate them.", "risk_level": "write",
     "input_schema": {"type": "object", "properties": {"file_path": {"type": "string"}, "language": {"type": "string"}}, "required": ["file_path"]}},
    {"name": "generate_changelog", "description": "Generate a changelog from git log between two tags.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {"repo_path": {"type": "string"}, "from_tag": {"type": "string"}, "to_tag": {"type": "string"}}, "required": ["repo_path", "from_tag", "to_tag"]}},
    {"name": "generate_api_docs", "description": "Read route definitions and generate OpenAPI-style docs.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {"file_path": {"type": "string"}}, "required": ["file_path"]}},
]


def execute_generate_readme(repo_path: str) -> str:
    try:
        root = Path(repo_path).expanduser().resolve()
        if not root.exists():
            return f"ERROR: Directory not found: {repo_path}"

        # Gather info
        structure = []
        for item in sorted(root.iterdir()):
            if item.name.startswith("."):
                continue
            structure.append(f"{'📁' if item.is_dir() else '📄'} {item.name}")

        # Detect language and entry points
        deps_info = ""
        if (root / "pyproject.toml").exists():
            deps_info = "Python project (pyproject.toml)"
        elif (root / "package.json").exists():
            deps_info = "JavaScript/Node project (package.json)"
        elif (root / "go.mod").exists():
            deps_info = "Go project (go.mod)"

        readme = f"""# {root.name}

> Auto-generated README — review and customize before committing.

## Project Structure

```
{chr(10).join(structure)}
```

## Tech Stack

{deps_info or "Could not auto-detect project language."}

## Getting Started

```bash
# Clone the repository
git clone <repo-url>
cd {root.name}

# Install dependencies
pip install -e .  # or npm install / go mod download

# Run
python -m {root.name}  # adjust as needed
```

## Development

```bash
# Run tests
pytest  # or npm test / go test ./...

# Run linter
ruff check .
```

## License

MIT
"""
        readme_path = root / "README.md"
        readme_path.write_text(readme)
        return f"Generated README.md at {readme_path}\n\nPreview:\n{readme[:500]}"
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_generate_docstrings(file_path: str, language: str = "") -> str:
    try:
        p = Path(file_path).expanduser()
        if not p.exists():
            return f"ERROR: File not found: {file_path}"

        content = p.read_text()
        lang = language or ("python" if p.suffix == ".py" else "javascript")

        if lang == "python":
            try:
                tree = ast.parse(content)
            except SyntaxError as e:
                return f"ERROR: Could not parse: {e}"

            missing = []
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    docstring = ast.get_docstring(node)
                    if not docstring:
                        args = [a.arg for a in node.args.args if a.arg != "self"]
                        ret = ""
                        if node.returns:
                            ret = f" -> {ast.dump(node.returns)}"
                        missing.append({
                            "name": node.name,
                            "line": node.lineno,
                            "args": args,
                            "suggested": f'"""TODO: Document {node.name}.\n\n    Args:\n' +
                                         "".join(f"        {a}: Description.\n" for a in args) +
                                         '    """\n',
                        })

            if not missing:
                return f"All functions in {p.name} already have docstrings. ✓"

            lines = [f"Functions missing docstrings in {p.name}:\n"]
            for m in missing:
                lines.append(f"  L{m['line']}: {m['name']}({', '.join(m['args'])})")
                lines.append(f"    Suggested:\n    {m['suggested']}")
            return "\n".join(lines)
        else:
            # JS: find functions without JSDoc
            fn_pattern = r"(?:export\s+)?(?:async\s+)?function\s+(\w+)"
            lines_list = content.splitlines()
            missing = []
            for i, line in enumerate(lines_list):
                m = re.match(fn_pattern, line.strip())
                if m:
                    has_jsdoc = i > 0 and "/**" in lines_list[i - 1] if i > 0 else False
                    if not has_jsdoc:
                        missing.append(f"  L{i + 1}: {m.group(1)}() — missing JSDoc")
            if not missing:
                return f"All functions in {p.name} have documentation. ✓"
            return f"Functions missing JSDoc in {p.name}:\n" + "\n".join(missing)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_generate_changelog(repo_path: str, from_tag: str, to_tag: str) -> str:
    try:
        cwd = Path(repo_path).expanduser().resolve()
        result = subprocess.run(
            ["git", "log", f"{from_tag}..{to_tag}", "--pretty=format:%h %s (%an, %ar)", "--no-merges"],
            cwd=str(cwd), capture_output=True, text=True, timeout=30,
        )
        if result.returncode != 0:
            return f"ERROR: git log failed: {result.stderr}"

        commits = result.stdout.strip().splitlines()
        if not commits:
            return f"No commits found between {from_tag} and {to_tag}."

        # Categorize commits
        features, fixes, other = [], [], []
        for c in commits:
            lower = c.lower()
            if any(w in lower for w in ["feat", "add", "new", "implement"]):
                features.append(c)
            elif any(w in lower for w in ["fix", "bug", "patch", "resolve"]):
                fixes.append(c)
            else:
                other.append(c)

        changelog = f"# Changelog: {from_tag} → {to_tag}\n\n"
        if features:
            changelog += "## ✨ Features\n" + "\n".join(f"- {c}" for c in features) + "\n\n"
        if fixes:
            changelog += "## 🐛 Bug Fixes\n" + "\n".join(f"- {c}" for c in fixes) + "\n\n"
        if other:
            changelog += "## 📝 Other\n" + "\n".join(f"- {c}" for c in other) + "\n\n"

        return changelog
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_generate_api_docs(file_path: str) -> str:
    try:
        p = Path(file_path).expanduser()
        if not p.exists():
            return f"ERROR: File not found: {file_path}"

        content = p.read_text()
        endpoints = []

        # FastAPI / Flask patterns
        patterns = [
            r'@(?:app|router)\.(get|post|put|delete|patch)\s*\(\s*["\']([^"\']+)',
            r'@(?:app|router)\.route\s*\(\s*["\']([^"\']+)["\'].*methods\s*=\s*\[([^\]]+)',
        ]

        for pattern in patterns:
            for m in re.finditer(pattern, content, re.IGNORECASE):
                groups = m.groups()
                if len(groups) == 2:
                    method = groups[0].upper()
                    path = groups[1]
                    endpoints.append({"method": method, "path": path})

        if not endpoints:
            return f"No API route definitions found in {p.name}."

        docs = f"# API Documentation — {p.name}\n\n"
        for ep in endpoints:
            docs += f"## `{ep['method']}` {ep['path']}\n\n"
            docs += "**Parameters:** TBD\n\n**Response:** TBD\n\n---\n\n"

        return docs
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"
