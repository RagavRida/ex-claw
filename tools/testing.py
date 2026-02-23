"""Testing tools — run tests, coverage, uncovered functions, flaky test detection."""
import subprocess
import re
from pathlib import Path

SCHEMAS = [
    {
        "name": "run_tests",
        "description": "Run a test suite using the specified framework (pytest, jest, or go test). Returns pass/fail status with output.",
        "risk_level": "read",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo_path": {"type": "string", "description": "Path to the repository"},
                "test_path": {"type": "string", "description": "Specific test file or directory. Optional."},
                "framework": {"type": "string", "description": "Test framework: pytest, jest, or go. Auto-detected if omitted."},
            },
            "required": ["repo_path"],
        },
    },
    {
        "name": "get_coverage_report",
        "description": "Run tests with coverage and return coverage percentage per file.",
        "risk_level": "read",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo_path": {"type": "string", "description": "Path to the repository"},
                "framework": {"type": "string", "description": "Test framework: pytest or jest. Auto-detected if omitted."},
            },
            "required": ["repo_path"],
        },
    },
    {
        "name": "find_uncovered_functions",
        "description": "Cross-reference coverage data with changed files to find functions lacking test coverage.",
        "risk_level": "read",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo_path": {"type": "string", "description": "Path to the repository"},
                "changed_files": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of changed file paths",
                },
            },
            "required": ["repo_path", "changed_files"],
        },
    },
    {
        "name": "detect_flaky_tests",
        "description": "Parse CI logs to identify tests that sometimes pass and sometimes fail without code changes.",
        "risk_level": "read",
        "input_schema": {
            "type": "object",
            "properties": {
                "ci_logs": {"type": "string", "description": "CI log content or path to log file"},
            },
            "required": ["ci_logs"],
        },
    },
]


def _detect_framework(repo_path: str) -> str:
    """Auto-detect test framework from project files."""
    root = Path(repo_path)
    if (root / "pytest.ini").exists() or (root / "pyproject.toml").exists() or (root / "setup.py").exists():
        return "pytest"
    if (root / "package.json").exists():
        return "jest"
    if (root / "go.mod").exists():
        return "go"
    return "pytest"


def execute_run_tests(repo_path: str, test_path: str = "", framework: str = "") -> str:
    try:
        fw = framework or _detect_framework(repo_path)
        cwd = Path(repo_path).expanduser().resolve()

        if fw == "pytest":
            cmd = ["python", "-m", "pytest", "-v", "--tb=short"]
            if test_path:
                cmd.append(test_path)
        elif fw == "jest":
            cmd = ["npx", "jest", "--verbose"]
            if test_path:
                cmd.append(test_path)
        elif fw == "go":
            cmd = ["go", "test", "-v"]
            if test_path:
                cmd.append(test_path)
            else:
                cmd.append("./...")
        else:
            return f"ERROR: Unknown framework: {fw}"

        result = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, timeout=300)
        output = result.stdout
        if result.stderr:
            output += "\n" + result.stderr
        status = "PASSED" if result.returncode == 0 else "FAILED"
        return f"Test Result: {status}\n\n{output.strip()}"
    except subprocess.TimeoutExpired:
        return "ERROR: Tests timed out after 300 seconds"
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_get_coverage_report(repo_path: str, framework: str = "") -> str:
    try:
        fw = framework or _detect_framework(repo_path)
        cwd = Path(repo_path).expanduser().resolve()

        if fw == "pytest":
            cmd = ["python", "-m", "pytest", "--cov", "--cov-report=term-missing", "-q"]
        elif fw == "jest":
            cmd = ["npx", "jest", "--coverage", "--coverageReporters=text"]
        else:
            return f"ERROR: Coverage not supported for framework: {fw}"

        result = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, timeout=300)
        output = result.stdout
        if result.stderr and "error" in result.stderr.lower():
            output += "\n" + result.stderr
        return output.strip() or "No coverage data generated."
    except subprocess.TimeoutExpired:
        return "ERROR: Coverage collection timed out"
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_find_uncovered_functions(repo_path: str, changed_files: list[str]) -> str:
    try:
        cwd = Path(repo_path).expanduser().resolve()

        # First get coverage data
        result = subprocess.run(
            ["python", "-m", "pytest", "--cov", "--cov-report=term-missing", "-q"],
            cwd=str(cwd), capture_output=True, text=True, timeout=300,
        )

        # Parse missing lines from coverage output
        missing = {}
        for line in result.stdout.splitlines():
            # Format: filename.py    80%   10-15, 30-35
            parts = line.split()
            if len(parts) >= 3 and "%" in parts[1]:
                fname = parts[0]
                if any(fname.endswith(cf) or cf.endswith(fname) for cf in changed_files):
                    missing_lines = " ".join(parts[2:]) if len(parts) > 2 else ""
                    missing[fname] = {"coverage": parts[1], "missing": missing_lines}

        if not missing:
            return "All changed files appear to have full test coverage (or coverage data not available)."

        lines = ["Uncovered areas in changed files:"]
        for fname, info in missing.items():
            lines.append(f"\n  {fname} — {info['coverage']} covered")
            if info["missing"]:
                lines.append(f"    Missing lines: {info['missing']}")
        return "\n".join(lines)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"


def execute_detect_flaky_tests(ci_logs: str) -> str:
    try:
        # Read from file if path provided
        log_path = Path(ci_logs)
        if log_path.exists():
            content = log_path.read_text()
        else:
            content = ci_logs

        # Look for patterns indicating flaky tests
        test_results = {}
        # Pattern: test name followed by PASS or FAIL
        for line in content.splitlines():
            # pytest style: PASSED / FAILED
            m = re.search(r"([\w/:.]+(?:test_\w+|Test\w+))\s+(?:PASSED|FAILED|✓|✗|ok|FAIL)", line)
            if m:
                test_name = m.group(1)
                passed = any(word in line for word in ["PASSED", "✓", "ok"])
                if test_name not in test_results:
                    test_results[test_name] = {"pass": 0, "fail": 0}
                if passed:
                    test_results[test_name]["pass"] += 1
                else:
                    test_results[test_name]["fail"] += 1

        flaky = {k: v for k, v in test_results.items() if v["pass"] > 0 and v["fail"] > 0}

        if not flaky:
            return "No flaky tests detected in the provided logs."

        lines = ["Flaky tests detected:"]
        for name, counts in flaky.items():
            total = counts["pass"] + counts["fail"]
            rate = counts["fail"] / total * 100
            lines.append(f"  {name} — {counts['fail']}/{total} failures ({rate:.0f}% flaky)")
            lines.append(f"    Likely causes: timing dependency, shared state, or external service")
        return "\n".join(lines)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"
