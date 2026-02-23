"""Security tools — real scanning, no mock data."""
import re
import subprocess
from pathlib import Path

REQUIRES = []  # No credentials needed for local scanning

SCHEMAS = [
    {"name": "scan_for_secrets", "description": "Scan files and git history for leaked secrets, API keys, tokens.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {
         "repo_path": {"type": "string"}, "commits_since": {"type": "string", "description": "e.g. '30 days ago' or HEAD~50"}
     }, "required": ["repo_path"]}},
    {"name": "sast_scan", "description": "Static analysis security scan for common vulnerability patterns.", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {
         "file_path": {"type": "string"}, "language": {"type": "string"}
     }, "required": ["file_path"]}},
    {"name": "check_dep_vulnerabilities", "description": "Check dependencies for known CVEs using safety (Python), npm audit (Node), or govulncheck (Go).", "risk_level": "read",
     "input_schema": {"type": "object", "properties": {
         "repo_path": {"type": "string"}
     }, "required": ["repo_path"]}},
]

_SECRET_PATTERNS = [
    ("AWS Access Key", r"AKIA[0-9A-Z]{16}"),
    ("GitHub Token", r"ghp_[a-zA-Z0-9]{36}"),
    ("GitHub Token (old)", r"gh[oupsr]_[a-zA-Z0-9]{36,}"),
    ("Generic API Key", r"(?:api_key|apikey|api-key)\s*[:=]\s*[\"']?[a-zA-Z0-9]{20,}"),
    ("Private Key", r"-----BEGIN (?:RSA|EC|OPENSSH|PGP) PRIVATE KEY-----"),
    ("Env Secret", r"^\s*(?:SECRET|PASSWORD|TOKEN|KEY|CREDENTIALS)\s*=\s*\S+"),
    ("Slack Token", r"xox[baprs]-[0-9a-zA-Z]{10,}"),
    ("Stripe Key", r"sk_live_[a-zA-Z0-9]{24,}"),
    ("Stripe Test Key", r"sk_test_[a-zA-Z0-9]{24,}"),
    ("Twilio SID", r"AC[a-z0-9]{32}"),
    ("SendGrid Key", r"SG\.[a-zA-Z0-9_-]{22}\.[a-zA-Z0-9_-]{43}"),
    ("JWT Token", r"eyJ[a-zA-Z0-9_-]{10,}\.[a-zA-Z0-9_-]{10,}\.[a-zA-Z0-9_-]{10,}"),
]

def _mask(value: str) -> str:
    if len(value) <= 8:
        return "****"
    return value[:4] + "****" + value[-4:]

def execute_scan_for_secrets(repo_path: str, commits_since: str = "HEAD~50") -> str:
    try:
        root = Path(repo_path).expanduser().resolve()
        if not root.exists():
            return f"ERROR: Directory not found: {repo_path}"

        findings = []

        # Scan working directory files
        for ext in ("py", "js", "ts", "yaml", "yml", "json", "env", "cfg", "ini", "toml", "sh", "rb", "go", "java"):
            for fp in root.rglob(f"*.{ext}"):
                if ".git" in fp.parts or "node_modules" in fp.parts or "__pycache__" in fp.parts:
                    continue
                try:
                    content = fp.read_text(errors="ignore")
                    for i, line in enumerate(content.splitlines(), 1):
                        for secret_type, pattern in _SECRET_PATTERNS:
                            for m in re.finditer(pattern, line):
                                findings.append({
                                    "type": secret_type, "file": str(fp.relative_to(root)),
                                    "line": i, "match": _mask(m.group(0)),
                                    "in_history": False
                                })
                except Exception:
                    continue

        # Scan git history
        try:
            result = subprocess.run(
                ["git", "log", "--all", "-p", f"--since={commits_since}" if "ago" in commits_since else commits_since,
                 "--diff-filter=A"],
                cwd=str(root), capture_output=True, text=True, timeout=60,
            )
            if result.returncode == 0:
                for line in result.stdout.splitlines():
                    if line.startswith("+") and not line.startswith("+++"):
                        for secret_type, pattern in _SECRET_PATTERNS:
                            for m in re.finditer(pattern, line):
                                findings.append({
                                    "type": secret_type, "file": "(git history)",
                                    "line": 0, "match": _mask(m.group(0)),
                                    "in_history": True
                                })
        except Exception:
            pass

        if not findings:
            return f"✅ No secrets found in {repo_path}."

        # Deduplicate
        seen = set()
        unique = []
        for f in findings:
            key = (f["type"], f["file"], f["match"])
            if key not in seen:
                seen.add(key)
                unique.append(f)

        lines = [f"⚠ Found {len(unique)} potential secret(s) in {repo_path}:\n"]
        for f in unique:
            severity = "🔴 CRITICAL" if f["in_history"] else "🟡 HIGH"
            loc = f"(git history)" if f["in_history"] else f"{f['file']}:{f['line']}"
            lines.append(f"  {severity} [{f['type']}] {loc}")
            lines.append(f"    Value: {f['match']}")
            if f["in_history"]:
                lines.append(f"    ⚠ Secret is in git history — rotate immediately, consider git filter-repo")
            lines.append("")
        return "\n".join(lines)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

