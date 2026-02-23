"""Filesystem tools — read, write, search, list, and find functions."""
import ast
import os
import re
import subprocess
from pathlib import Path

SCHEMAS = [
    {
        "name": "read_file",
        "description": "Read the contents of a file. Returns the full file content as text.",
        "risk_level": "read",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Absolute or relative path to the file"},
            },
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "description": "Write content to a file. Creates parent directories if needed. Overwrites existing content.",
        "risk_level": "write",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to write to"},
                "content": {"type": "string", "description": "Content to write"},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "search_codebase",
        "description": "Search for a text pattern in files under root_path. Uses ripgrep if available, else Python glob+read fallback. Returns matching lines with file paths and line numbers.",
        "risk_level": "read",
        "input_schema": {
            "type": "object",
            "properties": {
                "root_path": {"type": "string", "description": "Root directory to search"},
                "query": {"type": "string", "description": "Text pattern to search for"},
                "file_pattern": {"type": "string", "description": "Glob pattern to filter files (e.g. '*.py'). Optional."},
            },
            "required": ["root_path", "query"],
        },
    },
    {
        "name": "list_directory",
        "description": "List files and directories at the given path, up to the specified depth.",
        "risk_level": "read",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Directory path to list"},
                "depth": {"type": "integer", "description": "Max depth to recurse. Default 1."},
            },
            "required": ["path"],
        },
    },
    {
        "name": "find_functions",
        "description": "Parse a source file and list all function/method names with line numbers. Supports Python and JavaScript.",
        "risk_level": "read",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the source file"},
                "language": {"type": "string", "description": "Language: 'python' or 'javascript'. Auto-detected if omitted."},
            },
            "required": ["path"],
        },
    },
]


def execute_read_file(path: str) -> str:
    """Read file contents."""
    try:
        p = Path(path).expanduser()
        if not p.exists():
            return f"ERROR: File not found: {path}"
        if not p.is_file():
            return f"ERROR: Not a file: {path}"
        content = p.read_text(errors="replace")
        if len(content) > 100_000:
            return content[:100_000] + f"\n\n... [truncated, file is {len(content)} chars]"
        return content
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_write_file(path: str, content: str) -> str:
    """Write content to file."""
    try:
        p = Path(path).expanduser()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
        return f"Successfully wrote {len(content)} chars to {path}"
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_search_codebase(root_path: str, query: str, file_pattern: str = "") -> str:
    """Search for a pattern in codebase using ripgrep or fallback."""
    try:
        root = Path(root_path).expanduser().resolve()
        if not root.exists():
            return f"ERROR: Directory not found: {root_path}"

        # Try ripgrep first
        try:
            cmd = ["rg", "--no-heading", "--line-number", "--max-count", "50", query, str(root)]
            if file_pattern:
                cmd.extend(["--glob", file_pattern])
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if result.returncode <= 1:  # 0=found, 1=not found
                return result.stdout.strip() or "No matches found."
        except FileNotFoundError:
            pass  # ripgrep not installed, use fallback

        # Python fallback
        pattern = file_pattern or "**/*"
        matches = []
        for filepath in root.glob(pattern):
            if not filepath.is_file():
                continue
            try:
                text = filepath.read_text(errors="replace")
                for i, line in enumerate(text.splitlines(), 1):
                    if query.lower() in line.lower():
                        rel = filepath.relative_to(root)
                        matches.append(f"{rel}:{i}: {line.strip()}")
                        if len(matches) >= 50:
                            return "\n".join(matches) + "\n... (results capped at 50)"
            except Exception:
                continue
        return "\n".join(matches) if matches else "No matches found."
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_list_directory(path: str, depth: int = 1) -> str:
    """List directory contents with tree-like output."""
    try:
        root = Path(path).expanduser().resolve()
        if not root.exists():
            return f"ERROR: Directory not found: {path}"
        if not root.is_dir():
            return f"ERROR: Not a directory: {path}"

        lines = []

        def _walk(dir_path: Path, current_depth: int, prefix: str = ""):
            if current_depth > depth:
                return
            try:
                entries = sorted(dir_path.iterdir(), key=lambda x: (not x.is_dir(), x.name))
            except PermissionError:
                return
            for entry in entries:
                if entry.name.startswith("."):
                    continue
                marker = "📁 " if entry.is_dir() else "📄 "
                size = ""
                if entry.is_file():
                    s = entry.stat().st_size
                    size = f" ({s:,} bytes)" if s < 1_000_000 else f" ({s / 1_000_000:.1f} MB)"
                lines.append(f"{prefix}{marker}{entry.name}{size}")
                if entry.is_dir() and current_depth < depth:
                    _walk(entry, current_depth + 1, prefix + "  ")

        _walk(root, 1)
        return "\n".join(lines) if lines else "(empty directory)"
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_find_functions(path: str, language: str = "") -> str:
    """Find function definitions in a source file."""
    try:
        p = Path(path).expanduser()
        if not p.exists():
            return f"ERROR: File not found: {path}"

        content = p.read_text(errors="replace")

        if not language:
            if p.suffix == ".py":
                language = "python"
            elif p.suffix in (".js", ".ts", ".jsx", ".tsx"):
                language = "javascript"
            else:
                language = "python"

        functions = []
        if language == "python":
            try:
                tree = ast.parse(content)
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        args = [a.arg for a in node.args.args]
                        functions.append(f"  L{node.lineno}: def {node.name}({', '.join(args)})")
                    elif isinstance(node, ast.ClassDef):
                        functions.append(f"  L{node.lineno}: class {node.name}")
            except SyntaxError as e:
                return f"ERROR: Could not parse Python file: {e}"
        else:
            # JavaScript/TypeScript: regex-based extraction
            patterns = [
                r"(?:export\s+)?(?:async\s+)?function\s+(\w+)",
                r"(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?\(",
                r"(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?\w+\s*=>\s*",
                r"class\s+(\w+)",
            ]
            for i, line in enumerate(content.splitlines(), 1):
                for pat in patterns:
                    m = re.search(pat, line)
                    if m:
                        functions.append(f"  L{i}: {line.strip()}")
                        break

        if not functions:
            return "No functions found."
        return f"Functions in {p.name}:\n" + "\n".join(functions)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"
