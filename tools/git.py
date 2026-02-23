"""Git tools — log, diff, blame, bisect, branch, commit."""
import subprocess
from pathlib import Path

SCHEMAS = [
    {
        "name": "git_log",
        "description": "Show git log (oneline format) with optional filters for count, path, and author.",
        "risk_level": "read",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo_path": {"type": "string", "description": "Path to the git repository"},
                "n": {"type": "integer", "description": "Number of commits to show. Default 20."},
                "path_filter": {"type": "string", "description": "Optional file path filter"},
                "author": {"type": "string", "description": "Optional author filter"},
            },
            "required": ["repo_path"],
        },
    },
    {
        "name": "git_diff",
        "description": "Show git diff between two refs (branches, commits, tags). If no refs given, shows unstaged changes.",
        "risk_level": "read",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo_path": {"type": "string", "description": "Path to the git repository"},
                "base": {"type": "string", "description": "Base ref (commit, branch, tag)"},
                "head": {"type": "string", "description": "Head ref. Default: HEAD"},
                "path_filter": {"type": "string", "description": "Optional file path filter"},
            },
            "required": ["repo_path"],
        },
    },
    {
        "name": "git_blame",
        "description": "Show git blame for a file, optionally limited to a line range.",
        "risk_level": "read",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo_path": {"type": "string", "description": "Path to the git repository"},
                "file_path": {"type": "string", "description": "File to blame (relative to repo root)"},
                "line_start": {"type": "integer", "description": "Start line number (optional)"},
                "line_end": {"type": "integer", "description": "End line number (optional)"},
            },
            "required": ["repo_path", "file_path"],
        },
    },
    {
        "name": "git_bisect_suggest",
        "description": "Run git bisect automatically to find the commit that introduced a bug. Requires a good commit, bad commit, and a test command that exits 0 on success.",
        "risk_level": "read",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo_path": {"type": "string", "description": "Path to the git repository"},
                "good_commit": {"type": "string", "description": "Known good commit hash"},
                "bad_commit": {"type": "string", "description": "Known bad commit hash"},
                "test_command": {"type": "string", "description": "Command that exits 0 if the code is good"},
            },
            "required": ["repo_path", "good_commit", "bad_commit", "test_command"],
        },
    },
    {
        "name": "git_create_branch",
        "description": "Create a new git branch from the current HEAD.",
        "risk_level": "write",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo_path": {"type": "string", "description": "Path to the git repository"},
                "branch_name": {"type": "string", "description": "Name of the new branch"},
            },
            "required": ["repo_path", "branch_name"],
        },
    },
    {
        "name": "git_commit",
        "description": "Stage specified files and create a git commit.",
        "risk_level": "write",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo_path": {"type": "string", "description": "Path to the git repository"},
                "message": {"type": "string", "description": "Commit message"},
                "files": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of file paths to stage. Use ['.'] for all changes.",
                },
            },
            "required": ["repo_path", "message", "files"],
        },
    },
]


def _git(repo_path: str, args: list[str], timeout: int = 60) -> str:
    """Run a git command and return output."""
    cwd = Path(repo_path).expanduser().resolve()
    result = subprocess.run(
        ["git"] + args,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    output = result.stdout.strip()
    if result.returncode != 0 and result.stderr:
        output += ("\n" + result.stderr.strip()) if output else result.stderr.strip()
    return output or "(no output)"


def execute_git_log(repo_path: str, n: int = 20, path_filter: str = "", author: str = "") -> str:
    try:
        args = ["log", f"--oneline", f"-n{n}", "--decorate"]
        if author:
            args.append(f"--author={author}")
        if path_filter:
            args.extend(["--", path_filter])
        return _git(repo_path, args)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_git_diff(repo_path: str, base: str = "", head: str = "", path_filter: str = "") -> str:
    try:
        args = ["diff"]
        if base and head:
            args.extend([base, head])
        elif base:
            args.append(base)
        if path_filter:
            args.extend(["--", path_filter])
        return _git(repo_path, args)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_git_blame(repo_path: str, file_path: str, line_start: int = 0, line_end: int = 0) -> str:
    try:
        args = ["blame"]
        if line_start and line_end:
            args.extend([f"-L{line_start},{line_end}"])
        elif line_start:
            args.extend([f"-L{line_start},+20"])
        args.append(file_path)
        return _git(repo_path, args)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_git_bisect_suggest(repo_path: str, good_commit: str, bad_commit: str, test_command: str) -> str:
    try:
        # Start bisect
        _git(repo_path, ["bisect", "start"])
        _git(repo_path, ["bisect", "bad", bad_commit])
        _git(repo_path, ["bisect", "good", good_commit])

        # Run automatic bisect
        result = _git(repo_path, ["bisect", "run", "sh", "-c", test_command], timeout=300)

        # Get the result
        bisect_log = _git(repo_path, ["bisect", "log"])

        # Reset bisect
        _git(repo_path, ["bisect", "reset"])

        return f"Bisect result:\n{result}\n\nBisect log:\n{bisect_log}"
    except Exception as e:
        # Make sure to reset bisect on error
        try:
            _git(repo_path, ["bisect", "reset"])
        except Exception:
            pass
        return f"ERROR: {type(e).__name__}: {e}"


def execute_git_create_branch(repo_path: str, branch_name: str) -> str:
    try:
        return _git(repo_path, ["checkout", "-b", branch_name])
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_git_commit(repo_path: str, message: str, files: list[str]) -> str:
    try:
        # Stage files
        for f in files:
            _git(repo_path, ["add", f])
        # Commit
        result = _git(repo_path, ["commit", "-m", message])
        return result
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"