_PYTHON_PATTERNS = [
    ("sql_injection", "HIGH", r"(?:execute|cursor\.execute)\s*\(\s*f[\"']|(?:execute|cursor\.execute)\s*\(\s*[\"'].*%s.*%|\.format\(.*\).*(?:SELECT|INSERT|UPDATE|DELETE)", "SQL injection via string formatting"),
    ("eval_usage", "HIGH", r"\beval\s*\(", "eval() can execute arbitrary code"),
    ("exec_usage", "HIGH", r"\bexec\s*\(", "exec() can execute arbitrary code"),
    ("shell_injection", "HIGH", r"(?:os\.system|subprocess\.call|subprocess\.run|subprocess\.Popen)\s*\(.*shell\s*=\s*True", "Shell injection risk with shell=True"),
    ("pickle_load", "MEDIUM", r"pickle\.loads?\s*\(", "Pickle deserialization can execute arbitrary code"),
    ("weak_crypto", "MEDIUM", r"(?:hashlib\.md5|hashlib\.sha1)\s*\(", "MD5/SHA1 are weak for password hashing"),
    ("hardcoded_password", "HIGH", r"(?:password|passwd|pwd)\s*=\s*[\"'][^\"']+[\"']", "Hardcoded password"),
    ("debug_true", "LOW", r"DEBUG\s*=\s*True", "Debug mode enabled"),
    ("insecure_random", "MEDIUM", r"\brandom\.\w+\s*\(", "random module is not cryptographically secure"),
    ("path_traversal", "MEDIUM", r"open\s*\(.*(?:request|input|argv|args)", "Potential path traversal via user input"),
]

_JS_PATTERNS = [
    ("xss", "HIGH", r"\.innerHTML\s*=|document\.write\s*\(", "XSS via innerHTML/document.write"),
    ("eval_usage", "HIGH", r"\beval\s*\(", "eval() can execute arbitrary code"),
    ("sql_injection", "HIGH", r"(?:query|execute)\s*\(\s*`.*\$\{|(?:query|execute)\s*\(\s*[\"'].*\+", "SQL injection via string concatenation"),
    ("hardcoded_secret", "HIGH", r"(?:secret|password|apiKey|api_key)\s*[:=]\s*[\"'][^\"']+[\"']", "Hardcoded secret"),
    ("insecure_random", "MEDIUM", r"Math\.random\s*\(\s*\)", "Math.random() not cryptographically secure"),
    ("no_csrf", "MEDIUM", r"(?:app|router)\.\s*(?:post|put|delete)\s*\((?!.*csrf)", "POST/PUT/DELETE without CSRF protection"),
    ("prototype_pollution", "MEDIUM", r"Object\.assign\s*\(\s*\{\}", "Potential prototype pollution"),
    ("command_injection", "HIGH", r"child_process\.exec\s*\(.*(?:req|input|args)", "Command injection via user input"),
]

def execute_sast_scan(file_path: str, language: str = "") -> str:
    try:
        p = Path(file_path).expanduser().resolve()
        if not p.exists():
            return f"ERROR: File not found: {file_path}"
        content = p.read_text(errors="ignore")
        lang = language or ("python" if p.suffix == ".py" else "javascript" if p.suffix in (".js", ".ts", ".jsx", ".tsx") else "unknown")

        patterns = _PYTHON_PATTERNS if lang == "python" else _JS_PATTERNS if lang in ("javascript", "typescript") else _PYTHON_PATTERNS + _JS_PATTERNS
        findings = []
        for i, line in enumerate(content.splitlines(), 1):
            for name, severity, pattern, description in patterns:
                if re.search(pattern, line, re.IGNORECASE):
                    findings.append({"line": i, "type": name, "severity": severity, "description": description, "code": line.strip()[:100]})

        if not findings:
            return f"✅ No security issues found in {p.name}."

        severity_icons = {"HIGH": "🔴", "MEDIUM": "🟡", "LOW": "🔵"}
        lines = [f"SAST scan for {p.name} ({lang}) — {len(findings)} finding(s):\n"]
        for f in findings:
            icon = severity_icons.get(f["severity"], "⚪")
            lines.append(f"  {icon} L{f['line']} [{f['severity']}] {f['type']}: {f['description']}")
            lines.append(f"    Code: {f['code']}")
            lines.append("")
        return "\n".join(lines)
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def execute_check_dep_vulnerabilities(repo_path: str) -> str:
    try:
        root = Path(repo_path).expanduser().resolve()
        if not root.exists():
            return f"ERROR: Directory not found: {repo_path}"

        # Detect language
        if (root / "requirements.txt").exists() or (root / "pyproject.toml").exists():
            return _check_python_deps(root)
        elif (root / "package.json").exists():
            return _check_node_deps(root)
        elif (root / "go.mod").exists():
            return _check_go_deps(root)
        else:
            return "Could not detect project type. Expected requirements.txt, package.json, or go.mod."
    except Exception as e:
        return f"ERROR: {type(e).__name__}: {e}"

def _check_python_deps(root: Path) -> str:
    # Try safety first
    req_file = root / "requirements.txt"
    if not req_file.exists():
        # Generate from pyproject.toml
        try:
            subprocess.run(["pip", "freeze"], cwd=str(root), capture_output=True, text=True, timeout=30)
        except Exception:
            pass
        if not req_file.exists():
            return "No requirements.txt found. Run 'pip freeze > requirements.txt' first."

    try:
        result = subprocess.run(
            ["safety", "check", "-r", str(req_file), "--json", "--output", "json"],
            cwd=str(root), capture_output=True, text=True, timeout=60,
        )
        if result.returncode == 0 and "No known" in result.stdout:
            return "✅ No known vulnerabilities found in Python dependencies."

        import json
        try:
            data = json.loads(result.stdout)
            vulns = data if isinstance(data, list) else data.get("vulnerabilities", [])
        except (json.JSONDecodeError, TypeError):
            # Parse text output as fallback
            return f"Safety scan output:\n{result.stdout[-2000:]}" if result.stdout else f"Safety scan failed: {result.stderr[-500:]}"

        if not vulns:
            return "✅ No known vulnerabilities found in Python dependencies."

        lines = [f"⚠ Found {len(vulns)} vulnerability(ies):\n"]
        for v in vulns[:20]:
            if isinstance(v, list) and len(v) >= 5:
                lines.append(f"  🔴 {v[0]} {v[2]} — {v[3]}")
                lines.append(f"    Advisory: {v[4][:150]}")
            elif isinstance(v, dict):
                lines.append(f"  🔴 {v.get('package_name', '?')} {v.get('vulnerable_versions', '?')}")
                lines.append(f"    CVE: {v.get('CVE', 'N/A')} — {v.get('advisory', '')[:150]}")
            lines.append("")
        return "\n".join(lines)
    except FileNotFoundError:
        return "ERROR: 'safety' not installed. Run: pip install safety"

def _check_node_deps(root: Path) -> str:
    try:
        result = subprocess.run(
            ["npm", "audit", "--json"],
            cwd=str(root), capture_output=True, text=True, timeout=60,
        )
        import json
        try:
            data = json.loads(result.stdout)
        except (json.JSONDecodeError, TypeError):
            return f"npm audit output:\n{result.stdout[-2000:]}"

        vulns = data.get("vulnerabilities", {})
        if not vulns:
            return "✅ No known vulnerabilities found in Node dependencies."

        lines = [f"⚠ Found {len(vulns)} vulnerable package(s):\n"]
        severity_icons = {"critical": "🔴", "high": "🟠", "moderate": "🟡", "low": "🔵"}
        for pkg, info in list(vulns.items())[:20]:
            sev = info.get("severity", "?")
            icon = severity_icons.get(sev, "⚪")
            fix = info.get("fixAvailable", False)
            via = info.get("via", [])
            desc = via[0].get("title", "") if via and isinstance(via[0], dict) else str(via[0]) if via else ""
            lines.append(f"  {icon} [{sev.upper()}] {pkg}: {desc[:100]}")
            lines.append(f"    Fix available: {'Yes' if fix else 'No'}")
            lines.append("")
        return "\n".join(lines)
    except FileNotFoundError:
        return "ERROR: 'npm' not installed."

def _check_go_deps(root: Path) -> str:
    try:
        result = subprocess.run(
            ["govulncheck", "./..."],
            cwd=str(root), capture_output=True, text=True, timeout=120,
        )
        output = result.stdout or result.stderr
        if "No vulnerabilities found" in output:
            return "✅ No known vulnerabilities found in Go dependencies."
        return f"govulncheck results:\n{output[-3000:]}"
    except FileNotFoundError:
        return "ERROR: 'govulncheck' not installed. Run: go install golang.org/x/vuln/cmd/govulncheck@latest"
